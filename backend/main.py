
import os
import time
import threading
import secrets
import hashlib

import httpx

from collections import deque
from datetime import datetime, timezone
from typing import Literal

from dotenv import load_dotenv

from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    Header,
    Request,
    Response
)

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from pydantic import BaseModel

from database import engine, get_db, SessionLocal

from models import Base, Consumer, APIKey, APIUsage
from fastapi.middleware.cors import CORSMiddleware


# --------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------

load_dotenv()

ADMIN_SECRET = os.getenv("ADMIN_SECRET")

if not ADMIN_SECRET:
    raise RuntimeError("ADMIN_SECRET is missing in .env")


# --------------------------------
# RATE LIMIT CONFIGURATION
# --------------------------------

RATE_LIMIT = 10
RATE_WINDOW = 60

# Each API key gets its own request history.
request_history = {}

# Protect shared rate-limit data during concurrent requests.
rate_limit_lock = threading.Lock()


def check_rate_limit(api_key_id: int):

    current_time = time.monotonic()

    with rate_limit_lock:

        if api_key_id not in request_history:
            request_history[api_key_id] = deque()

        requests = request_history[api_key_id]

        # Remove requests older than 60 seconds.
        while requests and current_time - requests[0] >= RATE_WINDOW:
            requests.popleft()

        # Reject when the limit has already been reached.
        if len(requests) >= RATE_LIMIT:

            oldest_request = requests[0]

            retry_after = max(
                1,
                int(RATE_WINDOW - (current_time - oldest_request)) + 1
            )

            return False, 0, retry_after

        # Record this accepted request.
        requests.append(current_time)

        remaining = RATE_LIMIT - len(requests)

        return True, remaining, 0


# --------------------------------
# DATABASE TABLE CREATION
# --------------------------------

Base.metadata.create_all(bind=engine)


# --------------------------------
# FASTAPI APPLICATION
# --------------------------------

app = FastAPI(
    title="WeatherHub API",
    version="1.0.0",
    description="Weather API provider using FastAPI, PostgreSQL and Open-Meteo"
)

# --------------------------------
# CORS CONFIGURATION
# --------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------
# CITY CONFIGURATION
# --------------------------------

CITIES = {

    "chennai": {"latitude": 13.0827, "longitude": 80.2707},

    "bengaluru": {"latitude": 12.9716, "longitude": 77.5946},

    "mumbai": {"latitude": 19.0760, "longitude": 72.8777},

    "hyderabad": {"latitude": 17.3850, "longitude": 78.4867},

    "delhi": {"latitude": 28.6139, "longitude": 77.2090},

    "coimbatore": {"latitude": 11.0168, "longitude": 76.9558}

}


CityName = Literal[
    "chennai",
    "bengaluru",
    "mumbai",
    "hyderabad",
    "delhi",
    "coimbatore"
]


# --------------------------------
# REQUEST SCHEMA
# --------------------------------

class ConsumerCreate(BaseModel):

    name: str
    email: str
    organization: str | None = None


# --------------------------------
# WEATHER CONDITION
# --------------------------------

def get_weather_condition(code):

    conditions = {
        0: "Clear Sky",
        1: "Mainly Clear",
        2: "Partly Cloudy",
        3: "Overcast",
        45: "Foggy",
        48: "Foggy",
        51: "Drizzle",
        53: "Drizzle",
        55: "Drizzle",
        56: "Freezing Drizzle",
        57: "Freezing Drizzle",
        61: "Rainy",
        63: "Rainy",
        65: "Heavy Rain",
        66: "Freezing Rain",
        67: "Freezing Rain",
        71: "Snowy",
        73: "Snowy",
        75: "Heavy Snow",
        77: "Snow Grains",
        80: "Rain Showers",
        81: "Rain Showers",
        82: "Heavy Rain Showers",
        85: "Snow Showers",
        86: "Heavy Snow Showers",
        95: "Thunderstorm",
        96: "Thunderstorm with Hail",
        99: "Thunderstorm with Hail"
    }

    return conditions.get(code, "Unknown")


# --------------------------------
# OPEN-METEO REQUEST
# --------------------------------

def fetch_weather(params):

    url = "https://api.open-meteo.com/v1/forecast"

    try:

        response = httpx.get(
            url,
            params=params,
            timeout=15
        )

        response.raise_for_status()

        return response.json()

    except httpx.HTTPError:

        raise HTTPException(
            status_code=502,
            detail="Weather provider is currently unavailable"
        )


# --------------------------------
# SIMPLE IN-MEMORY CACHE
# --------------------------------

weather_cache = {}

cache_guard = threading.Lock()

cache_locks = {}


def get_cached_weather(cache_key: str, params: dict, ttl_seconds: int):

    with cache_guard:

        cached_entry = weather_cache.get(cache_key)

        if cached_entry and cached_entry[0] > time.monotonic():
            return cached_entry[1], "HIT"

        key_lock = cache_locks.setdefault(
            cache_key,
            threading.Lock()
        )

    with key_lock:

        with cache_guard:

            cached_entry = weather_cache.get(cache_key)

            if cached_entry and cached_entry[0] > time.monotonic():
                return cached_entry[1], "HIT"

        fresh_data = fetch_weather(params)

        with cache_guard:

            weather_cache[cache_key] = (
                time.monotonic() + ttl_seconds,
                fresh_data
            )

        return fresh_data, "MISS"


# --------------------------------
# API KEY GENERATION
# --------------------------------

def hash_api_key(api_key: str):

    return hashlib.sha256(
        api_key.encode("utf-8")
    ).hexdigest()


def generate_api_key():

    return "wh_live_" + secrets.token_urlsafe(32)


# --------------------------------
# ADMIN AUTHENTICATION
# --------------------------------

def verify_admin_access(

    x_admin_secret: str = Header(
        default=None,
        alias="X-Admin-Secret"
    )

):

    if not x_admin_secret:

        raise HTTPException(
            status_code=403,
            detail="Admin secret is required"
        )

    if not secrets.compare_digest(
        x_admin_secret,
        ADMIN_SECRET
    ):

        raise HTTPException(
            status_code=403,
            detail="Invalid admin secret"
        )

    return True


# --------------------------------
# API USAGE TRACKING MIDDLEWARE
# --------------------------------

@app.middleware("http")
async def track_api_usage(request: Request, call_next):

    response = await call_next(request)

    consumer_id = getattr(
        request.state,
        "consumer_id",
        None
    )

    api_key_id = getattr(
        request.state,
        "api_key_id",
        None
    )

    if consumer_id is not None and api_key_id is not None:

        db = SessionLocal()

        try:

            usage = APIUsage(
                consumer_id=consumer_id,
                api_key_id=api_key_id,
                endpoint=request.url.path,
                method=request.method,
                status_code=response.status_code
            )

            db.add(usage)
            db.commit()

        except Exception:

            db.rollback()

        finally:

            db.close()

    return response


# --------------------------------
# API KEY VERIFICATION + RATE LIMIT
# --------------------------------

def verify_api_key(

    request: Request,

    response: Response,

    x_api_key: str = Header(
        default=None,
        alias="X-API-Key"
    ),

    db: Session = Depends(get_db)

):

    if not x_api_key:

        raise HTTPException(
            status_code=401,
            detail="API key is required"
        )

    hashed_key = hash_api_key(x_api_key)

    api_key_record = (

        db.query(APIKey)

        .filter(
            APIKey.key_hash == hashed_key,
            APIKey.is_active == True
        )

        .first()

    )

    if not api_key_record:

        raise HTTPException(
            status_code=401,
            detail="Invalid or inactive API key"
        )

    # Set tracking information before rate-limit checking.
    # This allows the middleware to record rejected requests too.

    request.state.consumer_id = api_key_record.consumer_id

    request.state.api_key_id = api_key_record.id

    # Check rate limit for this API key.

    allowed, remaining, retry_after = check_rate_limit(
        api_key_record.id
    )

    response.headers["X-RateLimit-Limit"] = str(RATE_LIMIT)

    response.headers["X-RateLimit-Remaining"] = str(remaining)

    if not allowed:

        response.headers["Retry-After"] = str(retry_after)

        response.headers["X-RateLimit-Remaining"] = "0"

        raise HTTPException(
            status_code=429,
            detail={
                "message": "Rate limit exceeded",
                "limit": RATE_LIMIT,
                "window": "60 seconds",
                "retry_after_seconds": retry_after
            },
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(RATE_LIMIT),
                "X-RateLimit-Remaining": "0"
            }
        )

    # Update last used time.

    api_key_record.last_used_at = datetime.now(timezone.utc)

    db.commit()

    return api_key_record


# --------------------------------
# HOME ENDPOINT
# --------------------------------

@app.get("/")
def home():

    return {
        "message": "Welcome to WeatherHub API",
        "status": "running"
    }


# --------------------------------
# GET CITIES
# --------------------------------

@app.get("/api/v1/cities")
def get_cities():

    return {
        "total_cities": len(CITIES),
        "cities": list(CITIES.keys())
    }


# --------------------------------
# CURRENT WEATHER
# --------------------------------

@app.get("/api/v1/weather")
def get_weather(

    city: CityName,

    response: Response,

    api_key: APIKey = Depends(verify_api_key)

):

    coordinates = CITIES[city]

    params = {

        "latitude": coordinates["latitude"],

        "longitude": coordinates["longitude"],

        "current": (
            "temperature_2m,"
            "relative_humidity_2m,"
            "apparent_temperature,"
            "precipitation,"
            "weather_code,"
            "cloud_cover,"
            "wind_speed_10m,"
            "is_day"
        ),

        "timezone": "Asia/Kolkata"

    }

    data, cache_status = get_cached_weather(
        cache_key=f"weather:{city}",
        params=params,
        ttl_seconds=60
    )

    response.headers["X-Cache"] = cache_status

    current = data["current"]

    return {

        "city": city,

        "temperature": current["temperature_2m"],

        "feels_like": current["apparent_temperature"],

        "humidity": current["relative_humidity_2m"],

        "precipitation": current["precipitation"],

        "condition": get_weather_condition(
            current["weather_code"]
        ),

        "weather_code": current["weather_code"],

        "cloud_cover": current["cloud_cover"],

        "wind_speed": current["wind_speed_10m"],

        "day_status": (
            "Day" if current["is_day"] == 1 else "Night"
        ),

        "units": data.get("current_units", {}),

        "time": current["time"],

        "provider": "Open-Meteo",

        "consumer_id": api_key.consumer_id

    }


# --------------------------------
# SEVEN DAY FORECAST
# --------------------------------

@app.get("/api/v1/forecast")
def get_forecast(

    city: CityName,

    response: Response,

    api_key: APIKey = Depends(verify_api_key)

):

    coordinates = CITIES[city]

    params = {

        "latitude": coordinates["latitude"],

        "longitude": coordinates["longitude"],

        "daily": (
            "weather_code,"
            "temperature_2m_max,"
            "temperature_2m_min,"
            "apparent_temperature_max,"
            "precipitation_sum,"
            "precipitation_probability_max,"
            "wind_speed_10m_max"
        ),

        "timezone": "Asia/Kolkata",

        "forecast_days": 7

    }

    data, cache_status = get_cached_weather(
        cache_key=f"forecast:{city}",
        params=params,
        ttl_seconds=300
    )

    response.headers["X-Cache"] = cache_status

    daily = data["daily"]

    forecast = []

    for i in range(len(daily["time"])):

        forecast.append({

            "date": daily["time"][i],

            "condition": get_weather_condition(
                daily["weather_code"][i]
            ),

            "weather_code": daily["weather_code"][i],

            "temperature_max": daily["temperature_2m_max"][i],

            "temperature_min": daily["temperature_2m_min"][i],

            "feels_like_max": daily["apparent_temperature_max"][i],

            "precipitation": daily["precipitation_sum"][i],

            "rain_probability": daily["precipitation_probability_max"][i],

            "wind_speed_max": daily["wind_speed_10m_max"][i]

        })

    return {

        "city": city,

        "total_days": len(forecast),

        "consumer_id": api_key.consumer_id,

        "forecast": forecast

    }


# --------------------------------
# REGISTER CONSUMER
# ADMIN ONLY
# --------------------------------

@app.post("/api/v1/consumers", status_code=201)
def register_consumer(

    consumer: ConsumerCreate,

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    existing_consumer = (

        db.query(Consumer)

        .filter(Consumer.email == consumer.email)

        .first()

    )

    if existing_consumer:

        raise HTTPException(
            status_code=409,
            detail="Consumer with this email already exists"
        )

    new_consumer = Consumer(
        name=consumer.name,
        email=consumer.email,
        organization=consumer.organization
    )

    db.add(new_consumer)

    try:

        db.commit()
        db.refresh(new_consumer)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Consumer with this email already exists"
        )

    return {

        "message": "Consumer registered successfully",

        "consumer": {

            "id": new_consumer.id,

            "name": new_consumer.name,

            "email": new_consumer.email,

            "organization": new_consumer.organization,

            "created_at": new_consumer.created_at

        }

    }


# --------------------------------
# GET ALL CONSUMERS
# ADMIN ONLY
# --------------------------------

@app.get("/api/v1/consumers")
def get_consumers(

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    consumers = db.query(Consumer).all()

    return {

        "total_consumers": len(consumers),

        "consumers": [

            {

                "id": consumer.id,

                "name": consumer.name,

                "email": consumer.email,

                "organization": consumer.organization,

                "created_at": consumer.created_at

            }

            for consumer in consumers

        ]

    }


# --------------------------------
# GENERATE API KEY
# ADMIN ONLY
# --------------------------------

@app.post("/api/v1/consumers/{consumer_id}/api-keys")
def create_api_key(

    consumer_id: int,

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    consumer = (

        db.query(Consumer)

        .filter(Consumer.id == consumer_id)

        .first()

    )

    if not consumer:

        raise HTTPException(
            status_code=404,
            detail="Consumer not found"
        )

    raw_key = generate_api_key()

    hashed_key = hash_api_key(raw_key)

    new_api_key = APIKey(

        consumer_id=consumer.id,

        key_hash=hashed_key,

        key_prefix=raw_key[:16],

        is_active=True

    )

    db.add(new_api_key)

    try:

        db.commit()
        db.refresh(new_api_key)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Could not generate API key"
        )

    return {

        "message": "API key generated successfully",

        "consumer": consumer.name,

        "api_key": raw_key,

        "key_id": new_api_key.id,

        "warning": "Copy this key now. It cannot be viewed again."

    }


# --------------------------------
# GET ALL API KEYS
# ADMIN ONLY
# --------------------------------

@app.get("/api/v1/api-keys")
def get_api_keys(
    db: Session = Depends(get_db),
    admin_access: bool = Depends(verify_admin_access)
):
    api_keys = (
        db.query(APIKey)
        .order_by(APIKey.id.desc())
        .all()
    )

    return {
        "total_api_keys": len(api_keys),
        "api_keys": [
            {
                "id": key.id,
                "consumer_id": key.consumer_id,
                "consumer_name": (
                    db.query(Consumer)
                    .filter(Consumer.id == key.consumer_id)
                    .first()
                    .name
                ),
                "key_prefix": key.key_prefix,
                "is_active": key.is_active,
                "last_used_at": key.last_used_at
            }
            for key in api_keys
        ]
    }

# --------------------------------
# REVOKE API KEY
# ADMIN ONLY
# --------------------------------

@app.delete("/api/v1/api-keys/{key_id}")
def revoke_api_key(

    key_id: int,

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    api_key_record = (

        db.query(APIKey)

        .filter(APIKey.id == key_id)

        .first()

    )

    if not api_key_record:

        raise HTTPException(
            status_code=404,
            detail="API key not found"
        )

    api_key_record.is_active = False

    db.commit()

    # Clear its in-memory rate-limit history.

    with rate_limit_lock:
        request_history.pop(key_id, None)

    return {

        "message": "API key revoked successfully",

        "key_id": key_id

    }


# --------------------------------
# API USAGE REPORT
# ADMIN ONLY
# --------------------------------

@app.get("/api/v1/usage")
def get_api_usage(

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    total_requests = db.query(APIUsage).count()

    consumers = db.query(Consumer).all()

    consumer_reports = []

    for consumer in consumers:

        request_count = (

            db.query(APIUsage)

            .filter(
                APIUsage.consumer_id == consumer.id
            )

            .count()

        )

        consumer_reports.append({

            "consumer_id": consumer.id,

            "consumer_name": consumer.name,

            "email": consumer.email,

            "total_requests": request_count

        })

    recent_requests = (

        db.query(APIUsage)

        .order_by(APIUsage.id.desc())

        .limit(20)

        .all()

    )

    return {

        "total_requests": total_requests,

        "consumer_usage": consumer_reports,

        "recent_requests": [

            {

                "consumer_id": item.consumer_id,

                "api_key_id": item.api_key_id,

                "endpoint": item.endpoint,

                "method": item.method,

                "status_code": item.status_code,

                "created_at": item.created_at

            }

            for item in recent_requests

        ]

    }
