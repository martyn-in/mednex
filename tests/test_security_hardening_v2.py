"""Security hardening verification tests (Phases 1-3)."""

from __future__ import annotations

import base64
import importlib
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

TEST_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "test_mednex_sec_v2.db"
os.environ.setdefault("MEDNEX_DATABASE_URL", f"sqlite:///{TEST_DB_PATH.as_posix()}")
os.environ.setdefault("MEDNEX_ALLOW_DEMO_SESSIONS", "false")
os.environ.setdefault("MEDNEX_NURSE_PASSWORD", "SecTestNurse!26")
os.environ.setdefault("MEDNEX_ADMIN_PASSWORD", "SecTestAdmin!26")


def test_demo_sessions_return_404_when_disabled():
    from backend.app.config import settings
    from backend.app.main import app

    prev = settings.ALLOW_DEMO_SESSIONS
    settings.ALLOW_DEMO_SESSIONS = False
    try:
        with TestClient(app) as client:
            assert client.post("/api/auth/clinician-session").status_code == 404
            assert client.post("/api/auth/doctor-session").status_code == 404
    finally:
        settings.ALLOW_DEMO_SESSIONS = prev


def test_missing_secret_key_fails_fast_in_production(monkeypatch):
    import backend.app.config as config_mod

    monkeypatch.setenv("MEDNEX_ENV", "production")
    monkeypatch.setenv("MEDNEX_SECRET_KEY", "")
    with pytest.raises(RuntimeError, match="MEDNEX_SECRET_KEY"):
        importlib.reload(config_mod)

    monkeypatch.setenv("MEDNEX_ENV", "development")
    importlib.reload(config_mod)


def test_token_typ_and_revocation_denylist():
    from fastapi import HTTPException
    from backend.app.auth import create_access_token, decode_access_token, token_denylist

    tok = create_access_token("nurse", "nurse", "Clinician")
    payload = decode_access_token(tok)
    assert payload["typ"] == "access"
    assert payload["jti"]

    token_denylist.revoke(payload["jti"], payload["exp"])
    with pytest.raises(HTTPException) as exc:
        decode_access_token(tok)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid or expired authentication token."


def test_non_admin_blocked_from_reset_and_evaluation_import():
    from backend.app.main import app

    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": "nurse", "password": os.environ["MEDNEX_NURSE_PASSWORD"]},
        )
        assert login.status_code == 200
        nurse_hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.post("/api/demo/reset", headers=nurse_hdr).status_code == 403
        assert (
            client.post("/api/evaluation/import", json={"triage_accuracy": 0.9}, headers=nurse_hdr).status_code
            == 403
        )
        assert client.post("/api/simulation", json={"num_patients": 300}, headers=nurse_hdr).status_code == 403


def test_simulation_requires_auth():
    from backend.app.main import app

    with TestClient(app) as client:
        assert client.post("/api/simulation", json={"num_patients": 50}).status_code == 401


def test_crypto_utils_roundtrip(monkeypatch):
    from backend.app import config, crypto_utils

    key_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(config.settings, "DATA_KEY", key_b64)
    ct = crypto_utils.encrypt_pii("Sensitive Patient Name")
    assert ct is not None and ct.startswith("enc:v1:")
    assert "Sensitive" not in ct
    assert crypto_utils.decrypt_pii(ct) == "Sensitive Patient Name"


def test_oversized_vision_upload_aborts_413(monkeypatch):
    from backend.app.main import app
    from backend.app.routers import vision as vision_router

    monkeypatch.setattr(vision_router.settings, "GROQ_API_KEY", "dummy-key")
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": "nurse", "password": os.environ["MEDNEX_NURSE_PASSWORD"]},
        )
        hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
        oversized = b"\xff\xd8\xff" + (b"\x00" * (vision_router.MAX_IMAGE_BYTES + 128))
        resp = client.post(
            "/api/vision/assess",
            headers=hdr,
            data={"consent_confirmed": "true"},
            files=[("images", ("big.jpg", oversized, "image/jpeg"))],
        )
        assert resp.status_code == 413
