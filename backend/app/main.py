import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Deque, Dict

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import api_router
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.seed import init_seed_data

logger = logging.getLogger("taskflow")

# Lightweight per-process rate limiter for auth endpoints (use Redis for multi-instance prod)
_auth_request_log: Dict[str, Deque[float]] = defaultdict(deque)
_AUTH_RATE_LIMITED_PATHS = (
    f"{settings.API_V1_STR}/auth/login",
    f"{settings.API_V1_STR}/auth/google",
    f"{settings.API_V1_STR}/auth/switch-persona",
)

def _is_rate_limited(client_ip: str, now: float) -> bool:
    window = 60.0
    limit = max(1, settings.AUTH_RATE_LIMIT_PER_MINUTE)
    bucket = _auth_request_log[client_ip]
    while bucket and (now - bucket[0]) > window:
        bucket.popleft()
    if len(bucket) >= limit:
        return True
    bucket.append(now)
    return False

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Note: Phase 3.1 replaces create_all with Alembic migrations.
    if settings.ENVIRONMENT in ("development", "demo"):
        Base.metadata.create_all(bind=engine)

    # Seed only when explicitly enabled in non-production environments.
    if settings.should_seed_data:
        db = SessionLocal()
        try:
            init_seed_data(db)
        except Exception as err:
            logger.warning("Seed initialization warning: %s", err)
        finally:
            db.close()
    yield

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="TaskFlow API: Evidence-Driven Work Verification & Multi-Tenant Task Intelligence",
    version="2.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if not settings.is_production else None,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)

# Strict configurable CORS allowlist (never '*' with allow_credentials=True)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-GitHub-Event", "X-GitHub-Delivery", "X-Hub-Signature-256"],
)

@app.middleware("http")
async def security_and_limits_middleware(request: Request, call_next):
    # Request size limit check
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.MAX_REQUEST_SIZE_BYTES:
                return JSONResponse(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    content={"detail": "Request payload exceeds maximum allowed size."},
                )
        except ValueError:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Invalid Content-Length header."},
            )

    # Auth endpoint rate limiting
    if request.method == "POST" and request.url.path in _AUTH_RATE_LIMITED_PATHS:
        client_ip = request.client.host if request.client else "unknown"
        if _is_rate_limited(client_ip, time.monotonic()):
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many authentication attempts. Please try again later."},
                headers={"Retry-After": "60"},
            )

    response = await call_next(request)

    # Baseline security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"

    return response

@app.exception_handler(Exception)
async def safe_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred."},
    )

app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": "2.0.0",
        "environment": settings.ENVIRONMENT,
    }

@app.get("/ready", tags=["System"])
def readiness_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "database": "unavailable"},
        )
