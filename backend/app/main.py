"""FastAPI application entrypoint for MedNex OPD Triage & Patient Prioritization System."""

from __future__ import annotations

from contextlib import asynccontextmanager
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
from backend.app.routers import analytics, auth, departments, patients, queue, simulation, system, triage, voice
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


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    path = request.url.path
    sync_needed = is_cloud_sync_enabled() and path.startswith("/api/")
    if sync_needed and path not in ("/api/voice/transcribe", "/api/simulation", "/api/health"):
        db = SessionLocal()
        try:
            hydrate_db_from_cloud(db)
            ensure_base_records(db)
        finally:
            db.close()

    response = await call_next(request)

    if (
        sync_needed
        and request.method in ("POST", "PUT", "PATCH", "DELETE")
        and response.status_code < 400
        and path not in ("/api/auth/login", "/api/auth/clinician-session", "/api/simulation", "/api/voice/transcribe")
    ):
        db = SessionLocal()
        try:
            push_db_to_cloud(db, source=path)
        finally:
            db.close()

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
