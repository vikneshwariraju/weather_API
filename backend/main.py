
import os
import time
import threading
import secrets
import hashlib
import smtplib
import httpx

from collections import deque
from datetime import datetime, timezone
from typing import Literal
from email.message import EmailMessage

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
    description="Weather API provider using FastAPI, PostgreSQL and Open-Meteo"
)


# ========================================
# CORS
# ========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://10.170.21.31:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
# EMAIL NOTIFICATION
# ========================================

def send_admin_notification(request_data):

    admin_email = os.getenv("ADMIN_NOTIFICATION_EMAIL")
    sender_email = os.getenv("SMTP_EMAIL")
    sender_password = os.getenv("SMTP_APP_PASSWORD")

    if not all([admin_email, sender_email, sender_password]):
        print("Email notification skipped: SMTP settings missing.")
        return False

    message = EmailMessage()

    message["Subject"] = "New WeatherHub API Access Request"
    message["From"] = sender_email
    message["To"] = admin_email

    message.set_content(
        f"""
A new developer requested WeatherHub API access.

Name: {request_data.name}
Email: {request_data.email}
Organization: {request_data.organization or "Not provided"}
Purpose: {request_data.purpose}

Open your WeatherHub Admin Dashboard to review the request.
"""
    )

    try:

        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:

            server.starttls()
            server.login(sender_email, sender_password)
            server.send_message(message)

        print("Admin notification email sent.")
        return True

    except Exception as error:

        print("Email notification failed:", error)
        return False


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
# OPEN-METEO REQUEST
# ========================================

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

    email_sent = send_admin_notification(new_request)

    return {
        "message": "Access request submitted successfully",
        "request_id": new_request.id,
        "status": new_request.status,
        "email_notification_sent": email_sent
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
        "provider": "Open-Meteo",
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
