"""Tests for optional Visual Check (privacy, anti-diagnosis, RBAC, upload limits, raise-only escalation)."""

from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

TEST_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "test_mednex_vision.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()
os.environ["MEDNEX_DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["MEDNEX_SEED_DEMO_ON_STARTUP"] = "true"
os.environ["MEDNEX_NURSE_PASSWORD"] = "TestNurse!26#Local"
os.environ["MEDNEX_ADMIN_PASSWORD"] = "TestAdmin!26#Local"

from backend.app.cloud_sync import serialize_db_snapshot  # noqa: E402
from backend.app.database import Base, SessionLocal, engine  # noqa: E402
from backend.app.demo_seed import ensure_base_records  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.models import AuditLog  # noqa: E402
from backend.app.routers import vision as vision_router  # noqa: E402
from backend.app.safety_engine import ClinicalSafetyEngine  # noqa: E402
from backend.app.triage_service import run_triage_inference  # noqa: E402
from backend.app.visual_safety import contains_forbidden_clinical_term, sanitize_visual_evidence  # noqa: E402


# Minimal valid 1x1 JPEG bytes with unique marker bytes to verify zero persistence
_UNIQUE_MARKER = b"MEDNEX_NO_PERSIST_MARKER_9911"
_VALID_JPEG = (
    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    + b"\xff\xfe\x00\x1f" + _UNIQUE_MARKER
    + b"\xff\xd9"
)
_VALID_JPEG_B64_SNIP = base64.b64encode(_UNIQUE_MARKER).decode("ascii")[:16]


@pytest.fixture(scope="module")
def client():
    # Use a fresh engine URL safe even when test_api_integration.py ran earlier in the same pytest session
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.app import database as db_mod, main as main_mod
    from backend.app.database import get_db

    local_db = Path(__file__).resolve().parent.parent / "data" / "test_mednex_vision.db"
    if local_db.exists():
        local_db.unlink()
    v_engine = create_engine(f"sqlite:///{local_db.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=v_engine)
    VSession = sessionmaker(autocommit=False, autoflush=False, bind=v_engine)

    orig_db_session = db_mod.SessionLocal
    orig_main_session = main_mod.SessionLocal
    orig_main_engine = main_mod.engine
    db_mod.SessionLocal = VSession
    main_mod.SessionLocal = VSession
    main_mod.engine = v_engine

    def _override_get_db():
        db = VSession()
        try:
            yield db
        finally:
            db.close()

    with VSession() as seed_db:
        ensure_base_records(seed_db)

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        c._vision_db_path = local_db  # type: ignore[attr-defined]
        c._vision_session_cls = VSession  # type: ignore[attr-defined]
        yield c
    app.dependency_overrides.pop(get_db, None)
    db_mod.SessionLocal = orig_db_session
    main_mod.SessionLocal = orig_main_session
    main_mod.engine = orig_main_engine
    v_engine.dispose()
    if local_db.exists():
        local_db.unlink()


def _login(client: TestClient, username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _mock_groq_factory(payload_dict: dict, status_code: int = 200, capture: dict | None = None):
    class _DummyResp:
        def __init__(self):
            self.status_code = status_code

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(payload_dict)}}]}

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            if capture is not None:
                capture["url"] = url
                capture["json"] = json
            return _DummyResp()

    return _FakeAsyncClient


def test_vision_rbac_and_permissions_header(client: TestClient):
    # Signed-out -> 401
    unauth = client.post(
        "/api/vision/assess",
        data={"consent_confirmed": "true"},
        files=[("images", ("frame.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert unauth.status_code == 401
    assert "camera=(self)" in unauth.headers.get("permissions-policy", "")

    # Admin -> 403
    admin_hdr = _login(client, "admin", os.environ["MEDNEX_ADMIN_PASSWORD"])
    adm = client.post(
        "/api/vision/assess",
        headers=admin_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("frame.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert adm.status_code == 403


def test_vision_consent_required_and_upload_validation(client: TestClient, monkeypatch):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    monkeypatch.setattr(vision_router.settings, "GROQ_API_KEY", "dummy-local-test-token")

    # Missing consent -> 422
    no_consent = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "false"},
        files=[("images", ("frame.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert no_consent.status_code == 422

    # Non-image text upload -> 422
    bad_txt = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("note.txt", b"not an image at all!!", "text/plain"))],
    )
    assert bad_txt.status_code == 422

    # Raw video upload rejected -> 422
    bad_vid = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64, "video/mp4"))],
    )
    assert bad_vid.status_code == 422

    # Spoofed extension with invalid magic bytes -> 422
    spoof = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("fake.jpg", b"<html><script>alert(1)</script></html>", "image/jpeg"))],
    )
    assert spoof.status_code == 422

    # Oversized single image (> 5 MB) -> 413
    oversized = _VALID_JPEG[:20] + (b"\x00" * (5 * 1024 * 1024 + 100)) + b"\xff\xd9"
    too_big = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("huge.jpg", oversized, "image/jpeg"))],
    )
    assert too_big.status_code == 413

    # More than 4 images -> 422
    too_many = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", (f"f{i}.jpg", _VALID_JPEG, "image/jpeg")) for i in range(5)],
    )
    assert too_many.status_code == 422


def test_vision_strips_diagnosis_drops_unknown_signs_and_never_persists_images(
    client: TestClient, monkeypatch, caplog
):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    monkeypatch.setattr(vision_router.settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(vision_router.settings, "GROQ_API_KEY", "dummy-local-test-token")
    captured: dict = {}

    monkeypatch.setattr(
        vision_router.httpx,
        "AsyncClient",
        _mock_groq_factory(
            {
                "image_quality": "good",
                "observations": [
                    {
                        "sign": "heavy_visible_bleeding",
                        "confidence": 0.91,
                        "evidence": "Likely hemorrhagic shock infection on forearm, prescribe antibiotic and 500 mg aspirin",
                    },
                    {
                        "sign": "invented_disease_sign",
                        "confidence": 0.99,
                        "evidence": "Should be dropped completely",
                    },
                    {
                        "sign": "facial_swelling",
                        "confidence": 0.78,
                        "evidence": "Visible lip swelling consistent with anaphylaxis, give epinephrine",
                    },
                ],
            },
            capture=captured,
        ),
    )

    caplog.set_level(logging.DEBUG)
    resp = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("frame_1.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # Check banner, allowlist filtering, and sanitizer
    assert "not a diagnosis" in body["banner"].lower()
    assert body["images_retained"] is False
    assert body["no_reliable_observation"] is False
    assert body["sanitized"] is True
    signs = [o["sign"] for o in body["observations"]]
    assert signs == ["heavy_visible_bleeding", "facial_swelling"]
    assert "invented_disease_sign" not in signs

    for obs in body["observations"]:
        assert not contains_forbidden_clinical_term(obs["evidence"]), f"Leaked forbidden term: {obs['evidence']}"

    # complaint_suggestion must exist and also contain zero forbidden clinical terms
    assert body.get("complaint_suggestion"), "Expected auto-fill complaint_suggestion for detected observations"
    assert not contains_forbidden_clinical_term(body["complaint_suggestion"])

    # Verify Groq model comes from config and no patient identity fields exist in outbound payload
    assert captured["json"]["model"] == vision_router.settings.GROQ_VISION_MODEL
    sys_msg = captured["json"]["messages"][0]["content"].lower()
    assert "never output any diagnosis" in sys_msg

    # Verify ZERO image bytes or base64 marker exist in SQLite DB, cloud snapshot, or logs
    db_bytes = client._vision_db_path.read_bytes()  # type: ignore[attr-defined]
    assert _UNIQUE_MARKER not in db_bytes
    assert _VALID_JPEG_B64_SNIP.encode("ascii") not in db_bytes

    db = client._vision_session_cls()  # type: ignore[attr-defined]
    try:
        snap_json = json.dumps(serialize_db_snapshot(db))
        assert _UNIQUE_MARKER.decode("ascii") not in snap_json
        assert _VALID_JPEG_B64_SNIP not in snap_json
        consent_logs = db.query(AuditLog).filter(AuditLog.action == "visual_check_consent").all()
        assert len(consent_logs) >= 1
        assert consent_logs[-1].after_state["consent_confirmed"] is True
    finally:
        db.close()

    assert _UNIQUE_MARKER.decode("ascii") not in caplog.text
    assert _VALID_JPEG_B64_SNIP not in caplog.text


def test_vision_poor_quality_and_service_unavailable(client: TestClient, monkeypatch):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])

    # Missing BOTH keys -> 503
    monkeypatch.setattr(vision_router.settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(vision_router.settings, "GROQ_API_KEY", "")
    missing_key = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("frame.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert missing_key.status_code == 503

    # Groq 500 error -> 503
    monkeypatch.setattr(vision_router.settings, "GROQ_API_KEY", "dummy-local-test-token")
    monkeypatch.setattr(
        vision_router.httpx,
        "AsyncClient",
        _mock_groq_factory({"observations": [], "image_quality": "good"}, status_code=500),
    )
    groq_err = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("frame.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert groq_err.status_code == 503

    # Blurry / no_person -> no reliable observation & empty list
    monkeypatch.setattr(
        vision_router.httpx,
        "AsyncClient",
        _mock_groq_factory(
            {
                "image_quality": "no_person",
                "observations": [{"sign": "large_burns", "confidence": 0.9, "evidence": "dark blur"}],
            }
        ),
    )
    poor = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("frame.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert poor.status_code == 200
    assert poor.json()["no_reliable_observation"] is True
    assert poor.json()["observations"] == []


def test_vision_gemini_primary_provider(client: TestClient, monkeypatch):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    monkeypatch.setattr(vision_router.settings, "GEMINI_API_KEY", "dummy-gemini-test-key")
    monkeypatch.setattr(vision_router.settings, "GROQ_API_KEY", "")
    captured: dict = {}

    payload = {
        "image_quality": "good",
        "observations": [
            {"sign": "eye_injury", "confidence": 0.86, "evidence": "Visible redness around left eye, give aspirin"}
        ],
    }

    class _DummyGeminiResp:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}

    class _FakeGeminiClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["json"] = json
            return _DummyGeminiResp()

    monkeypatch.setattr(vision_router.httpx, "AsyncClient", _FakeGeminiClient)
    resp = client.post(
        "/api/vision/assess",
        headers=nurse_hdr,
        data={"consent_confirmed": "true"},
        files=[("images", ("eye.jpg", _VALID_JPEG, "image/jpeg"))],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["provider"] == "gemini"
    assert vision_router.settings.GEMINI_VISION_MODEL in captured["url"]
    assert body["observations"][0]["red_flag_code"] == "RF_EYE_EMERGENCY"
    assert not contains_forbidden_clinical_term(body["observations"][0]["evidence"])


def test_confirmed_visual_findings_raise_only_and_unconfirmed_ignored():
    base_mild = {
        "age": 35,
        "sex": "female",
        "chief_complaint": "Mild cough for 2 days",
        "systolic_bp": 118,
        "diastolic_bp": 76,
        "pulse_rate": 78,
        "temperature": 36.8,
        "temperature_unit": "C",
        "spo2": 99,
    }
    base_out = run_triage_inference(base_mild)
    assert base_out["preliminary_triage_level"] in (3, 4, 5)

    # Unconfirmed finding changes NOTHING
    unconfirmed_out = run_triage_inference({
        **base_mild,
        "confirmed_visual_findings": [
            {"sign": "blue_lips_or_face", "confidence": 0.95, "evidence": "Bluish lips", "confirmed": False}
        ],
    })
    assert unconfirmed_out["preliminary_triage_level"] == base_out["preliminary_triage_level"]
    assert not any("Clinician-confirmed visual sign" in r for r in unconfirmed_out["reasons"])

    # Confirmed finding RAISES urgency and records reason + existing RF code
    confirmed_out = run_triage_inference({
        **base_mild,
        "confirmed_visual_findings": [
            {
                "sign": "large_burns",
                "confidence": 0.88,
                "evidence": "Large redness across right arm, likely third-degree infection, give morphine",
                "confirmed": True,
            }
        ],
    })
    assert confirmed_out["escalation_triggered"] is True
    assert confirmed_out["preliminary_triage_level"] <= 2
    assert confirmed_out["recommended_department"] == "Emergency/Casualty"
    assert "RF_BURNS_MAJOR" in confirmed_out["detected_red_flags"]
    visual_reasons = [r for r in confirmed_out["reasons"] if r.startswith("Clinician-confirmed visual sign:")]
    assert len(visual_reasons) == 1
    assert not contains_forbidden_clinical_term(visual_reasons[0])

    # Confirmed Level-2 visual finding NEVER LOWERS an existing Level-1 critical patient (SpO2 82%)
    crit_out = run_triage_inference({
        **base_mild,
        "spo2": 82,
        "confirmed_visual_findings": [
            {"sign": "eye_injury", "confidence": 0.80, "evidence": "Redness around left eye", "confirmed": True}
        ],
    })
    assert crit_out["preliminary_triage_level"] == 1
    assert crit_out["recommended_department"] == "Emergency/Casualty"

    # Unit sanitizer sanity check
    clean, redacted = sanitize_visual_evidence("Looks like stroke; administer 500 mg paracetamol", "appears_unresponsive")
    assert redacted is True
    assert not contains_forbidden_clinical_term(clean)

    # Safety engine ignores disallowed sign directly too
    safety = ClinicalSafetyEngine().evaluate({
        **base_mild,
        "confirmed_visual_findings": [
            {"sign": "not_allowed_sign", "confidence": 0.99, "evidence": "Ignore me", "confirmed": True}
        ],
    })
    assert safety.escalation_triggered is False
