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


def create_access_token(username: str, role: str, full_name: str) -> str:
    """Create a signed HMAC-SHA256 stateless token with issued-at, type, and explicit expiration."""
    now_ts = int(datetime.now(timezone.utc).timestamp())
    exp = now_ts + settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    payload = {"sub": username, "role": role, "name": full_name, "typ": "access", "iat": now_ts, "exp": exp}
    payload_bytes = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    sig_bytes = base64.urlsafe_b64encode(sig)
    return f"{payload_bytes.decode()}.{sig_bytes.decode()}"


def decode_access_token(token: str) -> dict:
    """Verify signature, token type, and expiry of bearer token."""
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
        if payload.get("typ") not in (None, "access"):
            raise ValueError("Invalid token type")
        if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def _resolve_user(payload: dict, db: Session) -> UserAccount:
    username = payload.get("sub")
    role = payload.get("role")
    user = db.query(UserAccount).filter(UserAccount.username == username).first()
    if not user and username in ("doctor", "nurse") and role == username:
        # Recover station accounts seamlessly on ephemeral serverless instances after valid HMAC-signed JWT check
        full_name = (
            "OPD Doctor Consultation Desk"
            if username == "doctor"
            else "Clinician Triage Station"
        )
        user = UserAccount(
            username=username,
            full_name=str(payload.get("name") or full_name),
            role=role,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing.")
    return user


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
    return _resolve_user(payload, db)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> Optional[UserAccount]:
    """Return authenticated user if token supplied; raise 401 only if malformed token is supplied."""
    if credentials is None or not credentials.credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    return _resolve_user(payload, db)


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
