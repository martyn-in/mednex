"""Authentication, role-verified portal login, isolated demo login, and session endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.auth import create_access_token, get_current_user, verify_password
from backend.app.config import settings
from backend.app.database import get_db
from backend.app.demo_seed import ensure_base_records, seed_demo_patients
from backend.app.models import AuditLog, Patient, UserAccount
from backend.app.schemas import DemoLoginRequest, ForgotPasswordRequest, LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

PORTAL_ALLOWED_ROLES = {
    "nurse": {"nurse"},
    "doctor": {"doctor"},
    "staff_admin": {"admin", "reception"},
}


def _to_login_response(user: UserAccount, token: str, org_override: str | None = None) -> LoginResponse:
    return LoginResponse(
        access_token=token,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        staff_id=user.staff_id,
        email=user.email,
        organization=(org_override or "").strip() or user.organization or "MedNex General Hospital",
        assigned_departments=list(user.assigned_departments or []),
        is_demo_account=bool(user.is_demo_account),
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    raw_ident = (payload.identifier or payload.username or "").strip()
    if not raw_ident:
        raise HTTPException(status_code=422, detail="Staff ID, email, or username is required.")

    ident_lower = raw_ident.lower()
    user = (
        db.query(UserAccount)
        .filter(
            (func.lower(UserAccount.username) == ident_lower)
            | (func.lower(UserAccount.staff_id) == ident_lower)
            | (func.lower(UserAccount.email) == ident_lower)
        )
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid staff credentials.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    if payload.portal:
        allowed = PORTAL_ALLOWED_ROLES.get(payload.portal, set())
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Account role '{user.role}' is not permitted in the '{payload.portal}' portal. "
                    "Select your assigned role card."
                ),
            )

    org = (payload.organization or "").strip() or user.organization or "MedNex General Hospital"
    token = create_access_token(
        username=user.username,
        role=user.role,
        full_name=user.full_name,
        staff_id=user.staff_id,
        is_demo_account=bool(user.is_demo_account),
    )
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="user_login",
            entity_type="user_account",
            entity_id=str(user.id),
            after_state={"portal": payload.portal, "organization": org},
            details=f"{user.full_name} signed in as {user.role} ({org}).",
        )
    )
    db.commit()
    return _to_login_response(user, token, org_override=org)


@router.post("/demo-login", response_model=LoginResponse)
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)):
    """Issue a synthetic-data-isolated session for Hackathon judge demonstrations."""
    if not settings.ENABLE_DEMO_LOGIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled in this environment.",
        )

    ensure_base_records(db)
    # Seed isolated synthetic demo patients automatically if none exist yet (e.g. cold serverless DB)
    if db.query(Patient).filter(Patient.is_synthetic == True).count() == 0:
        seed_demo_patients(db)

    demo_username = f"demo.{payload.portal}"
    user = (
        db.query(UserAccount)
        .filter(UserAccount.username == demo_username, UserAccount.is_demo_account == True)
        .first()
    )
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail=f"Demo account '{demo_username}' unavailable.")

    org = (payload.organization or "").strip() or user.organization
    token = create_access_token(
        username=user.username,
        role=user.role,
        full_name=user.full_name,
        staff_id=user.staff_id,
        is_demo_account=True,
    )
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="demo_login",
            entity_type="user_account",
            entity_id=str(user.id),
            after_state={"role": user.role, "is_demo_account": True},
            details=f"Hackathon demo session started for role '{user.role}' (synthetic-data isolated).",
        )
    )
    db.commit()
    return _to_login_response(user, token, org_override=org)


@router.post("/forgot-password")
def request_password_reset(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Log an audited staff password reset request without exposing account existence."""
    ident = payload.identifier.strip()
    org = (payload.organization or "").strip() or "MedNex General Hospital"
    db.add(
        AuditLog(
            actor_username="anonymous_portal",
            actor_role="guest",
            action="password_reset_requested",
            entity_type="user_account",
            entity_id=ident[:64],
            after_state={"organization": org},
            details=f"Password reset requested for identifier '{ident[:64]}' at '{org}'.",
        )
    )
    db.commit()
    return {
        "status": "received",
        "message": (
            "If this Staff ID or email matches an active hospital account, an administrator "
            "can issue a password reset from Administration -> Staff & Roles."
        ),
    }


@router.post("/logout")
def logout_audit(
    user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="user_logout",
            entity_type="user_account",
            entity_id=str(user.id),
            details=f"{user.full_name} signed out.",
        )
    )
    db.commit()
    return {"status": "signed_out"}


@router.get("/me")
def get_me(user: UserAccount = Depends(get_current_user)):
    return {
        "username": user.username,
        "staff_id": user.staff_id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "organization": user.organization,
        "assigned_departments": list(user.assigned_departments or []),
        "is_demo_account": bool(user.is_demo_account),
        "is_active": user.is_active,
    }
