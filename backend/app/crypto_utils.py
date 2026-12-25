"""AES-256-GCM field-level encryption helpers for sensitive patient PII columns.

Non-PII triage metadata (priority level, department, arrival time, status) remains
plaintext and queryable while PII fields (name, phone, ID, free-text complaint) can be
encrypted at rest using a base64-encoded 32-byte key from `MEDNEX_DATA_KEY`.
"""

from __future__ import annotations

import base64
import os
from typing import Optional

from backend.app.config import settings

ENC_PREFIX = "enc:v1:"
_NONCE_LEN = 12  # 96-bit standard GCM nonce


def _load_key() -> bytes:
    raw = settings.DATA_KEY
    if not raw:
        raise RuntimeError(
            "MEDNEX_DATA_KEY is not configured. Generate one with `openssl rand -base64 32`."
        )
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise RuntimeError("MEDNEX_DATA_KEY must be valid base64.") from exc
    if len(key) != 32:
        raise RuntimeError("MEDNEX_DATA_KEY must decode to exactly 32 bytes (256 bits) for AES-256-GCM.")
    return key


def is_encryption_enabled() -> bool:
    return bool(settings.DATA_KEY)


def encrypt_pii(plaintext: Optional[str], *, aad: Optional[bytes] = None) -> Optional[str]:
    """Encrypt a plaintext string using AES-256-GCM. Returns prefixed ciphertext."""
    if plaintext is None:
        return None
    if plaintext.startswith(ENC_PREFIX):
        return plaintext
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = _load_key()
    nonce = os.urandom(_NONCE_LEN)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad)
    blob = base64.urlsafe_b64encode(nonce + ct).decode("ascii")
    return f"{ENC_PREFIX}{blob}"


def decrypt_pii(value: Optional[str], *, aad: Optional[bytes] = None) -> Optional[str]:
    """Decrypt an AES-256-GCM prefixed ciphertext string. Passes through unencrypted values."""
    if value is None or not value.startswith(ENC_PREFIX):
        return value
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = _load_key()
    raw = base64.urlsafe_b64decode(value[len(ENC_PREFIX):].encode("ascii"))
    if len(raw) <= _NONCE_LEN:
        raise ValueError("Corrupt encrypted PII payload.")
    nonce, ct = raw[:_NONCE_LEN], raw[_NONCE_LEN:]
    pt = AESGCM(key).decrypt(nonce, ct, aad)
    return pt.decode("utf-8")
