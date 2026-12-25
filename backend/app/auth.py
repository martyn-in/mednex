"""Authentication, scrypt password hashing, HMAC-signed bearer/cookie tokens, revocation, and RBAC."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import secrets
import threading
import uuid
from typing import Callable, Iterable, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import UserAccount


security_scheme = HTTPBearer(auto_error=False)


class TokenDenylist:
    """Thread-safe in-memory JTI revocation denylist with an interface ready for Redis."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._revoked: dict[str, int] = {}  # jti -> exp timestamp

    def _prune_locked(self, now_ts: int) -> None:
        expired = [jti for jti, exp in self._revoked.items() if exp <= now_ts]
        for jti in expired:
            self._revoked.pop(jti, None)

    def revoke(self, jti: str, exp: int) -> None:
        if not jti:
            return
        now_ts = int(datetime.now(timezone.utc).timestamp())
        with self._lock:
            self._prune_locked(now_ts)
            self._revoked[jti] = exp

    def is_revoked(self, jti: str) -> bool:
        if not jti:
            return False
        now_ts = int(datetime.now(timezone.utc).timestamp())
        with self._lock:
            self._prune_locked(now_ts)
            return jti in self._revoked


token_denylist = TokenDenylist()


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


def create_access_token(username: str, role: str, full_name: str, ttl_minutes: Optional[int] = None) -> str:
    """Create a signed HMAC-SHA256 stateless token with jti, iat, typ, and explicit expiration."""
    now_ts = int(datetime.now(timezone.utc).timestamp())
    minutes = ttl_minutes if ttl_minutes is not None else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    exp = now_ts + int(minutes) * 60
    payload = {
        "sub": username,
        "role": role,
        "name": full_name,
        "typ": "access",
        "jti": uuid.uuid4().hex,
        "iat": now_ts,
        "exp": exp,
    }
    payload_bytes = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    sig_bytes = base64.urlsafe_b64encode(sig)
    return f"{payload_bytes.decode()}.{sig_bytes.decode()}"


def decode_access_token(token: str) -> dict:
    """Verify signature, strict token type, revocation status, and expiry."""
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
        if payload.get("typ") != "access":
            raise ValueError("Invalid token type")
        exp = int(payload.get("exp", 0))
        if exp < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")
        jti = str(payload.get("jti") or "")
        if jti and token_denylist.is_revoked(jti):
            raise ValueError("Token revoked")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


def extract_raw_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials],
) -> Optional[str]:
    """Read token from Authorization Bearer header first, then HttpOnly session cookie."""
    if credentials and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    return None


def _resolve_user(payload: dict, db: Session) -> UserAccount:
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired authentication token.")
    user = db.query(UserAccount).filter(UserAccount.username == username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing.")
    return user


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> UserAccount:
    """Require valid signed token (Bearer header or HttpOnly cookie) and active UserAccount."""
    raw_token = extract_raw_token(request, credentials)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in via /api/auth/login.",
        )
    payload = decode_access_token(raw_token)
    return _resolve_user(payload, db)


def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> Optional[UserAccount]:
    """Return authenticated user if token supplied; raise 401 only if invalid token is supplied."""
    raw_token = extract_raw_token(request, credentials)
    if not raw_token:
        return None
    payload = decode_access_token(raw_token)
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
