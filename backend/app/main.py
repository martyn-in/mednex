"""FastAPI application entrypoint for MedNex OPD Triage & Patient Prioritization System."""

from __future__ import annotations

from collections import defaultdict, deque
from contextlib import asynccontextmanager
import threading
import time
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.cloud_sync import hydrate_db_from_cloud, is_cloud_sync_enabled, push_db_to_cloud
from backend.app.config import settings
from backend.app.database import Base, SessionLocal, engine
from backend.app.demo_seed import ensure_base_records, seed_demo_patients
from backend.app.models import Patient
from backend.app.routers import analytics, auth, departments, patients, queue, simulation, system, triage, vision, voice
from backend.app.triage_service import model_registry


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    model_registry.load()
    db = SessionLocal()
    try:
        if is_cloud_sync_enabled():
            hydrate_db_from_cloud(db)
        ensure_base_records(db)
        if settings.SEED_DEMO_ON_STARTUP and db.query(Patient).count() == 0:
            seed_demo_patients(db)
        if is_cloud_sync_enabled():
            push_db_to_cloud(db, source="startup")
    finally:
        db.close()
    yield


app = FastAPI(
    title="MedNex OPD Triage API",
    description=(
        "AI-Assisted OPD Triage & Patient Prioritization System (HC-01). "
        "Clinical decision support requiring qualified clinician confirmation."
    ),
    version="2.0.0",
    docs_url=None if settings.ENV == "production" else "/docs",
    redoc_url=None,
    lifespan=lifespan,
)


MAX_JSON_BODY_BYTES = 2 * 1024 * 1024  # 2 MB limit for JSON payloads
MAX_VOICE_BODY_BYTES = 11 * 1024 * 1024  # 11 MB limit for voice multipart uploads
MAX_VISION_BODY_BYTES = 21 * 1024 * 1024  # 21 MB limit for visual check (up to 4 x 5 MB images + multipart overhead)

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_LAST_RATE_PRUNE = 0.0
_RATE_PRUNE_INTERVAL_SEC = 120.0


def _client_ip(request: Request) -> str:
    """
    Resolve client IP without blindly trusting the leftmost X-Forwarded-For entry.
    Uses the right-indexed hop matching TRUSTED_PROXY_COUNT, else request.client.host.
    """
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff and settings.TRUSTED_PROXY_COUNT > 0:
        hops = [h.strip() for h in xff.split(",") if h.strip()]
        if hops:
            idx = max(0, len(hops) - settings.TRUSTED_PROXY_COUNT)
            return hops[idx]
    return request.client.host if request.client else "unknown"


def _allow_request_rate(bucket_key: str, max_hits: int, window_sec: float = 60.0) -> bool:
    """
    Sliding-window rate limiter with periodic stale-bucket eviction.
    Production multi-instance deployments should front this with Redis/Upstash or edge WAF rules.
    """
    global _LAST_RATE_PRUNE
    now = time.monotonic()
    cutoff = now - window_sec
    with _RATE_LOCK:
        if now - _LAST_RATE_PRUNE >= _RATE_PRUNE_INTERVAL_SEC:
            stale_keys = [k for k, d in _RATE_BUCKETS.items() if not d or d[-1] < cutoff]
            for k in stale_keys:
                _RATE_BUCKETS.pop(k, None)
            _LAST_RATE_PRUNE = now
        dq = _RATE_BUCKETS[bucket_key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= max_hits:
            return False
        dq.append(now)
        return True


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    path = request.url.path
    client_host = request.client.host if request.client else ""
    is_local_test = client_host == "testclient" or "test_mednex.db" in settings.DATABASE_URL

    # Enforce request body size limits before handling
    content_length_hdr = request.headers.get("content-length")
    if content_length_hdr and content_length_hdr.isdigit():
        if path == "/api/vision/assess":
            limit = MAX_VISION_BODY_BYTES
        elif path == "/api/voice/transcribe":
            limit = MAX_VOICE_BODY_BYTES
        else:
            limit = MAX_JSON_BODY_BYTES
        if int(content_length_hdr) > limit:
            return JSONResponse(
                status_code=413,
                content={"error": "payload_too_large", "detail": "Request payload exceeds server safety limit."},
            )

    # Apply lightweight sliding-window rate limits against brute force / flood abuse
    if not is_local_test and path.startswith("/api/"):
        ip = _client_ip(request)
        if path in ("/api/auth/login", "/api/auth/clinician-session"):
            if not _allow_request_rate(f"auth:{ip}:{path}", max_hits=25, window_sec=60.0):
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "60"},
                    content={"detail": "Too many authentication requests. Please retry in a minute."},
                )
        elif request.method == "POST" and path in (
            "/api/voice/transcribe",
            "/api/vision/assess",
            "/api/patients",
            "/api/triage",
            "/api/simulation",
        ):
            if not _allow_request_rate(f"write:{ip}:{path}", max_hits=45, window_sec=60.0):
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "60"},
                    content={"detail": "Rate limit reached. Please pause briefly before submitting again."},
                )

    sync_needed = is_cloud_sync_enabled() and path.startswith("/api/")
    if sync_needed and path not in ("/api/voice/transcribe", "/api/vision/assess", "/api/simulation", "/api/health"):
        db = SessionLocal()
        try:
            hydrate_db_from_cloud(db)
            ensure_base_records(db)
        finally:
            db.close()

    response = await call_next(request)

    is_mutating = request.method in ("POST", "PUT", "PATCH", "DELETE")
    skip_push_paths = (
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/clinician-session",
        "/api/auth/doctor-session",
        "/api/simulation",
        "/api/voice/transcribe",
        "/api/vision/assess",
    )
    if sync_needed and is_mutating and response.status_code < 400 and path not in skip_push_paths:
        db = SessionLocal()
        try:
            pushed = push_db_to_cloud(db, source=path)
            if not pushed:
                return JSONResponse(
                    status_code=503,
                    content={
                        "error": "persistence_unavailable",
                        "detail": "Changes could not be durably persisted to cloud storage. Please retry.",
                    },
                )
        finally:
            db.close()

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": "validation_error",
            "detail": "Input validation failed; invalid values were rejected without silent correction.",
            "fields": jsonable_encoder(exc.errors()),
        },
    )


app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(triage.router)
app.include_router(queue.router)
app.include_router(departments.router)
app.include_router(analytics.router)
app.include_router(simulation.router)
app.include_router(system.router)
app.include_router(voice.router)
app.include_router(vision.router)
