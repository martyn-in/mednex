"""Authentication, scrypt password hashing, HMAC-signed bearer tokens, and RBAC dependencies."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from typing import Callable, Iterable, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import UserAccount


security_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password with a per-user random salt using hashlib.scrypt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(derived).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored scrypt hash in constant time."""
    try:
        alg, salt_b64, hash_b64 = stored_hash.split("$", 2)
        if alg != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def create_access_token(
    username: str,
    role: str,
    full_name: str,
    staff_id: Optional[str] = None,
    is_demo_account: bool = False,
) -> str:
    """Create a signed HMAC-SHA256 stateless token with explicit expiration."""
    exp = int((datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp())
    payload = {
        "sub": username,
        "role": role,
        "name": full_name,
        "staff_id": staff_id,
        "demo": bool(is_demo_account),
        "exp": exp,
    }
    payload_bytes = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    sig_bytes = base64.urlsafe_b64encode(sig)
    return f"{payload_bytes.decode()}.{sig_bytes.decode()}"


def decode_access_token(token: str) -> dict:
    """Verify signature and expiry of bearer token."""
    try:
        payload_part, sig_part = token.split(".", 1)
        expected_sig = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            payload_part.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        provided_sig = base64.urlsafe_b64decode(sig_part.encode("utf-8"))
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Invalid token signature")
        payload = json.loads(base64.urlsafe_b64decode(payload_part.encode("utf-8")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> UserAccount:
    """Require valid signed token and active UserAccount."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in via /api/auth/login.",
        )
    payload = decode_access_token(credentials.credentials)
    user = db.query(UserAccount).filter(UserAccount.username == payload.get("sub")).first()
    if not user and db.query(UserAccount).count() == 0:
        from backend.app.demo_seed import ensure_base_records

        ensure_base_records(db)
        user = db.query(UserAccount).filter(UserAccount.username == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing.")
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> Optional[UserAccount]:
    """Return authenticated user if token supplied; raise 401 only if malformed token is supplied."""
    if credentials is None or not credentials.credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    user = db.query(UserAccount).filter(UserAccount.username == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing.")
    return user


def require_roles(allowed_roles: Iterable[str]) -> Callable:
    """RBAC dependency factory enforcing allowed roles."""
    allowed = set(allowed_roles)

    def _checker(user: UserAccount = Depends(get_current_user)) -> UserAccount:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not authorized for this action. Required: {sorted(allowed)}",
            )
        return user

    return _checker


def is_doctor_authorized_for_department(user: Optional[UserAccount], department: Optional[str]) -> bool:
    """Verify doctor's assigned departments cover the patient's department; non-doctors are not department-scoped."""
    if user is None or user.role != "doctor":
        return True
    assigned = [str(d).strip() for d in (user.assigned_departments or []) if str(d).strip()]
    if not department:
        return False
    return department.strip() in assigned


def assert_patient_scope_authorized(user: UserAccount, patient_is_synthetic: bool, department: Optional[str]) -> None:
    """Enforce strict demo-data isolation and doctor department scoping."""
    if user.is_demo_account and not patient_is_synthetic:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo accounts are strictly isolated to synthetic patient records.",
        )
    if user.role == "doctor" and not is_doctor_authorized_for_department(user, department):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access restricted: department '{department or 'Unassigned'}' is outside your assigned departments ({', '.join(user.assigned_departments or []) or 'None'}).",
        )
