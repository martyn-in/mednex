"""Authentication and user session endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.auth import create_access_token, get_current_user, verify_password
from backend.app.database import get_db
from backend.app.models import AuditLog, UserAccount
from backend.app.schemas import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    if db.query(UserAccount).count() == 0:
        from backend.app.demo_seed import ensure_base_records

        ensure_base_records(db)
    user = db.query(UserAccount).filter(UserAccount.username == payload.username.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    token = create_access_token(username=user.username, role=user.role, full_name=user.full_name)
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


@router.get("/me")
def get_me(user: UserAccount = Depends(get_current_user)):
    return {
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }
