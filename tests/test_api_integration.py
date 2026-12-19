"""End-to-end FastAPI API integration, RBAC security, queue ordering, evaluation & simulation tests."""

from __future__ import annotations

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Point tests at an isolated temporary SQLite database before importing backend app
TEST_DB_PATH = Path("/Users/apple/Desktop/mlrit/mednex/data/test_mednex.db")
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()
os.environ["MEDNEX_DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["MEDNEX_SEED_DEMO_ON_STARTUP"] = "true"
os.environ["MEDNEX_NURSE_PASSWORD"] = "TestNurse!26#Local"
os.environ["MEDNEX_DOCTOR_PASSWORD"] = "TestDoctor!26#Local"
os.environ["MEDNEX_ADMIN_PASSWORD"] = "TestAdmin!26#Local"

from backend.app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def _login(client: TestClient, username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_not_evaluated_initial_state(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "healthy"
    assert h.json()["ml_models_loaded"] is True

    ev = client.get("/api/evaluation")
    assert ev.status_code == 200
    assert ev.json()["evaluation_status"] == "not_evaluated"


def test_rbac_enforcement(client: TestClient):
    # Unauthenticated mutation must return 401
    r = client.post("/api/patients", json={"display_name": "Anon", "chief_complaint": "fever"})
    assert r.status_code == 401

    # Unauthenticated clinical PII and audit endpoints must reject access (401)
    assert client.get("/api/patients").status_code == 401
    assert client.get("/api/patients/1").status_code == 401
    assert client.get("/api/audit-logs").status_code == 401
    assert client.get("/api/export/patients").status_code == 401
    assert client.post("/api/voice/transcribe").status_code == 401

    # Unauthenticated queue query redacts patient IDs, names, and clinical complaints (F-04)
    anon_q = client.get("/api/queue").json()["items"]
    if anon_q:
        assert anon_q[0]["patient_code"] == "PROTECTED"
        assert anon_q[0]["patient_id"] is None
        assert anon_q[0]["assessment_id"] is None
        assert "Sign in required" in anon_q[0]["chief_complaint"]

    # Passwordless Clinician click-entry opens role='nurse' workspace and rejects admin-only endpoints
    clin = client.post("/api/auth/clinician-session")
    assert clin.status_code == 200
    assert clin.json()["role"] == "nurse"
    clin_hdr = {"Authorization": f"Bearer {clin.json()['access_token']}"}
    assert client.get("/api/export/patients", headers=clin_hdr).status_code == 403

    # Legacy doctor login is permanently disabled
    doc_attempt = client.post("/api/auth/login", json={"username": "doctor", "password": "MedNex@2"})
    assert doc_attempt.status_code == 401

    # Nurse can register patient, but cannot modify department configuration or export PHI (403)
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    r_dept = client.patch("/api/departments/1", json={"active_doctors": 5}, headers=nurse_hdr)
    assert r_dept.status_code == 403
    assert client.get("/api/export/patients", headers=nurse_hdr).status_code == 403


def test_patient_registration_triage_review_and_queue_ordering(client: TestClient):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])

    # Register two routine patients; confirm both at P4 and verify arrival order preserved
    p1 = client.post(
        "/api/patients",
        json={
            "display_name": "First Arrival Synthetic",
            "age": 35,
            "sex": "male",
            "chief_complaint": "Mild viral fever for 2 days",
            "systolic_bp": 120,
            "diastolic_bp": 78,
            "pulse_rate": 80,
            "temperature": 37.4,
            "temperature_unit": "C",
            "spo2": 98,
        },
        headers=nurse_hdr,
    )
    assert p1.status_code == 201
    a1_id = p1.json()["assessment"]["id"]
    tok1 = p1.json()["queue_entry"]["token_number"]

    p2 = client.post(
        "/api/patients",
        json={
            "display_name": "Second Arrival Synthetic",
            "age": 36,
            "sex": "female",
            "chief_complaint": "Mild sore throat for 3 days",
            "systolic_bp": 118,
            "diastolic_bp": 76,
            "pulse_rate": 78,
            "temperature": 37.1,
            "temperature_unit": "C",
            "spo2": 99,
        },
        headers=nurse_hdr,
    )
    assert p2.status_code == 201
    a2_id = p2.json()["assessment"]["id"]
    tok2 = p2.json()["queue_entry"]["token_number"]

    # Confirm both with equal priority P4 (using each patient's recommended department)
    p1_dept = p1.json()["queue_entry"]["recommended_department"]
    p2_dept = p2.json()["queue_entry"]["recommended_department"]
    r1 = client.post(
        f"/api/triage/{a1_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": p1_dept},
        headers=nurse_hdr,
    )
    assert r1.status_code == 200

    r2 = client.post(
        f"/api/triage/{a2_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": p2_dept},
        headers=nurse_hdr,
    )
    assert r2.status_code == 200

    # Verify tok1 appears before tok2 in waiting queue
    q = client.get("/api/queue?status=waiting").json()["items"]
    tokens = [item["token_number"] for item in q]
    assert tokens.index(tok1) < tokens.index(tok2)

    # Register a P1 emergency patient with severe temperature stress (40.3 °C) & hypoxia (SpO2 83%)
    crit = client.post(
        "/api/patients",
        json={
            "display_name": "Critical Temp Stress Patient",
            "age": 48,
            "sex": "male",
            "chief_complaint": "Very high fever, confusion and trouble breathing",
            "systolic_bp": 94,
            "diastolic_bp": 60,
            "pulse_rate": 135,
            "temperature": 40.3,
            "temperature_unit": "C",
            "spo2": 83,
        },
        headers=nurse_hdr,
    )
    assert crit.status_code == 201
    crit_a_id = crit.json()["assessment"]["id"]
    crit_tok = crit.json()["queue_entry"]["token_number"]
    crit_pid = crit.json()["patient"]["id"]

    # Confirm crit patient as P1 waiting
    rcrit = client.post(
        f"/api/triage/{crit_a_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 1, "confirmed_department": "Emergency/Casualty"},
        headers=nurse_hdr,
    )
    assert rcrit.status_code == 200

    # Register a routine unconfirmed P4/P5 patient (awaiting_review) AFTER crit
    mild_pending = client.post(
        "/api/patients",
        json={
            "display_name": "Routine Pending Review",
            "age": 26,
            "sex": "female",
            "chief_complaint": "Mild cold since 1 day",
            "systolic_bp": 118,
            "diastolic_bp": 76,
            "pulse_rate": 74,
            "temperature": 36.8,
            "temperature_unit": "C",
            "spo2": 99,
        },
        headers=nurse_hdr,
    )
    assert mild_pending.status_code == 201
    mild_tok = mild_pending.json()["queue_entry"]["token_number"]

    # Requirement 3: Confirmed P1 patient must appear BEFORE unconfirmed P4 awaiting_review patient
    full_q = client.get("/api/queue", headers=nurse_hdr).json()["items"]
    full_tokens = [it["token_number"] for it in full_q]
    assert full_tokens.index(crit_tok) < full_tokens.index(mild_tok)
    assert full_tokens.index(crit_tok) < full_tokens.index(tok1)

    dash = client.get("/api/dashboard", headers=nurse_hdr).json()
    preview_tokens = [it["token_number"] for it in dash["live_queue_preview"]]
    assert crit_tok in preview_tokens
    if mild_tok in preview_tokens:
        assert preview_tokens.index(crit_tok) < preview_tokens.index(mild_tok)

    # Requirement 4: Temperature stress and hypoxia condition badges visible on authenticated views, redacted on public view
    crit_row = next(it for it in full_q if it["token_number"] == crit_tok)
    badge_labels = " | ".join(b["label"] for b in crit_row.get("condition_badges", []))
    assert "Temp / Heat Stress" in badge_labels or "Temp" in badge_labels
    assert "Hypoxia" in badge_labels
    assert crit_row["vitals_summary"]["temp_display"] == "40.3°C"

    anon_q_row = next(it for it in client.get("/api/queue").json()["items"] if it["token_number"] == crit_tok)
    assert anon_q_row["condition_badges"] == []
    assert anon_q_row["vitals_summary"] is None

    # Requirement 1: Changing department on an already-queued patient MUST require explanation even with action='confirmed'
    new_dept = "ENT" if p1_dept != "ENT" else "Orthopaedics"
    no_reason = client.post(
        f"/api/triage/{a1_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": new_dept},
        headers=nurse_hdr,
    )
    assert no_reason.status_code == 422

    with_reason = client.post(
        f"/api/triage/{a1_id}/review",
        json={
            "action": "confirmed",
            "confirmed_triage_level": 4,
            "confirmed_department": new_dept,
            "override_reason": "Prominent specialty complaint on nursing re-check",
        },
        headers=nurse_hdr,
    )
    assert with_reason.status_code == 200
    assert with_reason.json()["queue_entry"]["confirmed_department"] == new_dept

    # Patient list should also surface P1 before mild patient
    plist = client.get("/api/patients", headers=nurse_hdr).json()["items"]
    pid_order = [it["id"] for it in plist]
    assert crit_pid in pid_order
    assert pid_order.index(crit_pid) < pid_order.index(mild_pending.json()["patient"]["id"])


def test_simulation_and_official_evaluation_import(client: TestClient):
    sim = client.post(
        "/api/simulation",
        json={"num_patients": 80, "arrival_rate_per_hour": 30, "use_official_arrival_log": True, "doctors_multiplier": 1.0, "seed": 42},
    )
    assert sim.status_code == 200
    sim_body = sim.json()
    assert sim_body["is_simulation"] is True
    assert sim_body["mednex_priority"]["emergency_avg_wait_min"] <= sim_body["fcfs"]["emergency_avg_wait_min"]

    admin_hdr = _login(client, "admin", os.environ["MEDNEX_ADMIN_PASSWORD"])
    imp = client.post(
        "/api/evaluation/import",
        json={
            "model_version": "official-test-v1",
            "triage_accuracy": 0.912,
            "emergency_recall": 0.968,
            "emergency_false_negatives": 9,
            "department_accuracy": 0.945,
            "weighted_undertriage_error": 0.28,
            "abstention_rate": 0.04,
            "confusion_matrix": [[48, 2, 0, 0, 0], [1, 89, 5, 0, 0], [0, 4, 150, 12, 2], [0, 0, 10, 155, 8], [0, 0, 1, 8, 105]],
        },
        headers=admin_hdr,
    )
    assert imp.status_code == 200
    ev_after = client.get("/api/evaluation").json()
    assert ev_after["official_evaluation_status"] == "evaluated"
    assert ev_after["official_evaluation"]["metrics"]["emergency_recall"] == 0.968

    # Clean back to Not evaluated
    clr = client.delete("/api/evaluation", headers=admin_hdr)
    assert clr.status_code == 200
    assert client.get("/api/evaluation").json()["evaluation_status"] == "not_evaluated"


def test_missing_invalid_api_handling_and_demo_reset(client: TestClient):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    # Blank chief complaint must fail Pydantic validation with structured 422
    bad = client.post(
        "/api/patients",
        json={"display_name": "Bad Input", "chief_complaint": "   "},
        headers=nurse_hdr,
    )
    assert bad.status_code == 422
    assert bad.json()["error"] == "validation_error"

    # Demo reset restores clean 10-patient synthetic baseline
    rst = client.post("/api/demo/reset", headers=nurse_hdr)
    assert rst.status_code == 200
    assert rst.json()["seeded_patients"] == 10

    # Patient registered with chief complaint only and ALL vital signs omitted (optional) still triages cleanly
    opt = client.post(
        "/api/patients",
        json={
            "display_name": "Optional Vitals Patient",
            "age": 45,
            "sex": "female",
            "chief_complaint": "Toothache and gum swelling for 2 days",
            "temperature_unit": "C",
        },
        headers=nurse_hdr,
    )
    assert opt.status_code == 201
    assert opt.json()["assessment"]["abstained"] is False
    assert opt.json()["assessment"]["preliminary_triage_level"] in (1, 2, 3, 4, 5)


def test_voice_transcribe_endpoint_with_domain_normalization(client: TestClient, monkeypatch):
    from backend.app.routers import voice as voice_router

    captured = {}

    class _DummyResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, data=None, files=None, json=None):
            if "audio/transcriptions" in url:
                captured["whisper_data"] = data
                return _DummyResp(200, {"text": "high favor."})
            return _DummyResp(200, {"choices": [{"message": {"content": "High fever"}}]})

    monkeypatch.setattr(voice_router.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(voice_router.settings, "GROQ_API_KEY", "dummy-local-test-token")

    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    resp = client.post(
        "/api/voice/transcribe",
        headers=nurse_hdr,
        data={"language": "en"},
        files={"audio": ("complaint.webm", b"RIFF0000WAVEdata" + b"\x00" * 48, "audio/webm")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["transcript"] == "High fever"
    assert body["local_normalized_transcript"] == "High fever"
    assert body["correction_applied"] is True
    assert captured["whisper_data"]["language"] == "en"
    assert "high fever" in captured["whisper_data"]["prompt"].lower()
    assert body["used_llm"] is False  # Fast-path bypasses unnecessary remote LLM call

    # Verify Telugu (indic routing uses whisper-large-v3)
    te_resp = client.post(
        "/api/voice/transcribe",
        headers=nurse_hdr,
        data={"language": "te"},
        files={"audio": ("complaint.webm", b"RIFF0000WAVEdata" + b"\x00" * 48, "audio/webm")},
    )
    assert te_resp.status_code == 200
    assert te_resp.json()["stt_model"] == voice_router.settings.GROQ_STT_INDIC_MODEL

    # F-08: Disallowed non-audio upload rejected with structured 422
    bad_up = client.post(
        "/api/voice/transcribe",
        headers=nurse_hdr,
        files={"audio": ("script.txt", b"alert(1)" * 10, "text/plain")},
    )
    assert bad_up.status_code == 422

    # F-07: PII scrubbing before outbound LLM preserves fever symptoms while removing identifiers
    scrubbed = voice_router.scrub_pii_for_llm(
        "My name is Rajesh Kumar phone 9876543210 email rajesh@example.com high fever 103 since 2 days"
    )
    assert "Rajesh" not in scrubbed
    assert "9876543210" not in scrubbed
    assert "rajesh@example.com" not in scrubbed
    assert "high fever 103 since 2 days" in scrubbed.lower()

    # F-08: Malformed JSON rules import rejected cleanly
    admin_hdr = _login(client, "admin", os.environ["MEDNEX_ADMIN_PASSWORD"])
    bad_rule = client.post(
        "/api/rules/import",
        headers=admin_hdr,
        json={"rule_set_version": "bad", "escalation_rules": [{"wrong_key": 1}]},
    )
    assert bad_rule.status_code == 422


def test_admin_blocked_from_register_and_assess_and_completed_removed_from_queue(client: TestClient):
    nurse_hdr = _login(client, "nurse", os.environ["MEDNEX_NURSE_PASSWORD"])
    admin_hdr = _login(client, "admin", os.environ["MEDNEX_ADMIN_PASSWORD"])

    # Admin MUST NOT be able to register patients
    adm_reg = client.post(
        "/api/patients",
        headers=admin_hdr,
        json={
            "display_name": "Blocked Admin Patient",
            "age": 30,
            "sex": "male",
            "chief_complaint": "Mild cough",
        },
    )
    assert adm_reg.status_code == 403

    # Admin MUST NOT be able to execute triage assessments
    adm_tri = client.post(
        "/api/triage",
        headers=admin_hdr,
        json={"chief_complaint": "Mild cough", "persist": False},
    )
    assert adm_tri.status_code == 403

    # Clinician registers a patient -> Admin MUST NOT be able to review/assess it
    reg = client.post(
        "/api/patients",
        headers=nurse_hdr,
        json={
            "display_name": "Queue Complete Test Patient",
            "age": 40,
            "sex": "female",
            "chief_complaint": "Mild ankle pain for 1 day",
            "systolic_bp": 120,
            "diastolic_bp": 80,
            "pulse_rate": 78,
            "temperature": 36.8,
            "temperature_unit": "C",
            "spo2": 99,
        },
    )
    assert reg.status_code == 201
    body = reg.json()
    aid = body["assessment"]["id"]
    qid = body["queue_entry"]["id"]
    dept = body["assessment"]["recommended_department"]

    adm_rev = client.post(
        f"/api/triage/{aid}/review",
        headers=admin_hdr,
        json={
            "action": "confirmed",
            "confirmed_triage_level": 4,
            "confirmed_department": dept,
        },
    )
    assert adm_rev.status_code == 403

    # Admin still has read-only access to queue & patients list
    assert client.get("/api/queue", headers=admin_hdr).status_code == 200
    assert client.get("/api/patients", headers=admin_hdr).status_code == 200

    # Clinician confirms, starts consultation, and completes -> patient leaves active queue
    assert (
        client.post(
            f"/api/triage/{aid}/review",
            headers=nurse_hdr,
            json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": dept},
        ).status_code
        == 200
    )
    assert (
        client.patch(f"/api/queue/{qid}/status", headers=nurse_hdr, json={"status": "under_consultation"}).status_code
        == 200
    )
    # Once in consultation, editing triage assessment/review must be blocked (422)
    locked_rev = client.post(
        f"/api/triage/{aid}/review",
        headers=nurse_hdr,
        json={"action": "corrected", "confirmed_triage_level": 3, "confirmed_department": dept, "override_reason": "Try late edit"},
    )
    assert locked_rev.status_code == 422
    assert (
        client.patch(f"/api/queue/{qid}/status", headers=nurse_hdr, json={"status": "completed"}).status_code
        == 200
    )

    active_ids = [it["id"] for it in client.get("/api/queue", headers=nurse_hdr).json()["items"]]
    assert qid not in active_ids

    dept_ids = [
        it["id"] for it in client.get(f"/api/queue?department={dept}", headers=nurse_hdr).json()["items"]
    ]
    assert qid not in dept_ids

    # Archive lookup explicitly requesting status=completed still retains record
    completed_ids = [
        it["id"] for it in client.get("/api/queue?status=completed", headers=nurse_hdr).json()["items"]
    ]
    assert qid in completed_ids

    # Register a brand-new P1 critical patient after older P4/P5 patients -> must appear first in queue
    crit = client.post(
        "/api/patients",
        headers=nurse_hdr,
        json={
            "display_name": "Late Critical Arrival",
            "age": 62,
            "sex": "male",
            "chief_complaint": "Crushing chest pain and gasping for breath",
            "systolic_bp": 74,
            "diastolic_bp": 48,
            "pulse_rate": 138,
            "temperature": 37.0,
            "temperature_unit": "C",
            "spo2": 82,
        },
    )
    assert crit.status_code == 201
    crit_qid = crit.json()["queue_entry"]["id"]
    q_items = client.get("/api/queue", headers=nurse_hdr).json()["items"]
    assert q_items[0]["id"] == crit_qid or (q_items[0]["confirmed_priority"] or q_items[0]["preliminary_priority"] or 0) <= 1

