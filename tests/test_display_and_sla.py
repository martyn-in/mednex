"""Tests for Zero-PII public waiting-room display (/api/queue/public-display) and Primer target wait SLA alerts."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app import database as db_mod, main as main_mod
from backend.app.clinical_flags import compute_wait_sla, get_priority_target_minutes
from backend.app.database import Base, get_db
from backend.app.demo_seed import ensure_base_records
from backend.app.main import app
from backend.app.models import QueueEntry
from backend.app.safety_engine import load_active_rules

os.environ.setdefault("MEDNEX_NURSE_PASSWORD", "TestNurse!26#Local")
os.environ.setdefault("MEDNEX_ADMIN_PASSWORD", "TestAdmin!26#Local")

FORBIDDEN_PUBLIC_KEYS = {
    "patient_id",
    "patient_code",
    "display_name",
    "age",
    "sex",
    "chief_complaint",
    "vitals_summary",
    "condition_badges",
    "detected_red_flags",
    "reasons",
    "missing_fields",
    "invalid_fields",
    "calibrated_confidence",
    "assessment_id",
    "unacknowledged_alerts",
}


@pytest.fixture(scope="module")
def env():
    local_db = Path(__file__).resolve().parent.parent / "data" / "test_mednex_display_sla.db"
    if local_db.exists():
        local_db.unlink()
    d_engine = create_engine(f"sqlite:///{local_db.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=d_engine)
    DSession = sessionmaker(autocommit=False, autoflush=False, bind=d_engine)

    orig_db_session = db_mod.SessionLocal
    orig_main_session = main_mod.SessionLocal
    orig_main_engine = main_mod.engine
    db_mod.SessionLocal = DSession
    main_mod.SessionLocal = DSession
    main_mod.engine = d_engine

    def _override_get_db():
        db = DSession()
        try:
            yield db
        finally:
            db.close()

    with DSession() as seed_db:
        ensure_base_records(seed_db)

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client, DSession

    app.dependency_overrides.pop(get_db, None)
    db_mod.SessionLocal = orig_db_session
    main_mod.SessionLocal = orig_main_session
    main_mod.engine = orig_main_engine
    d_engine.dispose()
    if local_db.exists():
        local_db.unlink()


def test_official_rubric_targets_and_sla_helper():
    targets = get_priority_target_minutes(load_active_rules())
    assert targets == {1: 0, 2: 10, 3: 30, 4: 120, 5: 240}

    p2_breach = compute_wait_sla(
        status="waiting",
        confirmed_priority=2,
        preliminary_priority=2,
        requires_immediate_review=True,
        abstained=False,
        waiting_minutes=15.0,
        target_minutes_map=targets,
    )
    assert p2_breach["target_review_minutes"] == 10
    assert p2_breach["wait_breached"] is True
    assert p2_breach["wait_overdue_minutes"] == 5.0

    p4_ok = compute_wait_sla(
        status="waiting",
        confirmed_priority=4,
        preliminary_priority=4,
        requires_immediate_review=False,
        abstained=False,
        waiting_minutes=15.0,
        target_minutes_map=targets,
    )
    assert p4_ok["wait_breached"] is False

    in_consult = compute_wait_sla(
        status="under_consultation",
        confirmed_priority=1,
        preliminary_priority=1,
        requires_immediate_review=True,
        abstained=False,
        waiting_minutes=90.0,
        target_minutes_map=targets,
    )
    assert in_consult["wait_breached"] is False


def test_public_display_zero_pii_and_breached_filter(env):
    client, DSession = env
    login = client.post("/api/auth/login", json={"username": "nurse", "password": os.environ["MEDNEX_NURSE_PASSWORD"]})
    assert login.status_code == 200
    nurse_hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Register 2 patients: P2 overdue (backdated 16m), P4 normal (waiting 15m), plus 1 completed
    r_em = client.post(
        "/api/patients",
        headers=nurse_hdr,
        json={
            "display_name": "SECRET_NAME_EMERGENCY",
            "age": 55,
            "sex": "male",
            "chief_complaint": "Chest pain since 1 hour",
            "systolic_bp": 120,
            "diastolic_bp": 80,
            "pulse_rate": 98,
            "temperature": 37.0,
            "temperature_unit": "C",
            "spo2": 97,
        },
    )
    assert r_em.status_code == 201
    em_a = r_em.json()["assessment"]["id"]
    em_q = r_em.json()["queue_entry"]["id"]
    em_tok = r_em.json()["queue_entry"]["token_number"]
    assert client.post(
        f"/api/triage/{em_a}/review",
        headers=nurse_hdr,
        json={"action": "confirmed", "confirmed_triage_level": 2, "confirmed_department": "Emergency/Casualty"},
    ).status_code == 200

    r_mild = client.post(
        "/api/patients",
        headers=nurse_hdr,
        json={
            "display_name": "SECRET_NAME_MILD",
            "age": 28,
            "sex": "female",
            "chief_complaint": "Mild ankle discomfort for 1 day",
            "systolic_bp": 118,
            "diastolic_bp": 78,
            "pulse_rate": 76,
            "temperature": 36.8,
            "temperature_unit": "C",
            "spo2": 99,
        },
    )
    assert r_mild.status_code == 201
    mild_q = r_mild.json()["queue_entry"]["id"]
    mild_tok = r_mild.json()["queue_entry"]["token_number"]

    r_done = client.post(
        "/api/patients",
        headers=nurse_hdr,
        json={
            "display_name": "SECRET_NAME_DONE",
            "age": 40,
            "sex": "male",
            "chief_complaint": "Routine prescription refill",
            "systolic_bp": 120,
            "diastolic_bp": 80,
            "pulse_rate": 74,
            "temperature": 36.7,
            "temperature_unit": "C",
            "spo2": 99,
        },
    )
    assert r_done.status_code == 201
    done_a = r_done.json()["assessment"]["id"]
    done_q = r_done.json()["queue_entry"]["id"]
    done_tok = r_done.json()["queue_entry"]["token_number"]
    done_dept = r_done.json()["assessment"]["recommended_department"]
    assert client.post(
        f"/api/triage/{done_a}/review",
        headers=nurse_hdr,
        json={"action": "confirmed", "confirmed_triage_level": 5, "confirmed_department": done_dept},
    ).status_code == 200
    assert client.patch(f"/api/queue/{done_q}/status", headers=nurse_hdr, json={"status": "completed"}).status_code == 200

    # Backdate arrival times: em_q -> 16m ago (P2 breached!), mild_q -> 15m ago (awaiting_review / unconfirmed)
    past_16 = datetime.now(timezone.utc) - timedelta(minutes=16)
    with DSession() as db:
        q1 = db.query(QueueEntry).filter(QueueEntry.id == em_q).first()
        q1.arrival_time = past_16
        q2 = db.query(QueueEntry).filter(QueueEntry.id == mild_q).first()
        q2.arrival_time = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    # 1. Public display requires NO auth and exposes ZERO PII
    pub_resp = client.get("/api/queue/public-display")
    assert pub_resp.status_code == 200
    raw_text = pub_resp.text
    assert "SECRET_NAME_EMERGENCY" not in raw_text
    assert "SECRET_NAME_MILD" not in raw_text
    assert "SECRET_NAME_DONE" not in raw_text
    assert "Chest pain" not in raw_text
    assert "MNX-2026-" not in raw_text

    pub = pub_resp.json()
    all_pub_tokens = [x["token_number"] for x in pub["now_serving"] + pub["waiting"]]
    assert em_tok in all_pub_tokens
    assert mild_tok in all_pub_tokens
    assert done_tok not in all_pub_tokens  # completed omitted

    for item in pub["now_serving"] + pub["waiting"]:
        assert not (set(item.keys()) & FORBIDDEN_PUBLIC_KEYS)
        if item["token_number"] == mild_tok:
            # Unconfirmed awaiting_review must NOT leak preliminary priority publicly
            assert item["priority_level"] is None
        if item["token_number"] == em_tok:
            assert item["priority_level"] == 2
            assert item["wait_breached"] is True

    # 2. Authenticated queue breached_only filter & dashboard KPI
    q_breached = client.get("/api/queue?breached_only=true", headers=nurse_hdr).json()
    assert q_breached["breached_count"] >= 1
    assert any(it["id"] == em_q for it in q_breached["items"])
    assert all(it["wait_breached"] is True for it in q_breached["items"])
    assert all(it["id"] != mild_q for it in q_breached["items"])

    dash = client.get("/api/dashboard", headers=nurse_hdr).json()
    assert dash["kpis"]["wait_breached_count"] >= 1
