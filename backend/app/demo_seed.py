"""Department configuration, RBAC staff seeding, and clean zero-mock database reset utilities."""

from __future__ import annotations

import os
import secrets
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from backend.app.auth import hash_password
from backend.app.config import settings
from backend.app.models import (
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

# No mock patients are pre-populated; all queues/metrics remain empty until real clinical intake occurs.
DEMO_SCENARIOS: List[Dict[str, Any]] = []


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
        "organization": "MedNex General Hospital (Demo Workspace)",
        "assigned_departments": [],
    },
    {
        "username": "demo.doctor",
        "staff_id": "MNX-DEMO-DOC",
        "email": "demo.doctor@mednex.demo",
        "full_name": "Dr. Siddharth Menon (Demo Physician)",
        "role": "doctor",
        "organization": "MedNex General Hospital (Demo Workspace)",
        "assigned_departments": ["Emergency Medicine", "Cardiology", "General Medicine"],
    },
    {
        "username": "demo.admin",
        "staff_id": "MNX-DEMO-ADM",
        "email": "demo.admin@mednex.demo",
        "full_name": "Kavya Subramanian (Demo Hospital Admin)",
        "role": "admin",
        "organization": "MedNex General Hospital (Demo Workspace)",
        "assigned_departments": [],
    },
    {
        "username": "demo.reception",
        "staff_id": "MNX-DEMO-REC",
        "email": "demo.reception@mednex.demo",
        "full_name": "Rohan Deshmukh (Demo Reception Staff)",
        "role": "reception",
        "organization": "MedNex General Hospital (Demo Workspace)",
        "assigned_departments": [],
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
    """Deprecated no-op: MedNex never pre-populates mock patient records."""
    return {"seeded_patients": 0, "patient_codes": []}


def reset_all_demo_data(db: Session, preserve_evaluations: bool = False) -> Dict[str, Any]:
    """Wipe synthetic/demo patient records cleanly back to zero mock data while keeping real records intact."""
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
    return {"cleared_patients": len(synth_ids), "seeded_patients": 0, "patient_codes": []}
