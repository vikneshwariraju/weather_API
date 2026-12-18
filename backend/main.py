import os
import time
import threading
import secrets
import hashlib
import httpx

from collections import deque
from datetime import datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash

from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    Header,
    Request,
    Response
)

from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from pydantic import BaseModel, Field

from database import engine, get_db, SessionLocal

from models import (
    Base,
    Consumer,
    APIKey,
    APIUsage,
    AccessRequest
)


# ========================================
# ENVIRONMENT CONFIGURATION
# ========================================

load_dotenv()

ADMIN_SECRET = os.getenv("ADMIN_SECRET")
ENCRYPTION_KEY = os.getenv("API_KEY_ENCRYPTION_KEY")
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")

# Which provider is asked first: "openweather" (default) or "openmeteo".
# The other one is used automatically as a backup if the first fails.
WEATHER_PROVIDER = os.getenv("WEATHER_PROVIDER", "openweather").strip().lower()

if WEATHER_PROVIDER not in ("openweather", "openmeteo"):
    WEATHER_PROVIDER = "openweather"

if not ADMIN_SECRET:
    raise RuntimeError("ADMIN_SECRET is missing in .env")

if not ENCRYPTION_KEY:
    raise RuntimeError("API_KEY_ENCRYPTION_KEY is missing in .env")

try:
    cipher = Fernet(ENCRYPTION_KEY.encode())
except Exception:
    raise RuntimeError("Invalid API_KEY_ENCRYPTION_KEY")

password_hasher = PasswordHash.recommended()


# ========================================
# DATABASE TABLE CREATION
# ========================================

Base.metadata.create_all(bind=engine)


# ========================================
# FASTAPI APPLICATION
# ========================================

app = FastAPI(
    title="WeatherHub API",
    version="1.0.0",
    description="WeatherHub API: OpenWeather and Open-Meteo with automatic fallback"
)


# ========================================
# CORS
# ========================================

# Browser apps on other machines are only allowed if their origin is listed in
# CORS_ORIGINS (comma separated), or CORS_ORIGINS=* to allow any origin.
# Server-to-server clients (curl, Python, Postman) are never affected by CORS.
# Authentication uses the X-API-Key header, not cookies, so credentials are off.

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:5500,http://127.0.0.1:5500"
)

CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Cache",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "Retry-After"
    ],
)


# ========================================
# RATE LIMIT
# ========================================

RATE_LIMIT = 10
RATE_WINDOW = 60

request_history = {}
rate_limit_lock = threading.Lock()


def check_rate_limit(api_key_id: int):

    current_time = time.monotonic()

    with rate_limit_lock:

        if api_key_id not in request_history:
            request_history[api_key_id] = deque()

        requests = request_history[api_key_id]

        while requests and current_time - requests[0] >= RATE_WINDOW:
            requests.popleft()

        if len(requests) >= RATE_LIMIT:

            oldest_request = requests[0]

            retry_after = max(
                1,
                int(RATE_WINDOW - (current_time - oldest_request)) + 1
            )

            return False, 0, retry_after

        requests.append(current_time)

        remaining = RATE_LIMIT - len(requests)

        return True, remaining, 0


# ========================================
# CITY CONFIGURATION
# ========================================

CITIES = {
    "chennai": {
        "latitude": 13.0827,
        "longitude": 80.2707
    },
    "bengaluru": {
        "latitude": 12.9716,
        "longitude": 77.5946
    },
    "mumbai": {
        "latitude": 19.0760,
        "longitude": 72.8777
    },
    "hyderabad": {
        "latitude": 17.3850,
        "longitude": 78.4867
    },
    "delhi": {
        "latitude": 28.6139,
        "longitude": 77.2090
    },
    "coimbatore": {
        "latitude": 11.0168,
        "longitude": 76.9558
    }
}


CityName = Literal[
    "chennai",
    "bengaluru",
    "mumbai",
    "hyderabad",
    "delhi",
    "coimbatore"
]


# ========================================
# REQUEST SCHEMAS
# ========================================

class ConsumerCreate(BaseModel):
    name: str
    email: str
    organization: str | None = None


class AccessRequestCreate(BaseModel):

    name: str = Field(min_length=2, max_length=100)

    email: str = Field(min_length=5, max_length=150)

    organization: str | None = None

    purpose: str = Field(min_length=5, max_length=500)

    password: str = Field(min_length=8, max_length=128)


class DeveloperLogin(BaseModel):

    email: str

    password: str


# ========================================
# PASSWORD HELPERS
# ========================================

def hash_password(password: str):

    return password_hasher.hash(password)


def verify_password(password: str, stored_hash: str):

    try:
        return password_hasher.verify(password, stored_hash)
    except Exception:
        return False


# ========================================
# API KEY HELPERS
# ========================================

def hash_api_key(api_key: str):

    return hashlib.sha256(
        api_key.encode("utf-8")
    ).hexdigest()


def generate_api_key():

    return "wh_live_" + secrets.token_urlsafe(32)


def encrypt_api_key(api_key: str):

    return cipher.encrypt(
        api_key.encode("utf-8")
    ).decode("utf-8")


def decrypt_api_key(encrypted_key: str):

    try:
        return cipher.decrypt(
            encrypted_key.encode("utf-8")
        ).decode("utf-8")

    except (InvalidToken, ValueError):
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve API key. Contact administrator."
        )


def create_api_key_record(db: Session, consumer_id: int):

    raw_key = generate_api_key()

    new_api_key = APIKey(
        consumer_id=consumer_id,
        key_hash=hash_api_key(raw_key),
        key_prefix=raw_key[:16],
        encrypted_key=encrypt_api_key(raw_key),
        is_active=True
    )

    db.add(new_api_key)

    return raw_key, new_api_key


# ========================================
# ADMIN AUTHENTICATION
# ========================================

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

    if not secrets.compare_digest(x_admin_secret, ADMIN_SECRET):
        raise HTTPException(
            status_code=403,
            detail="Invalid admin secret"
        )

    return True



# ========================================
# WEATHER CONDITION
# ========================================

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


# ========================================
# WEATHER PROVIDERS: OPEN-METEO + OPENWEATHER FALLBACK
# ========================================

def openweather_condition_to_code(weather_id: int, cloud_cover: int = 0):
    """Convert OpenWeather condition groups to approximate WMO codes."""
    if 200 <= weather_id < 300:
        return 95  # Thunderstorm
    if 300 <= weather_id < 400:
        return 51  # Drizzle
    if 500 <= weather_id < 600:
        return 61  # Rain
    if 600 <= weather_id < 700:
        return 71  # Snow
    if 700 <= weather_id < 800:
        return 45  # Mist / fog / atmosphere
    if weather_id == 800:
        return 0   # Clear
    if weather_id > 800:
        return 3 if cloud_cover >= 80 else 2
    return 0


def fetch_openweather_current(params):
    """Fetch current weather from OpenWeather and normalize its response."""
    if not OPENWEATHER_API_KEY:
        raise RuntimeError("OPENWEATHER_API_KEY is not configured")

    url = "https://api.openweathermap.org/data/2.5/weather"
    openweather_params = {
        "lat": params["latitude"],
        "lon": params["longitude"],
        "appid": OPENWEATHER_API_KEY,
        "units": "metric"
    }

    response = httpx.get(url, params=openweather_params, timeout=15)
    response.raise_for_status()
    payload = response.json()

    main = payload.get("main", {})
    wind = payload.get("wind", {})
    clouds = payload.get("clouds", {})
    weather_items = payload.get("weather", [])
    weather_item = weather_items[0] if weather_items else {}

    cloud_cover = int(clouds.get("all", 0))
    weather_code = openweather_condition_to_code(
        int(weather_item.get("id", 800)), cloud_cover
    )

    observed_at = datetime.fromtimestamp(
        int(payload.get("dt", time.time())), timezone.utc
    ).astimezone(ZoneInfo("Asia/Kolkata"))

    sunrise = payload.get("sys", {}).get("sunrise")
    sunset = payload.get("sys", {}).get("sunset")
    now_timestamp = int(payload.get("dt", time.time()))
    is_day = 1 if sunrise and sunset and sunrise <= now_timestamp < sunset else 0

    current = {
        "temperature_2m": main.get("temp"),
        "relative_humidity_2m": main.get("humidity"),
        "apparent_temperature": main.get("feels_like"),
        "precipitation": payload.get("rain", {}).get("1h", 0)
                         + payload.get("snow", {}).get("1h", 0),
        "weather_code": weather_code,
        "cloud_cover": cloud_cover,
        # OpenWeather returns m/s; convert to km/h to match Open-Meteo
        "wind_speed_10m": round((wind.get("speed") or 0) * 3.6, 1),
        "is_day": is_day,
        "time": observed_at.strftime("%Y-%m-%dT%H:%M")
    }

    return {
        "current": current,
        "current_units": {
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "apparent_temperature": "°C",
            "precipitation": "mm",
            "cloud_cover": "%",
            "wind_speed_10m": "km/h"
        },
        "provider": "OpenWeather"
    }


def fetch_openweather_forecast(params):
    """Build daily forecast data from OpenWeather's free 5-day / 3-hour forecast.

    The free plan has no 7-day daily endpoint, so the 3-hour slots are grouped
    by local (IST) date. The result uses the same shape as Open-Meteo's "daily".
    """
    if not OPENWEATHER_API_KEY:
        raise RuntimeError("OPENWEATHER_API_KEY is not configured")

    response = httpx.get(
        "https://api.openweathermap.org/data/2.5/forecast",
        params={
            "lat": params["latitude"],
            "lon": params["longitude"],
            "appid": OPENWEATHER_API_KEY,
            "units": "metric"
        },
        timeout=15
    )
    response.raise_for_status()
    slots = response.json()["list"]

    ist = ZoneInfo("Asia/Kolkata")
    days = {}

    for slot in slots:
        day = datetime.fromtimestamp(int(slot["dt"]), timezone.utc).astimezone(ist).strftime("%Y-%m-%d")
        main = slot.get("main", {})
        weather_id = int((slot.get("weather") or [{}])[0].get("id", 800))
        cloud_cover = int(slot.get("clouds", {}).get("all", 0))

        entry = days.setdefault(day, {
            "temps_max": [], "temps_min": [], "feels": [],
            "rain": 0.0, "pop": 0.0, "wind": 0.0, "codes": []
        })

        entry["temps_max"].append(main.get("temp_max", main.get("temp")))
        entry["temps_min"].append(main.get("temp_min", main.get("temp")))
        entry["feels"].append(main.get("feels_like"))
        entry["rain"] += slot.get("rain", {}).get("3h", 0) + slot.get("snow", {}).get("3h", 0)
        entry["pop"] = max(entry["pop"], float(slot.get("pop", 0)))
        entry["wind"] = max(entry["wind"], float(slot.get("wind", {}).get("speed", 0)))
        entry["codes"].append(openweather_condition_to_code(weather_id, cloud_cover))

    dates = sorted(days)

    daily = {
        "time": dates,
        "weather_code": [max(days[d]["codes"]) for d in dates],
        "temperature_2m_max": [round(max(days[d]["temps_max"]), 1) for d in dates],
        "temperature_2m_min": [round(min(days[d]["temps_min"]), 1) for d in dates],
        "apparent_temperature_max": [round(max(days[d]["feels"]), 1) for d in dates],
        "precipitation_sum": [round(days[d]["rain"], 1) for d in dates],
        "precipitation_probability_max": [round(days[d]["pop"] * 100) for d in dates],
        # OpenWeather gives m/s; convert to km/h to match Open-Meteo
        "wind_speed_10m_max": [round(days[d]["wind"] * 3.6, 1) for d in dates],
    }

    return {"daily": daily, "provider": "OpenWeather"}


def fetch_openmeteo(params):
    response = httpx.get(
        "https://api.open-meteo.com/v1/forecast",
        params=params,
        timeout=15
    )
    response.raise_for_status()
    data = response.json()
    data["provider"] = "Open-Meteo"
    return data


def describe_error(error: Exception):
    """Short, safe error text. httpx errors contain the full URL (with the API key)."""
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    return type(error).__name__


def fetch_weather(params):
    """Ask the preferred provider first, then the other one as a backup."""
    wants_current = "current" in params

    providers = ["openweather", "openmeteo"]

    if WEATHER_PROVIDER == "openmeteo":
        providers.reverse()

    if not OPENWEATHER_API_KEY:
        providers.remove("openweather")

    errors = []

    for provider in providers:
        try:
            if provider == "openmeteo":
                return fetch_openmeteo(params)

            if wants_current:
                return fetch_openweather_current(params)

            return fetch_openweather_forecast(params)

        except (httpx.HTTPError, ValueError, KeyError, RuntimeError) as error:
            errors.append(f"{provider}: {describe_error(error)}")

    print("Weather providers failed ->", "; ".join(errors))

    raise HTTPException(
        status_code=502,
        detail="Weather providers are currently unavailable"
    )


# ========================================
# WEATHER CACHE
# ========================================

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


# ========================================
# API USAGE TRACKING MIDDLEWARE
# ========================================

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


# ========================================
# API KEY VERIFICATION
# ========================================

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

    x_api_key = x_api_key.strip()

    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key is required")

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

    request.state.consumer_id = api_key_record.consumer_id
    request.state.api_key_id = api_key_record.id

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

    api_key_record.last_used_at = datetime.now(timezone.utc)

    db.commit()

    return api_key_record


# ========================================
# HOME
# ========================================

@app.get("/")
def home():

    return {
        "message": "Welcome to WeatherHub API",
        "status": "running"
    }


# ========================================
# HEALTH CHECK
# ========================================

@app.get("/api/v1/health")
def health_check():

    return {
        "status": "healthy",
        "service": "WeatherHub API"
    }


# ========================================
# DEVELOPER: SUBMIT ACCESS REQUEST
# ========================================

@app.post("/api/v1/access-requests", status_code=201)
def submit_access_request(

    request_data: AccessRequestCreate,

    db: Session = Depends(get_db)

):

    name = request_data.name.strip()
    email = request_data.email.strip().lower()
    purpose = request_data.purpose.strip()

    organization = (
        request_data.organization.strip()
        if request_data.organization
        else None
    )

    if not name or not email or not purpose:
        raise HTTPException(
            status_code=400,
            detail="Name, email and purpose are required"
        )

    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(
            status_code=400,
            detail="Please provide a valid email address"
        )

    existing_consumer = (
        db.query(Consumer)
        .filter(Consumer.email == email)
        .first()
    )

    if existing_consumer:
        raise HTTPException(
            status_code=409,
            detail="This email already has an account"
        )

    existing_request = (
        db.query(AccessRequest)
        .filter(
            AccessRequest.email == email,
            AccessRequest.status == "pending"
        )
        .first()
    )

    if existing_request:
        raise HTTPException(
            status_code=409,
            detail="You already have a pending access request"
        )

    new_request = AccessRequest(
        name=name,
        email=email,
        organization=organization,
        purpose=purpose,
        password_hash=hash_password(request_data.password),
        status="pending"
    )

    db.add(new_request)

    try:

        db.commit()
        db.refresh(new_request)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Unable to submit request. Please try again."
        )

    return {
        "message": "Access request submitted successfully",
        "request_id": new_request.id,
        "status": new_request.status
    }


# ========================================
# ADMIN: GET ACCESS REQUESTS
# ========================================

@app.get("/api/v1/access-requests")
def get_access_requests(

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    requests = (
        db.query(AccessRequest)
        .order_by(AccessRequest.id.desc())
        .all()
    )

    return {
        "total_requests": len(requests),

        "pending_requests": sum(
            1 for item in requests
            if item.status == "pending"
        ),

        "requests": [
            {
                "id": item.id,
                "name": item.name,
                "email": item.email,
                "organization": item.organization,
                "purpose": item.purpose,
                "status": item.status,
                "created_at": item.created_at
            }
            for item in requests
        ]
    }


# ========================================
# ADMIN: APPROVE ACCESS REQUEST
# ========================================

@app.patch("/api/v1/access-requests/{request_id}/approve")
def approve_access_request(

    request_id: int,

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    access_request = (
        db.query(AccessRequest)
        .filter(AccessRequest.id == request_id)
        .first()
    )

    if not access_request:
        raise HTTPException(
            status_code=404,
            detail="Access request not found"
        )

    if access_request.status != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Request is already {access_request.status}"
        )

    if not access_request.password_hash:
        raise HTTPException(
            status_code=400,
            detail="This request has no password set. Ask the developer to submit a new request."
        )

    existing_consumer = (
        db.query(Consumer)
        .filter(Consumer.email == access_request.email)
        .first()
    )

    if existing_consumer:
        raise HTTPException(
            status_code=409,
            detail="A consumer with this email already exists"
        )

    new_consumer = Consumer(
        name=access_request.name,
        email=access_request.email,
        organization=access_request.organization,
        password_hash=access_request.password_hash
    )

    try:

        db.add(new_consumer)
        db.flush()

        raw_key, new_api_key = create_api_key_record(
            db,
            new_consumer.id
        )

        access_request.status = "approved"

        db.commit()

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Could not approve access request"
        )

    return {
        "message": "Access request approved successfully",
        "request_id": request_id,
        "consumer": {
            "id": new_consumer.id,
            "name": new_consumer.name,
            "email": new_consumer.email
        },
        "key_id": new_api_key.id,
        "message_for_developer": "Your access has been approved. You can now log in to get your API key."
    }


# ========================================
# ADMIN: REJECT ACCESS REQUEST
# ========================================

@app.patch("/api/v1/access-requests/{request_id}/reject")
def reject_access_request(

    request_id: int,

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    access_request = (
        db.query(AccessRequest)
        .filter(AccessRequest.id == request_id)
        .first()
    )

    if not access_request:
        raise HTTPException(
            status_code=404,
            detail="Access request not found"
        )

    if access_request.status != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Request is already {access_request.status}"
        )

    access_request.status = "rejected"

    db.commit()

    return {
        "message": "Access request rejected successfully",
        "request_id": request_id,
        "status": "rejected"
    }


# ========================================
# DEVELOPER: LOGIN
# ========================================

@app.post("/api/v1/auth/login")
def developer_login(

    login_data: DeveloperLogin,

    db: Session = Depends(get_db)

):

    email = login_data.email.strip().lower()

    consumer = (
        db.query(Consumer)
        .filter(Consumer.email == email)
        .first()
    )

    if not consumer or not consumer.password_hash:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not verify_password(
        login_data.password,
        consumer.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    api_key_record = (
        db.query(APIKey)
        .filter(
            APIKey.consumer_id == consumer.id,
            APIKey.is_active == True
        )
        .order_by(APIKey.id.desc())
        .first()
    )

    if not api_key_record:
        raise HTTPException(
            status_code=403,
            detail="Your account does not have an active API key"
        )

    if not api_key_record.encrypted_key:
        raise HTTPException(
            status_code=403,
            detail="Your API key needs to be regenerated. Contact administrator."
        )

    raw_key = decrypt_api_key(
        api_key_record.encrypted_key
    )

    api_key_record.last_used_at = datetime.now(timezone.utc)

    db.commit()

    return {
        "message": "Login successful",

        "consumer": {
            "id": consumer.id,
            "name": consumer.name,
            "email": consumer.email,
            "organization": consumer.organization
        },

        "api_key": raw_key,

        "key_prefix": api_key_record.key_prefix,

        "api_base_url": os.getenv(
            "PUBLIC_API_BASE_URL",
            "http://127.0.0.1:8000"
        )
    }


# ========================================
# DEVELOPER: GET MY ACCOUNT
# ========================================

@app.get("/api/v1/developer/me")
def developer_me(

    api_key: APIKey = Depends(verify_api_key),

    db: Session = Depends(get_db)

):

    consumer = (
        db.query(Consumer)
        .filter(Consumer.id == api_key.consumer_id)
        .first()
    )

    if not consumer:
        raise HTTPException(
            status_code=404,
            detail="Developer account not found"
        )

    return {
        "consumer": {
            "id": consumer.id,
            "name": consumer.name,
            "email": consumer.email,
            "organization": consumer.organization
        },
        "key_prefix": api_key.key_prefix,
        "status": "active"
    }


# ========================================
# GET CITIES
# ========================================

@app.get("/api/v1/cities")
def get_cities():

    return {
        "total_cities": len(CITIES),
        "cities": list(CITIES.keys())
    }


# ========================================
# CURRENT WEATHER
# ========================================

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
        "condition": get_weather_condition(current["weather_code"]),
        "weather_code": current["weather_code"],
        "cloud_cover": current["cloud_cover"],
        "wind_speed": current["wind_speed_10m"],
        "day_status": (
            "Day" if current["is_day"] == 1 else "Night"
        ),
        "units": data.get("current_units", {}),
        "time": current["time"],
        "provider": data.get("provider", "Open-Meteo"),
        "consumer_id": api_key.consumer_id
    }


# ========================================
# SEVEN DAY FORECAST
# ========================================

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
            "condition": get_weather_condition(daily["weather_code"][i]),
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
        "provider": data.get("provider"),
        "consumer_id": api_key.consumer_id,
        "forecast": forecast
    }


# ========================================
# ADMIN: REGISTER CONSUMER
# ========================================

@app.post("/api/v1/consumers", status_code=201)
def register_consumer(

    consumer: ConsumerCreate,

    db: Session = Depends(get_db),

    admin_access: bool = Depends(verify_admin_access)

):

    consumer_email = consumer.email.strip().lower()

    existing_consumer = (
        db.query(Consumer)
        .filter(Consumer.email == consumer_email)
        .first()
    )

    if existing_consumer:
        raise HTTPException(
            status_code=409,
            detail="Consumer with this email already exists"
        )

    new_consumer = Consumer(
        name=consumer.name.strip(),
        email=consumer_email,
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


# ========================================
# ADMIN: GET CONSUMERS
# ========================================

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


# ========================================
# ADMIN: GENERATE API KEY
# ========================================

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

    raw_key, new_api_key = create_api_key_record(
        db,
        consumer.id
    )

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
        "warning": "Copy this key now."
    }


# ========================================
# ADMIN: GET API KEYS
# ========================================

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

    result = []

    for key in api_keys:

        consumer = (
            db.query(Consumer)
            .filter(Consumer.id == key.consumer_id)
            .first()
        )

        result.append({
            "id": key.id,
            "consumer_id": key.consumer_id,
            "consumer_name": consumer.name if consumer else None,
            "key_prefix": key.key_prefix,
            "is_active": key.is_active,
            "last_used_at": key.last_used_at
        })

    return {
        "total_api_keys": len(api_keys),
        "api_keys": result
    }


# ========================================
# ADMIN: REVOKE API KEY
# ========================================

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

    with rate_limit_lock:
        request_history.pop(key_id, None)

    return {
        "message": "API key revoked successfully",
        "key_id": key_id
    }


# ========================================
# ADMIN: API USAGE REPORT
# ========================================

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
            .filter(APIUsage.consumer_id == consumer.id)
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

print("ACTIVE CORS_ORIGINS:", CORS_ORIGINS)