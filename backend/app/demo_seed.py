"""Seed departments, RBAC demo accounts, and the 7 judge-friendly synthetic demonstration scenarios."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from backend.app.auth import hash_password
from backend.app.config import settings
from backend.app.models import (
    AuditLog,
    ClinicalReview,
    Department,
    EscalationAlert,
    ModelEvaluationResult,
    Patient,
    PatientIntakeRecord,
    QueueEntry,
    TriageAssessment,
    UserAccount,
)
from backend.app.triage_service import persist_triage_assessment, run_triage_inference
from ml.text_features import detect_complaint_languages


DEFAULT_DEPARTMENT_CONFIGS: List[Dict[str, Any]] = [
    {"name": "Emergency/Casualty", "code": "EMG", "active_doctors": 3, "avg_consult_minutes": 14.0, "description": "EVERY Level 1 or Level 2 patient, whatever the complaint"},
    {"name": "General Medicine", "code": "GEN", "active_doctors": 4, "avg_consult_minutes": 10.0, "description": "Fever, cold/cough, chest infection, gastritis, loose motions, diabetes, BP, headache, refills"},
    {"name": "Paediatrics", "code": "PED", "active_doctors": 3, "avg_consult_minutes": 11.0, "description": "Children < 12y with medical complaints & all infants < 3 months"},
    {"name": "Obstetrics & Gynaecology", "code": "OBG", "active_doctors": 2, "avg_consult_minutes": 13.0, "description": "Pregnancy check-ups, obstetric complaints, period & pelvic care"},
    {"name": "General Surgery", "code": "SUR", "active_doctors": 2, "avg_consult_minutes": 13.0, "description": "Wounds, boils, diabetic foot, dog bites, appendicitis, stone pain, hernia, piles"},
    {"name": "Orthopaedics", "code": "ORT", "active_doctors": 2, "avg_consult_minutes": 12.0, "description": "Back/neck/knee pain, sprains, suspected fractures, chest-wall injury"},
    {"name": "ENT", "code": "ENT", "active_doctors": 2, "avg_consult_minutes": 9.0, "description": "Ear pain/discharge, blocked ear, sore throat/tonsils, nose bleeds, foreign body"},
    {"name": "Ophthalmology", "code": "OPH", "active_doctors": 2, "avg_consult_minutes": 10.0, "description": "Refractive error/glasses, cataract, red eye, foreign body in eye"},
    {"name": "Dermatology", "code": "DER", "active_doctors": 2, "avg_consult_minutes": 9.0, "description": "Itching/scabies, ringworm, eczema, acne, white patches, urticaria"},
    {"name": "Psychiatry", "code": "PSY", "active_doctors": 1, "avg_consult_minutes": 16.0, "description": "Anxiety, sleep problems, low mood, mild alcohol withdrawal"},
    {"name": "Dental", "code": "DEN", "active_doctors": 2, "avg_consult_minutes": 11.0, "description": "Toothache, gum bleeding while brushing, dental swelling, wisdom tooth"},
    {"name": "Cardiology", "code": "CAR", "active_doctors": 2, "avg_consult_minutes": 15.0, "description": "Stable exertional breathlessness with leg swelling, settled palpitations"},
    {"name": "Pulmonology/Chest & TB", "code": "PUL", "active_doctors": 2, "avg_consult_minutes": 13.0, "description": "Cough > 2 weeks / suspected TB, TB on treatment, asthma/COPD (12+ y)"},
]

def _get_bootstrap_accounts() -> List[tuple]:
    """Load staff accounts (Clinician station + Admin from environment variables, never hardcoded passwords)."""
    candidates = [
        ("nurse", "Clinician Triage Station", "nurse", os.getenv("MEDNEX_NURSE_PASSWORD", "")),
        ("admin", "Hospital Operations Admin", "admin", os.getenv("MEDNEX_ADMIN_PASSWORD", "")),
    ]
    return [c for c in candidates if c[3].strip()]

# Demonstration clinical scenarios representing core triage capabilities
DEMO_SCENARIOS: List[Dict[str, Any]] = [
    {
        "scenario_key": "routine_intake",
        "scenario_title": "Routine OPD Visit",
        "scenario_capability": "Standard low-acuity classification, calibrated confidence, and queue entry",
        "display_name": "Rameshwar Rao",
        "age": 54,
        "sex": "male",
        "chief_complaint": "Routine blood pressure and diabetes medication refill checkup, feeling stable",
        "symptom_duration_hours": 240.0,
        "systolic_bp": 126,
        "diastolic_bp": 80,
        "pulse_rate": 74,
        "temperature": 36.7,
        "temperature_unit": "C",
        "spo2": 99,
        "known_conditions": "Type 2 Diabetes, Hypertension",
        "current_medications": "Metformin 500mg, Amlodipine 5mg",
        "additional_observations": "Ambulatory, calm, carrying prior OPD slip",
        "auto_confirm": True,
        "confirm_status": "waiting",
        "minutes_ago": 35,
    },
    {
        "scenario_key": "potential_emergency",
        "scenario_title": "Acute Chest Pain (Emergency)",
        "scenario_capability": "Deterministic Safety Engine red-flag override + urgent alert banner",
        "display_name": "Lakshmi Devi",
        "age": 61,
        "sex": "female",
        "chief_complaint": "Sudden crushing chest pain radiating to left arm with sweating and dizziness",
        "symptom_duration_hours": 1.5,
        "systolic_bp": 86,
        "diastolic_bp": 54,
        "pulse_rate": 126,
        "temperature": 36.9,
        "temperature_unit": "C",
        "spo2": 88,
        "known_conditions": "Hypertension, Coronary Artery Disease",
        "current_medications": "Aspirin 75mg",
        "additional_observations": "Diaphoretic on wheelchair at triage desk",
        "auto_confirm": False,
        "confirm_status": "awaiting_review",
        "minutes_ago": 6,
    },
    {
        "scenario_key": "missing_vitals",
        "scenario_title": "Incomplete Vital Signs",
        "scenario_capability": "Safety gate abstains rather than fabricating missing measurements",
        "display_name": "Suresh Babu",
        "age": 42,
        "sex": "male",
        "chief_complaint": "Intermittent abdominal discomfort and fatigue since yesterday evening",
        "symptom_duration_hours": 18.0,
        "systolic_bp": None,
        "diastolic_bp": None,
        "pulse_rate": None,
        "temperature": None,
        "temperature_unit": "",
        "spo2": 97,
        "known_conditions": "None reported",
        "current_medications": "None",
        "additional_observations": "BP cuff busy; pulse oximeter reading captured only",
        "auto_confirm": False,
        "confirm_status": "awaiting_review",
        "minutes_ago": 14,
    },
    {
        "scenario_key": "invalid_temperature_units",
        "scenario_title": "Invalid Temperature Unit",
        "scenario_capability": "Flags 102.8 °C contradiction without silently converting to Fahrenheit",
        "display_name": "Kavitha Kumari",
        "age": 29,
        "sex": "female",
        "chief_complaint": "Body ache, mild cough and sore throat since 2 days",
        "symptom_duration_hours": 48.0,
        "systolic_bp": 118,
        "diastolic_bp": 76,
        "pulse_rate": 88,
        "temperature": 102.8,
        "temperature_unit": "C",
        "spo2": 98,
        "known_conditions": "None",
        "current_medications": "Paracetamol 500mg",
        "additional_observations": "Unit entered as C instead of F; requires manual verification",
        "auto_confirm": False,
        "confirm_status": "awaiting_review",
        "minutes_ago": 19,
    },
    {
        "scenario_key": "multilingual_ambiguous",
        "scenario_title": "Multilingual Hinglish & Telugu",
        "scenario_capability": "Multilingual TF-IDF + script/transliteration clinical concept extraction",
        "display_name": "Venkatesh Yadav",
        "age": 48,
        "sex": "male",
        "chief_complaint": "Subah se saans phoolna aur ఛాతీలో కొంచెం నొప్పి lag raha hai, chala neerasam ga undi",
        "symptom_duration_hours": 5.0,
        "systolic_bp": 148,
        "diastolic_bp": 94,
        "pulse_rate": 106,
        "temperature": 99.1,
        "temperature_unit": "F",
        "spo2": 93,
        "known_conditions": "Asthma",
        "current_medications": "Salbutamol inhaler PRN",
        "additional_observations": "Mixed Hindi transliteration + Telugu script complaint",
        "auto_confirm": False,
        "confirm_status": "awaiting_review",
        "minutes_ago": 9,
    },
    {
        "scenario_key": "low_confidence",
        "scenario_title": "Uncertain Presentation",
        "scenario_capability": "Calibrated uncertainty triggers abstention instead of overconfident guess",
        "display_name": "Meena Begum",
        "age": 36,
        "sex": "female",
        "chief_complaint": "Mild body fatigue and uneasy feeling since 3 days, unclear discomfort",
        "symptom_duration_hours": 72.0,
        "systolic_bp": 126,
        "diastolic_bp": 80,
        "pulse_rate": 91,
        "temperature": 37.6,
        "temperature_unit": "C",
        "spo2": 97,
        "known_conditions": "None",
        "current_medications": "None",
        "additional_observations": "Nonspecific presentation across overlapping symptom categories",
        "auto_confirm": False,
        "confirm_status": "awaiting_review",
        "minutes_ago": 22,
    },
    {
        "scenario_key": "nurse_correction",
        "scenario_title": "Clinician Priority Override",
        "scenario_capability": "Full clinician override workflow with mandatory audit trail log",
        "display_name": "Aarav Patel",
        "age": 8,
        "sex": "male",
        "chief_complaint": "Child with mild fever and runny nose for 2 days, active",
        "symptom_duration_hours": 48.0,
        "systolic_bp": 102,
        "diastolic_bp": 66,
        "pulse_rate": 94,
        "temperature": 99.6,
        "temperature_unit": "F",
        "spo2": 98,
        "known_conditions": "None",
        "current_medications": "Pediatric paracetamol syrup",
        "additional_observations": "Nurse upgraded urgency after observing decreased oral intake",
        "auto_confirm": True,
        "confirm_override": {"level": 2, "department": "Pediatrics", "reason": "Nurse observed poor oral fluid intake & lethargy in pediatric patient."},
        "confirm_status": "waiting",
        "minutes_ago": 28,
    },
]

ADDITIONAL_QUEUE_SAMPLES: List[Dict[str, Any]] = [
    {
        "display_name": "Prakash Nair",
        "age": 34,
        "sex": "male",
        "chief_complaint": "Ankle sprain after twisting foot yesterday, unable to bear weight",
        "symptom_duration_hours": 20.0,
        "systolic_bp": 128,
        "diastolic_bp": 82,
        "pulse_rate": 86,
        "temperature": 36.8,
        "temperature_unit": "C",
        "spo2": 99,
        "known_conditions": "None",
        "current_medications": "None",
        "status": "under_consultation",
        "confirmed_priority": 3,
        "confirmed_department": "Orthopedics",
        "minutes_ago": 44,
    },
    {
        "display_name": "Farhana Siddiqui",
        "age": 24,
        "sex": "female",
        "chief_complaint": "Sore throat, tonsil discomfort and blocked nose for 4 days",
        "symptom_duration_hours": 96.0,
        "systolic_bp": 116,
        "diastolic_bp": 74,
        "pulse_rate": 78,
        "temperature": 98.9,
        "temperature_unit": "F",
        "spo2": 99,
        "known_conditions": "None",
        "current_medications": "Warm saline gargles",
        "status": "completed",
        "confirmed_priority": 4,
        "confirmed_department": "ENT",
        "minutes_ago": 68,
    },
    {
        "display_name": "Harish Goud",
        "age": 63,
        "sex": "male",
        "chief_complaint": "తీవ్రమైన తలనొప్పి మరియు తల తిరుగుతోంది — sudden vertigo and headache",
        "symptom_duration_hours": 4.0,
        "systolic_bp": 168,
        "diastolic_bp": 102,
        "pulse_rate": 96,
        "temperature": 37.0,
        "temperature_unit": "C",
        "spo2": 97,
        "known_conditions": "Hypertension",
        "current_medications": "Telmisartan 40mg",
        "status": "waiting",
        "confirmed_priority": 3,
        "confirmed_department": "General Medicine",
        "minutes_ago": 17,
    },
]


def ensure_base_records(db: Session) -> None:
    """Seed departments and demo RBAC accounts idempotently if empty."""
    for d in DEFAULT_DEPARTMENT_CONFIGS:
        if not db.query(Department).filter(Department.name == d["name"]).first():
            db.add(Department(**d))

    for username, full_name, role, raw_pw in _get_bootstrap_accounts():
        if not db.query(UserAccount).filter(UserAccount.username == username).first():
            db.add(
                UserAccount(
                    username=username,
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(raw_pw),
                    is_active=True,
                )
            )
    if not db.query(UserAccount).filter(UserAccount.username == "doctor").first():
        import secrets

        db.add(
            UserAccount(
                username="doctor",
                full_name="OPD Doctor Consultation Desk",
                role="doctor",
                password_hash=hash_password(secrets.token_urlsafe(32)),
                is_active=True,
            )
        )
    db.commit()

    # On ephemeral serverless containers (Vercel), pre-load verified measured holdout metrics from disk if DB is fresh
    if settings.IS_VERCEL and db.query(ModelEvaluationResult).count() == 0:
        cleared = db.query(AuditLog).filter(AuditLog.action == "evaluations_cleared").first()
        eval_json_path = settings.MODELS_DIR / "latest_evaluation.json"
        if not cleared and eval_json_path.exists():
            try:
                report = json.loads(eval_json_path.read_text(encoding="utf-8"))
                m = report.get("metrics") or {}
                if m:
                    db.add(
                        ModelEvaluationResult(
                            evaluation_scope=report.get("evaluation_scope", "official_h1_holdout_20pct"),
                            is_official=bool(report.get("is_official_evaluation", True)),
                            model_version=report.get("model_version", "mednex-h1-v3.0.0"),
                            dataset_source=report.get("dataset_source", "H1_OPD_Triage_Assistant"),
                            triage_accuracy=m.get("triage_accuracy"),
                            emergency_recall=m.get("emergency_recall"),
                            emergency_false_negatives=m.get("emergency_false_negatives"),
                            department_accuracy=m.get("department_accuracy"),
                            precision_macro=m.get("precision_macro"),
                            recall_macro=m.get("recall_macro"),
                            f1_macro=m.get("f1_macro"),
                            weighted_undertriage_error=m.get("weighted_undertriage_error"),
                            abstention_rate=m.get("abstention_rate"),
                            mean_latency_ms=report.get("mean_assessment_latency_ms"),
                            full_report=report,
                        )
                    )
                    db.commit()
            except Exception:
                db.rollback()


def seed_demo_patients(db: Session) -> Dict[str, Any]:
    """Populate the 7 core judge demonstration scenarios plus realistic active OPD queue entries."""
    now = datetime.now(timezone.utc)
    created_codes: List[str] = []

    for idx, sc in enumerate(DEMO_SCENARIOS, start=1):
        arrival_dt = now - timedelta(minutes=sc["minutes_ago"])
        p = Patient(
            patient_code=f"MNX-2026-{idx:04d}",
            display_name=sc["display_name"],
            age=sc["age"],
            sex=sc["sex"],
            is_synthetic=True,
        )
        db.add(p)
        db.flush()

        intake = PatientIntakeRecord(
            patient_id=p.id,
            chief_complaint=sc["chief_complaint"],
            detected_languages=detect_complaint_languages(sc["chief_complaint"]),
            symptom_duration_hours=sc["symptom_duration_hours"],
            systolic_bp=sc["systolic_bp"],
            diastolic_bp=sc["diastolic_bp"],
            pulse_rate=sc["pulse_rate"],
            temperature=sc["temperature"],
            temperature_unit=sc["temperature_unit"],
            spo2=sc["spo2"],
            known_conditions=sc["known_conditions"],
            current_medications=sc["current_medications"],
            additional_observations=sc["additional_observations"],
            is_demo_scenario=True,
            demo_scenario_key=sc["scenario_key"],
        )
        db.add(intake)
        db.flush()

        result = run_triage_inference(sc)
        assessment, queue_entry = persist_triage_assessment(
            db,
            patient=p,
            intake_record=intake,
            result=result,
            actor_username="nurse.anita",
            actor_role="nurse",
            arrival_time=arrival_dt,
        )

        if sc.get("auto_confirm"):
            override = sc.get("confirm_override")
            if override:
                conf_lvl = override["level"]
                conf_dept = override["department"]
                action = "corrected"
                reason = override["reason"]
            else:
                conf_lvl = assessment.preliminary_triage_level or 4
                conf_dept = assessment.recommended_department or "General Medicine"
                action = "confirmed"
                reason = "Confirmed after intake check"

            db.add(
                ClinicalReview(
                    assessment_id=assessment.id,
                    patient_id=p.id,
                    reviewer_username="nurse.anita",
                    reviewer_role="nurse",
                    action=action,
                    confirmed_triage_level=conf_lvl,
                    confirmed_department=conf_dept,
                    override_reason=reason if action == "corrected" else None,
                    notes=reason,
                )
            )
            assessment.is_preliminary = False
            queue_entry.confirmed_priority = conf_lvl
            queue_entry.confirmed_department = conf_dept
            queue_entry.status = sc.get("confirm_status", "waiting")
            queue_entry.review_confirmed_at = arrival_dt + timedelta(minutes=2)

            if action == "corrected":
                db.add(
                    AuditLog(
                        actor_username="nurse.anita",
                        actor_role="nurse",
                        action="priority_corrected",
                        entity_type="queue_entry",
                        entity_id=str(queue_entry.id),
                        before_state={
                            "preliminary_triage_level": assessment.preliminary_triage_level,
                            "recommended_department": assessment.recommended_department,
                        },
                        after_state={
                            "confirmed_priority": conf_lvl,
                            "confirmed_department": conf_dept,
                        },
                        details=reason,
                    )
                )

        created_codes.append(p.patient_code)

    # Seed additional realistic queue entries across under_consultation / completed / waiting
    for idx, sample in enumerate(ADDITIONAL_QUEUE_SAMPLES, start=8):
        arrival_dt = now - timedelta(minutes=sample["minutes_ago"])
        p = Patient(
            patient_code=f"MNX-2026-{idx:04d}",
            display_name=sample["display_name"],
            age=sample["age"],
            sex=sample["sex"],
            is_synthetic=True,
        )
        db.add(p)
        db.flush()
        intake = PatientIntakeRecord(
            patient_id=p.id,
            chief_complaint=sample["chief_complaint"],
            detected_languages=detect_complaint_languages(sample["chief_complaint"]),
            symptom_duration_hours=sample["symptom_duration_hours"],
            systolic_bp=sample["systolic_bp"],
            diastolic_bp=sample["diastolic_bp"],
            pulse_rate=sample["pulse_rate"],
            temperature=sample["temperature"],
            temperature_unit=sample["temperature_unit"],
            spo2=sample["spo2"],
            known_conditions=sample["known_conditions"],
            current_medications=sample["current_medications"],
            additional_observations="Vitals documented at OPD triage counter",
            is_demo_scenario=False,
        )
        db.add(intake)
        db.flush()

        result = run_triage_inference(sample)
        assessment, queue_entry = persist_triage_assessment(
            db,
            patient=p,
            intake_record=intake,
            result=result,
            actor_username="nurse.anita",
            actor_role="nurse",
            arrival_time=arrival_dt,
        )
        assessment.is_preliminary = False
        queue_entry.confirmed_priority = sample["confirmed_priority"]
        queue_entry.confirmed_department = sample["confirmed_department"]
        queue_entry.status = sample["status"]
        queue_entry.review_confirmed_at = arrival_dt + timedelta(minutes=3)
        if sample["status"] in ("under_consultation", "completed"):
            queue_entry.consultation_started_at = arrival_dt + timedelta(minutes=14)
        if sample["status"] == "completed":
            queue_entry.completed_at = arrival_dt + timedelta(minutes=26)

        db.add(
            ClinicalReview(
                assessment_id=assessment.id,
                patient_id=p.id,
                reviewer_username="dr.ravi" if sample["status"] == "completed" else "nurse.anita",
                reviewer_role="doctor" if sample["status"] == "completed" else "nurse",
                action="confirmed",
                confirmed_triage_level=sample["confirmed_priority"],
                confirmed_department=sample["confirmed_department"],
                notes="Confirmed in OPD queue workflow",
            )
        )
        created_codes.append(p.patient_code)

    db.commit()
    return {"seeded_patients": len(created_codes), "patient_codes": created_codes}


def reset_all_demo_data(db: Session, preserve_evaluations: bool = False) -> Dict[str, Any]:
    """Wipe transactional patient/queue/alert records and re-seed clean demo state. AuditLog is append-only and never deleted."""
    db.query(EscalationAlert).delete()
    db.query(ClinicalReview).delete()
    db.query(QueueEntry).delete()
    db.query(TriageAssessment).delete()
    db.query(PatientIntakeRecord).delete()
    db.query(Patient).delete()
    if not preserve_evaluations:
        db.query(ModelEvaluationResult).delete()
    db.commit()
    ensure_base_records(db)
    return seed_demo_patients(db)
