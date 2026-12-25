"""Waiting-time queue simulation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.auth import require_roles
from backend.app.database import get_db
from backend.app.models import UserAccount
from backend.app.schemas import SimulationRequest
from backend.app.simulation import run_waiting_time_simulation

router = APIRouter(prefix="/api", tags=["Simulation"])

MAX_NON_ADMIN_SIM_PATIENTS = 200


@router.post("/simulation")
def simulate_opd_queue(
    payload: SimulationRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    if user.role != "admin" and payload.num_patients > MAX_NON_ADMIN_SIM_PATIENTS:
        raise HTTPException(
            status_code=403,
            detail=f"Non-admin simulation requests are capped at {MAX_NON_ADMIN_SIM_PATIENTS} patients.",
        )
    try:
        return run_waiting_time_simulation(
            db=db,
            num_patients=payload.num_patients,
            arrival_rate_per_hour=payload.arrival_rate_per_hour,
            seed=payload.seed,
            use_official_arrival_log=payload.use_official_arrival_log,
            doctors_multiplier=payload.doctors_multiplier,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
