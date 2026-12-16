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
os.environ["MEDNEX_SEED_DEMO_ON_STARTUP"] = "false"
os.environ["MEDNEX_NURSE_PASSWORD"] = "TestNurse!26#Local"
os.environ["MEDNEX_DOCTOR_PASSWORD"] = "TestDoctor!26#Local"
os.environ["MEDNEX_ADMIN_PASSWORD"] = "TestAdmin!26#Local"
os.environ["MEDNEX_RECEPTION_PASSWORD"] = "TestRec!26#Local"
os.environ["MEDNEX_ENABLE_DEMO_LOGIN"] = "true"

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

    # Zero mock patients seeded on initial startup
    nurse_hdr = _login(client, "nurse.anita", os.environ["MEDNEX_NURSE_PASSWORD"])
    assert client.get("/api/patients", headers=nurse_hdr).json()["total"] == 0
    assert client.get("/api/queue").json()["total"] == 0


def test_rbac_enforcement(client: TestClient):
    # Unauthenticated mutation must return 401
    r = client.post("/api/patients", json={"display_name": "Anon", "chief_complaint": "fever"})
    assert r.status_code == 401

    # Unauthenticated clinical PII and audit endpoints must reject access (401)
    assert client.get("/api/patients").status_code == 401
    assert client.get("/api/patients/1").status_code == 401
    assert client.get("/api/audit-logs").status_code == 401
    assert client.get("/api/export/patients").status_code == 401

    # Unauthenticated queue query redacts patient names and clinical complaints
    anon_q = client.get("/api/queue").json()["items"]
    if anon_q:
        assert anon_q[0]["patient_code"] == "PROTECTED"
        assert "Sign in required" in anon_q[0]["chief_complaint"]

    # Nurse can register patient, but cannot modify department configuration or export PHI (403)
    nurse_hdr = _login(client, "nurse.anita", os.environ["MEDNEX_NURSE_PASSWORD"])
    r_dept = client.patch("/api/departments/1", json={"active_doctors": 5}, headers=nurse_hdr)
    assert r_dept.status_code == 403
    assert client.get("/api/export/patients", headers=nurse_hdr).status_code == 403


def test_patient_registration_triage_review_and_queue_ordering(client: TestClient):
    nurse_hdr = _login(client, "nurse.anita", os.environ["MEDNEX_NURSE_PASSWORD"])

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

    # Confirm both with equal priority P4
    r1 = client.post(
        f"/api/triage/{a1_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": "General Medicine"},
        headers=nurse_hdr,
    )
    assert r1.status_code == 200

    r2 = client.post(
        f"/api/triage/{a2_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": "General Medicine"},
        headers=nurse_hdr,
    )
    assert r2.status_code == 200

    # Verify tok1 appears before tok2 in waiting queue
    q = client.get("/api/queue?status=waiting").json()["items"]
    tokens = [item["token_number"] for item in q]
    assert tokens.index(tok1) < tokens.index(tok2)


def test_simulation_and_official_evaluation_import(client: TestClient):
    sim = client.post(
        "/api/simulation",
        json={"num_patients": 80, "arrival_rate_per_hour": 30, "doctors_multiplier": 1.0, "seed": 42},
    )
    assert sim.status_code == 200
    sim_body = sim.json()
    assert sim_body["is_simulation"] is True
    assert sim_body["mednex_priority"]["emergency_avg_wait_min"] <= sim_body["fcfs"]["emergency_avg_wait_min"]

    admin_hdr = _login(client, "admin.ops", os.environ["MEDNEX_ADMIN_PASSWORD"])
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
    nurse_hdr = _login(client, "nurse.anita", os.environ["MEDNEX_NURSE_PASSWORD"])
    # Blank chief complaint must fail Pydantic validation with structured 422
    bad = client.post(
        "/api/patients",
        json={"display_name": "Bad Input", "chief_complaint": "   "},
        headers=nurse_hdr,
    )
    assert bad.status_code == 422
    assert bad.json()["error"] == "validation_error"

    # Reset clears transactional patient records back to 0 without seeding mock data
    rst = client.post("/api/demo/reset", headers=nurse_hdr)
    assert rst.status_code == 200
    assert rst.json()["seeded_patients"] == 0
    assert client.get("/api/patients", headers=nurse_hdr).json()["total"] == 0


def test_portal_verification_role_boundaries_and_end_to_end_workflow(client: TestClient):
    # Portal mismatch must reject even with valid credentials
    bad_portal = client.post(
        "/api/auth/login",
        json={
            "identifier": "MNX-REC-301",
            "password": os.environ["MEDNEX_RECEPTION_PASSWORD"],
            "portal": "doctor",
        },
    )
    assert bad_portal.status_code == 403

    # Email login with matching portal succeeds
    rec_login = client.post(
        "/api/auth/login",
        json={
            "identifier": "reception@mednex.org",
            "password": os.environ["MEDNEX_RECEPTION_PASSWORD"],
            "organization": "MedNex Metro OPD",
            "portal": "staff_admin",
        },
    )
    assert rec_login.status_code == 200
    rec_hdr = {"Authorization": f"Bearer {rec_login.json()['access_token']}"}
    assert rec_login.json()["role"] == "reception"

    # Reception CANNOT perform clinical triage (either inline or via /api/triage)
    rec_triage_blocked = client.post(
        "/api/patients",
        json={"display_name": "Should Fail Triage", "chief_complaint": "chest pain", "run_triage_immediately": True},
        headers=rec_hdr,
    )
    assert rec_triage_blocked.status_code == 403

    # Admin CANNOT execute triage or clinical reviews
    admin_hdr = _login(client, "admin.ops", os.environ["MEDNEX_ADMIN_PASSWORD"])
    admin_triage_blocked = client.post(
        "/api/triage",
        json={"chief_complaint": "fever", "persist": False},
        headers=admin_hdr,
    )
    assert admin_triage_blocked.status_code == 403

    # Step 1: Reception registers patient and issues token in awaiting_triage status
    rec_reg = client.post(
        "/api/patients",
        json={
            "display_name": "Arjun Reception Handoff",
            "age": 52,
            "sex": "male",
            "chief_complaint": "Chest tightness on exertion since morning",
            "run_triage_immediately": False,
        },
        headers=rec_hdr,
    )
    assert rec_reg.status_code == 201
    p_id = rec_reg.json()["patient"]["id"]
    token_num = rec_reg.json()["queue_entry"]["token_number"]
    assert rec_reg.json()["queue_entry"]["status"] == "awaiting_triage"

    # Step 2: Triage Nurse captures vitals & runs AI triage preserving original token number
    nurse_hdr = _login(client, "MNX-NUR-101", os.environ["MEDNEX_NURSE_PASSWORD"])
    intake_res = client.post(
        f"/api/patients/{p_id}/intake",
        json={
            "chief_complaint": "Chest tightness radiating to shoulder since 2 hours",
            "symptom_duration_hours": 2.0,
            "systolic_bp": 148,
            "diastolic_bp": 94,
            "pulse_rate": 108,
            "temperature": 37.0,
            "temperature_unit": "C",
            "spo2": 95,
            "known_conditions": "Hypertension",
            "run_triage_immediately": True,
        },
        headers=nurse_hdr,
    )
    assert intake_res.status_code == 200
    assert intake_res.json()["queue_entry"]["token_number"] == token_num
    assert intake_res.json()["queue_entry"]["status"] == "awaiting_review"
    assess_id = intake_res.json()["assessment"]["id"]

    # Nurse confirms priority P2 and assigns Cardiology
    confirm_res = client.post(
        f"/api/triage/{assess_id}/review",
        json={
            "action": "confirmed",
            "confirmed_triage_level": 2,
            "confirmed_department": "Cardiology",
            "notes": "ECG ordered at triage desk",
        },
        headers=nurse_hdr,
    )
    assert confirm_res.status_code == 200
    q_id = confirm_res.json()["queue_entry"]["id"]
    assert confirm_res.json()["queue_entry"]["status"] == "waiting"

    # Step 3: Demo Doctor (assigned strictly to Emergency Medicine, Cardiology, General Medicine)
    demo_doc_login = client.post("/api/auth/demo-login", json={"portal": "doctor"})
    assert demo_doc_login.status_code == 200
    demo_doc_hdr = {"Authorization": f"Bearer {demo_doc_login.json()['access_token']}"}
    assert "Cardiology" in demo_doc_login.json()["assigned_departments"]

    # Demo doctor sees Cardiology patient and can start & complete consultation
    doc_q = client.get("/api/queue", headers=demo_doc_hdr).json()["items"]
    assert any(item["patient_id"] == p_id for item in doc_q)
    assert all(item["effective_department"] in demo_doc_login.json()["assigned_departments"] for item in doc_q)

    start_consult = client.patch(
        f"/api/queue/{q_id}/status",
        json={"status": "under_consultation", "notes": "Doctor evaluating cardiac vitals"},
        headers=demo_doc_hdr,
    )
    assert start_consult.status_code == 200
    assert start_consult.json()["status"] == "under_consultation"

    complete_consult = client.patch(
        f"/api/queue/{q_id}/status",
        json={"status": "completed", "notes": "Consultation finalized"},
        headers=demo_doc_hdr,
    )
    assert complete_consult.status_code == 200
    assert complete_consult.json()["status"] == "completed"

    # Register a Pediatrics patient as nurse and verify demo.doctor CANNOT access Pediatrics (403)
    ped_p = client.post(
        "/api/patients",
        json={
            "display_name": "Child Pediatrics Synthetic",
            "age": 6,
            "sex": "female",
            "chief_complaint": "Mild ear ache and fever",
            "systolic_bp": 100,
            "diastolic_bp": 65,
            "pulse_rate": 98,
            "temperature": 38.0,
            "temperature_unit": "C",
            "spo2": 99,
        },
        headers=nurse_hdr,
    )
    ped_id = ped_p.json()["patient"]["id"]
    ped_a_id = ped_p.json()["assessment"]["id"]
    client.post(
        f"/api/triage/{ped_a_id}/review",
        json={"action": "confirmed", "confirmed_triage_level": 4, "confirmed_department": "Pediatrics"},
        headers=nurse_hdr,
    )
    assert client.get(f"/api/patients/{ped_id}", headers=demo_doc_hdr).status_code == 403

    # Step 4: Admin can list and create staff accounts via /api/admin/staff
    staff_list = client.get("/api/admin/staff", headers=admin_hdr)
    assert staff_list.status_code == 200
    assert any(u["role"] == "reception" for u in staff_list.json()["items"])

    # Demo isolation: demo accounts must NEVER access a real (is_synthetic=False) patient record
    from backend.app.database import SessionLocal
    from backend.app.models import Patient as PatientModel

    with SessionLocal() as db:
        real_p = PatientModel(patient_code="REAL-HOSP-001", display_name="Real Hospital Patient", age=44, sex="male", is_synthetic=False)
        db.add(real_p)
        db.commit()
        db.refresh(real_p)
        real_pid = real_p.id

    demo_nurse_login = client.post("/api/auth/demo-login", json={"portal": "nurse"})
    assert demo_nurse_login.status_code == 200
    demo_nurse_hdr = {"Authorization": f"Bearer {demo_nurse_login.json()['access_token']}"}
    assert client.get(f"/api/patients/{real_pid}", headers=demo_nurse_hdr).status_code == 403
    visible_codes = [p["patient_code"] for p in client.get("/api/patients", headers=demo_nurse_hdr).json()["items"]]
    assert "REAL-HOSP-001" not in visible_codes
