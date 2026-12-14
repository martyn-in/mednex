"""FastAPI application entrypoint for MedNex OPD Triage & Patient Prioritization System."""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.config import settings
from backend.app.database import Base, SessionLocal, engine, ensure_sqlite_migrations
from backend.app.demo_seed import ensure_base_records, seed_demo_patients
from backend.app.models import Patient
from backend.app.routers import analytics, auth, departments, patients, queue, simulation, system, triage
from backend.app.triage_service import model_registry


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_sqlite_migrations()
    Base.metadata.create_all(bind=engine)
    model_registry.load()
    db = SessionLocal()
    try:
        ensure_base_records(db)
        if settings.SEED_DEMO_ON_STARTUP and db.query(Patient).count() == 0:
            seed_demo_patients(db)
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
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"):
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
