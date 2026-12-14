"""Seed departments, RBAC demo accounts, and the 7 judge-friendly synthetic demonstration scenarios."""

from __future__ import annotations

import os
import secrets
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
from backend.app.triage_service import next_patient_code, persist_triage_assessment, run_triage_inference
from ml.text_features import detect_complaint_languages


DEFAULT_DEPARTMENT_CONFIGS: List[Dict[str, Any]] = [
    {"name": "General Medicine", "code": "GEN", "active_doctors": 4, "avg_consult_minutes": 10.0, "description": "Primary adult OPD medicine & febrile illness clinic"},
    {"name": "Emergency Medicine", "code": "EMG", "active_doctors": 3, "avg_consult_minutes": 14.0, "description": "Immediate stabilization & resuscitation bay"},
    {"name": "Cardiology", "code": "CAR", "active_doctors": 2, "avg_consult_minutes": 15.0, "description": "Acute chest pain, ECG triage & cardiac clinic"},
    {"name": "Orthopedics", "code": "ORT", "active_doctors": 2, "avg_consult_minutes": 12.0, "description": "Fractures, sprains, trauma & musculoskeletal OPD"},
    {"name": "Neurology", "code": "NEU", "active_doctors": 2, "avg_consult_minutes": 16.0, "description": "Acute neuro deficits, seizures & headache clinic"},
    {"name": "Pediatrics", "code": "PED", "active_doctors": 3, "avg_consult_minutes": 11.0, "description": "Neonatal, infant & child acute care OPD"},
    {"name": "Pulmonology", "code": "PUL", "active_doctors": 2, "avg_consult_minutes": 13.0, "description": "Dyspnea, asthma, COPD & respiratory infections"},
    {"name": "ENT", "code": "ENT", "active_doctors": 2, "avg_consult_minutes": 9.0, "description": "Ear, nose, throat & airway foreign-body clinic"},
]

def _get_bootstrap_accounts() -> List[Dict[str, Any]]:
    """Load staff accounts only from explicit environment variables (never hardcoded passwords)."""
    all_dept_names = [d["name"] for d in DEFAULT_DEPARTMENT_CONFIGS]
    candidates = [
        {
            "username": "nurse.anita",
            "staff_id": "MNX-NUR-101",
            "email": "anita.nurse@mednex.org",
            "full_name": "Anita Sharma (Triage Nurse)",
            "role": "nurse",
            "assigned_departments": [],
            "password": os.getenv("MEDNEX_NURSE_PASSWORD", ""),
        },
        {
            "username": "dr.ravi",
            "staff_id": "MNX-DOC-201",
            "email": "ravi.kumar@mednex.org",
            "full_name": "Dr. Ravi Kumar (OPD Physician)",
            "role": "doctor",
            "assigned_departments": all_dept_names,
            "password": os.getenv("MEDNEX_DOCTOR_PASSWORD", ""),
        },
        {
            "username": "admin.ops",
            "staff_id": "MNX-ADM-001",
            "email": "admin.ops@mednex.org",
            "full_name": "Hospital Operations Admin",
            "role": "admin",
            "assigned_departments": [],
            "password": os.getenv("MEDNEX_ADMIN_PASSWORD", ""),
        },
        {
            "username": "rec.frontdesk",
            "staff_id": "MNX-REC-301",
            "email": "reception@mednex.org",
            "full_name": "Front Desk Reception",
            "role": "reception",
            "assigned_departments": [],
            "password": os.getenv("MEDNEX_RECEPTION_PASSWORD", ""),
        },
    ]
    return [c for c in candidates if str(c["password"]).strip()]


DEMO_ACCOUNT_PROFILES: List[Dict[str, Any]] = [
    {
        "username": "demo.nurse",
        "staff_id": "MNX-DEMO-NUR",
        "email": "demo.nurse@mednex.demo",
        "full_name": "Priya Nair (Demo Triage Nurse)",
        "role": "nurse",
        "organization": "MedNex General Hospital (Synthetic Demo)",
        "assigned_departments": [],
    },
    {
        "username": "demo.doctor",
        "staff_id": "MNX-DEMO-DOC",
        "email": "demo.doctor@mednex.demo",
        "full_name": "Dr. Siddharth Menon (Demo Physician)",
        "role": "doctor",
        "organization": "MedNex General Hospital (Synthetic Demo)",
        "assigned_departments": ["Emergency Medicine", "Cardiology", "General Medicine"],
    },
    {
        "username": "demo.admin",
        "staff_id": "MNX-DEMO-ADM",
        "email": "demo.admin@mednex.demo",
        "full_name": "Kavya Subramanian (Demo Hospital Admin)",
        "role": "admin",
        "organization": "MedNex General Hospital (Synthetic Demo)",
        "assigned_departments": [],
    },
    {
        "username": "demo.reception",
        "staff_id": "MNX-DEMO-REC",
        "email": "demo.reception@mednex.demo",
        "full_name": "Rohan Deshmukh (Demo Reception Staff)",
        "role": "reception",
        "organization": "MedNex General Hospital (Synthetic Demo)",
        "assigned_departments": [],
    },
]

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
        "confirmed_department": "Neurology",
        "minutes_ago": 17,
    },
]


def ensure_base_records(db: Session) -> None:
    """Seed departments, env-configured staff accounts, and isolated demo accounts idempotently."""
    for d in DEFAULT_DEPARTMENT_CONFIGS:
        if not db.query(Department).filter(Department.name == d["name"]).first():
            db.add(Department(**d))

    for acc in _get_bootstrap_accounts():
        existing = db.query(UserAccount).filter(UserAccount.username == acc["username"]).first()
        if not existing:
            db.add(
                UserAccount(
                    username=acc["username"],
                    staff_id=acc["staff_id"],
                    email=acc["email"],
                    full_name=acc["full_name"],
                    role=acc["role"],
                    organization="MedNex General Hospital",
                    assigned_departments=acc["assigned_departments"],
                    is_demo_account=False,
                    password_hash=hash_password(acc["password"]),
                    is_active=True,
                )
            )
        elif acc["role"] == "doctor" and not existing.assigned_departments:
            existing.assigned_departments = acc["assigned_departments"]

    if settings.ENABLE_DEMO_LOGIN:
        for d_acc in DEMO_ACCOUNT_PROFILES:
            if not db.query(UserAccount).filter(UserAccount.username == d_acc["username"]).first():
                db.add(
                    UserAccount(
                        username=d_acc["username"],
                        staff_id=d_acc["staff_id"],
                        email=d_acc["email"],
                        full_name=d_acc["full_name"],
                        role=d_acc["role"],
                        organization=d_acc["organization"],
                        assigned_departments=d_acc["assigned_departments"],
                        is_demo_account=True,
                        password_hash=hash_password(secrets.token_urlsafe(32)),
                        is_active=True,
                    )
                )
    db.commit()


def seed_demo_patients(db: Session) -> Dict[str, Any]:
    """Populate the 7 core judge demonstration scenarios plus realistic active OPD queue entries."""
    now = datetime.now(timezone.utc)
    created_codes: List[str] = []

    for idx, sc in enumerate(DEMO_SCENARIOS, start=1):
        arrival_dt = now - timedelta(minutes=sc["minutes_ago"])
        candidate_code = f"MNX-2026-{idx:04d}"
        if db.query(Patient).filter(Patient.patient_code == candidate_code).first():
            candidate_code = next_patient_code(db)
        p = Patient(
            patient_code=candidate_code,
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
        candidate_code = f"MNX-2026-{idx:04d}"
        if db.query(Patient).filter(Patient.patient_code == candidate_code).first():
            candidate_code = next_patient_code(db)
        p = Patient(
            patient_code=candidate_code,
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
    """Wipe synthetic demo patient records while isolating real hospital records (is_synthetic=False)."""
    synth_ids = [pid for (pid,) in db.query(Patient.id).filter(Patient.is_synthetic == True).all()]
    if synth_ids:
        db.query(EscalationAlert).filter(EscalationAlert.patient_id.in_(synth_ids)).delete(synchronize_session=False)
        db.query(ClinicalReview).filter(ClinicalReview.patient_id.in_(synth_ids)).delete(synchronize_session=False)
        db.query(QueueEntry).filter(QueueEntry.patient_id.in_(synth_ids)).delete(synchronize_session=False)
        db.query(TriageAssessment).filter(TriageAssessment.patient_id.in_(synth_ids)).delete(synchronize_session=False)
        db.query(PatientIntakeRecord).filter(PatientIntakeRecord.patient_id.in_(synth_ids)).delete(synchronize_session=False)
        db.query(Patient).filter(Patient.id.in_(synth_ids)).delete(synchronize_session=False)
    if not preserve_evaluations:
        db.query(ModelEvaluationResult).delete()
    db.commit()
    ensure_base_records(db)
    return seed_demo_patients(db)
