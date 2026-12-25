"""Authentication, gated demo sessions, HttpOnly cookie issuance, and logout revocation endpoints."""

from __future__ import annotations

import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.app.auth import (
    create_access_token,
    decode_access_token,
    extract_raw_token,
    get_current_user,
    hash_password,
    security_scheme,
    token_denylist,
    verify_password,
)
from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import AuditLog, UserAccount
from backend.app.schemas import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="strict",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


@router.post("/clinician-session", response_model=LoginResponse)
def enter_clinician_session(response: Response, db: Session = Depends(get_db)):
    """Demo-only passwordless Clinician entry. Disabled unless MEDNEX_ALLOW_DEMO_SESSIONS=true."""
    if not settings.ALLOW_DEMO_SESSIONS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    if db.query(UserAccount).count() == 0:
        from backend.app.demo_seed import ensure_base_records

        ensure_base_records(db)

    clinician = db.query(UserAccount).filter(UserAccount.username == "nurse").first()
    if not clinician:
        clinician = UserAccount(
            username="nurse",
            full_name="Clinician Triage Station",
            role="nurse",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(clinician)
        db.commit()
        db.refresh(clinician)

    if not clinician.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clinician station is disabled.")

    token = create_access_token(username=clinician.username, role="nurse", full_name=clinician.full_name)
    _set_auth_cookie(response, token)
    return LoginResponse(
        access_token=token,
        username=clinician.username,
        full_name=clinician.full_name,
        role="nurse",
    )


@router.post("/doctor-session", response_model=LoginResponse)
def enter_doctor_session(response: Response, db: Session = Depends(get_db)):
    """Demo-only passwordless Doctor entry. Disabled unless MEDNEX_ALLOW_DEMO_SESSIONS=true."""
    if not settings.ALLOW_DEMO_SESSIONS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    if db.query(UserAccount).count() == 0:
        from backend.app.demo_seed import ensure_base_records

        ensure_base_records(db)

    doctor = db.query(UserAccount).filter(UserAccount.username == "doctor").first()
    if not doctor:
        doctor = UserAccount(
            username="doctor",
            full_name="OPD Doctor Consultation Desk",
            role="doctor",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(doctor)
        db.commit()
        db.refresh(doctor)

    if not doctor.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctor station is disabled.")

    token = create_access_token(username=doctor.username, role="doctor", full_name=doctor.full_name)
    _set_auth_cookie(response, token)
    return LoginResponse(
        access_token=token,
        username=doctor.username,
        full_name=doctor.full_name,
        role="doctor",
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    if db.query(UserAccount).count() == 0:
        from backend.app.demo_seed import ensure_base_records

        ensure_base_records(db)

    username = payload.username.strip()
    user = db.query(UserAccount).filter(UserAccount.username == username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        db.add(
            AuditLog(
                actor_username=username[:48] or "unknown",
                actor_role="anonymous",
                action="user_login_failed",
                entity_type="user_account",
                entity_id=username[:48] or "unknown",
                details="Rejected login attempt due to invalid credentials.",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    token = create_access_token(username=user.username, role=user.role, full_name=user.full_name)
    _set_auth_cookie(response, token)
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="user_login",
            entity_type="user_account",
            entity_id=str(user.id),
            details=f"{user.full_name} signed in as {user.role}.",
        )
    )
    db.commit()
    return LoginResponse(
        access_token=token,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
):
    """Revoke current token JTI server-side and clear the HttpOnly session cookie."""
    raw_token = extract_raw_token(request, credentials)
    if raw_token:
        try:
            payload = decode_access_token(raw_token)
            jti = str(payload.get("jti") or "")
            exp = int(payload.get("exp") or 0)
            if jti:
                token_denylist.revoke(jti, exp)
        except HTTPException:
            pass
    response.delete_cookie(key=settings.AUTH_COOKIE_NAME, path="/")
    return {"status": "signed_out"}


@router.get("/me")
def get_me(user: UserAccount = Depends(get_current_user)):
    return {
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }
