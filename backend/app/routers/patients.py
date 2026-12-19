"""Patient registration, listing, and detailed clinical intake history endpoints."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.auth import require_roles
from backend.app.clinical_flags import build_patient_condition_summary, priority_sort_tuple
from backend.app.database import get_db
from backend.app.models import (
    AuditLog,
    ClinicalReview,
    EscalationAlert,
    Patient,
    PatientIntakeRecord,
    QueueEntry,
    TriageAssessment,
    UserAccount,
)
from backend.app.schemas import PatientCreateRequest
from backend.app.triage_service import next_patient_code, persist_triage_assessment, run_triage_inference
from ml.text_features import detect_complaint_languages

router = APIRouter(prefix="/api/patients", tags=["Patients"])


def _serialize_patient_summary(p: Patient, db: Session) -> dict:
    latest_intake = (
        db.query(PatientIntakeRecord)
        .filter(PatientIntakeRecord.patient_id == p.id)
        .order_by(desc(PatientIntakeRecord.id))
        .first()
    )
    latest_assessment = (
        db.query(TriageAssessment)
        .filter(TriageAssessment.patient_id == p.id)
        .order_by(desc(TriageAssessment.id))
        .first()
    )
    latest_queue = (
        db.query(QueueEntry)
        .filter(QueueEntry.patient_id == p.id)
        .order_by(desc(QueueEntry.id))
        .first()
    )
    cond_summary = build_patient_condition_summary(
        age=p.age,
        intake=latest_intake,
        assessment=latest_assessment,
    )
    eff_priority = (
        latest_queue.confirmed_priority
        if (latest_queue and latest_queue.confirmed_priority is not None)
        else (latest_assessment.preliminary_triage_level if latest_assessment else None)
    )
    return {
        "id": p.id,
        "patient_code": p.patient_code,
        "display_name": p.display_name,
        "age": p.age,
        "sex": p.sex,
        "is_synthetic": p.is_synthetic,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "effective_priority": eff_priority,
        "latest_complaint": latest_intake.chief_complaint if latest_intake else None,
        "detected_languages": latest_intake.detected_languages if latest_intake else [],
        "condition_badges": cond_summary["condition_badges"],
        "vitals_summary": cond_summary["vitals_summary"],
        "is_demo_scenario": latest_intake.is_demo_scenario if latest_intake else False,
        "demo_scenario_key": latest_intake.demo_scenario_key if latest_intake else None,
        "latest_assessment": _serialize_assessment(latest_assessment) if latest_assessment else None,
        "queue_entry": _serialize_queue(latest_queue) if latest_queue else None,
    }


def _serialize_assessment(a: TriageAssessment) -> dict:
    return {
        "id": a.id,
        "patient_id": a.patient_id,
        "intake_record_id": a.intake_record_id,
        "preliminary_triage_level": a.preliminary_triage_level,
        "recommended_department": a.recommended_department,
        "ml_triage_level": a.ml_triage_level,
        "ml_recommended_department": a.ml_recommended_department,
        "calibrated_confidence": a.calibrated_confidence,
        "probability_distribution": a.probability_distribution,
        "detected_red_flags": a.detected_red_flags,
        "reasons": a.reasons,
        "missing_fields": a.missing_fields,
        "invalid_fields": a.invalid_fields,
        "escalation_triggered": a.escalation_triggered,
        "triggered_rule_id": a.triggered_rule_id,
        "triggered_rule_name": a.triggered_rule_name,
        "abstained": a.abstained,
        "abstention_reason": a.abstention_reason,
        "requires_immediate_review": a.requires_immediate_review,
        "processing_time_ms": a.processing_time_ms,
        "model_version": a.model_version,
        "model_mode": a.model_mode,
        "rule_version": a.rule_version,
        "rule_source": a.rule_source,
        "is_preliminary": a.is_preliminary,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _serialize_queue(q: QueueEntry) -> dict:
    return {
        "id": q.id,
        "token_number": q.token_number,
        "confirmed_priority": q.confirmed_priority,
        "preliminary_priority": q.preliminary_priority,
        "recommended_department": q.recommended_department,
        "confirmed_department": q.confirmed_department,
        "status": q.status,
        "arrival_time": q.arrival_time.isoformat() if q.arrival_time else None,
        "review_confirmed_at": q.review_confirmed_at.isoformat() if q.review_confirmed_at else None,
        "consultation_started_at": q.consultation_started_at.isoformat() if q.consultation_started_at else None,
        "completed_at": q.completed_at.isoformat() if q.completed_at else None,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: PatientCreateRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor"])),
):
    code = payload.patient_code.strip() if payload.patient_code else next_patient_code(db)
    if db.query(Patient).filter(Patient.patient_code == code).first():
        raise HTTPException(status_code=409, detail=f"Patient code '{code}' already exists.")

    patient = Patient(
        patient_code=code,
        display_name=payload.display_name,
        age=payload.age,
        sex=payload.sex,
        is_synthetic=True,
    )
    db.add(patient)
    db.flush()

    intake = PatientIntakeRecord(
        patient_id=patient.id,
        chief_complaint=payload.chief_complaint,
        detected_languages=detect_complaint_languages(payload.chief_complaint),
        symptom_duration_hours=payload.symptom_duration_hours,
        systolic_bp=payload.systolic_bp,
        diastolic_bp=payload.diastolic_bp,
        pulse_rate=payload.pulse_rate,
        temperature=payload.temperature,
        temperature_unit=(payload.temperature_unit or "").strip(),
        spo2=payload.spo2,
        known_conditions=payload.known_conditions,
        current_medications=payload.current_medications,
        additional_observations=payload.additional_observations,
        is_demo_scenario=payload.is_demo_scenario,
        demo_scenario_key=payload.demo_scenario_key,
    )
    db.add(intake)
    db.flush()

    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="patient_registered",
            entity_type="patient",
            entity_id=str(patient.id),
            after_state={"patient_code": patient.patient_code, "display_name": patient.display_name},
            details=f"Registered synthetic patient {patient.patient_code} with intake #{intake.id}.",
        )
    )

    confirmed_visuals = [
        vf.sign
        for vf in (payload.confirmed_visual_findings or [])
        if vf.confirmed
    ]
    if confirmed_visuals:
        db.add(
            AuditLog(
                actor_username=user.username,
                actor_role=user.role,
                action="visual_findings_confirmed",
                entity_type="patient",
                entity_id=str(patient.id),
                after_state={"patient_code": patient.patient_code, "confirmed_signs": confirmed_visuals},
                details=(
                    f"Clinician {user.username} confirmed {len(confirmed_visuals)} visual observation(s) "
                    f"for {patient.patient_code}: {', '.join(confirmed_visuals)}. No images stored."
                ),
            )
        )

    assessment_obj = None
    queue_obj = None
    triage_output = None
    if payload.run_triage_immediately:
        triage_output = run_triage_inference(payload.model_dump())
        assessment_obj, queue_obj = persist_triage_assessment(
            db,
            patient=patient,
            intake_record=intake,
            result=triage_output,
            actor_username=user.username,
            actor_role=user.role,
        )

    db.commit()
    db.refresh(patient)

    return {
        "patient": _serialize_patient_summary(patient, db),
        "intake_record_id": intake.id,
        "assessment": _serialize_assessment(assessment_obj) if assessment_obj else None,
        "triage_detail": triage_output,
        "queue_entry": _serialize_queue(queue_obj) if queue_obj else None,
    }


@router.get("")
def list_patients(
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    patients = db.query(Patient).order_by(desc(Patient.id)).all()
    items = [_serialize_patient_summary(p, db) for p in patients]
    if search:
        s = search.strip().lower()
        items = [
            it
            for it in items
            if s in it["patient_code"].lower()
            or s in it["display_name"].lower()
            or s in (it["latest_complaint"] or "").lower()
        ]

    # View patients in priority order (P1 -> P5, urgent escalations/abstentions first)
    def _patient_sort(it: dict):
        q = it.get("queue_entry") or {}
        a = it.get("latest_assessment") or {}
        return priority_sort_tuple(
            status=q.get("status") or "awaiting_review",
            confirmed_priority=q.get("confirmed_priority"),
            preliminary_priority=a.get("preliminary_triage_level"),
            requires_immediate_review=bool(a.get("requires_immediate_review")),
            abstained=bool(a.get("abstained")),
            arrival_iso_or_ts=q.get("arrival_time") or it.get("created_at") or "",
        )

    items.sort(key=_patient_sort)
    items = items[:limit]
    return {"items": items, "total": len(items)}


@router.get("/{patient_id}")
def get_patient_detail(
    patient_id: int,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient #{patient_id} not found.")

    intakes = (
        db.query(PatientIntakeRecord)
        .filter(PatientIntakeRecord.patient_id == patient.id)
        .order_by(desc(PatientIntakeRecord.id))
        .all()
    )
    assessments = (
        db.query(TriageAssessment)
        .filter(TriageAssessment.patient_id == patient.id)
        .order_by(desc(TriageAssessment.id))
        .all()
    )
    reviews = (
        db.query(ClinicalReview)
        .filter(ClinicalReview.patient_id == patient.id)
        .order_by(desc(ClinicalReview.id))
        .all()
    )
    alerts = (
        db.query(EscalationAlert)
        .filter(EscalationAlert.patient_id == patient.id)
        .order_by(desc(EscalationAlert.id))
        .all()
    )
    audit_logs = (
        db.query(AuditLog)
        .filter(
            (AuditLog.entity_type == "patient") & (AuditLog.entity_id == str(patient.id))
            | (AuditLog.entity_type == "triage_assessment")
            & (AuditLog.entity_id.in_([str(a.id) for a in assessments]))
        )
        .order_by(desc(AuditLog.id))
        .all()
    )
    queue_entries = (
        db.query(QueueEntry)
        .filter(QueueEntry.patient_id == patient.id)
        .order_by(desc(QueueEntry.id))
        .all()
    )

    cond_summary = build_patient_condition_summary(
        age=patient.age,
        intake=intakes[0] if intakes else None,
        assessment=assessments[0] if assessments else None,
    )

    return {
        "patient": {
            "id": patient.id,
            "patient_code": patient.patient_code,
            "display_name": patient.display_name,
            "age": patient.age,
            "sex": patient.sex,
            "is_synthetic": patient.is_synthetic,
            "created_at": patient.created_at.isoformat() if patient.created_at else None,
        },
        "condition_badges": cond_summary["condition_badges"],
        "vitals_summary": cond_summary["vitals_summary"],
        "intake_records": [
            {
                "id": r.id,
                "chief_complaint": r.chief_complaint,
                "detected_languages": r.detected_languages,
                "symptom_duration_hours": r.symptom_duration_hours,
                "systolic_bp": r.systolic_bp,
                "diastolic_bp": r.diastolic_bp,
                "pulse_rate": r.pulse_rate,
                "temperature": r.temperature,
                "temperature_unit": r.temperature_unit,
                "spo2": r.spo2,
                "known_conditions": r.known_conditions,
                "current_medications": r.current_medications,
                "additional_observations": r.additional_observations,
                "is_demo_scenario": r.is_demo_scenario,
                "demo_scenario_key": r.demo_scenario_key,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in intakes
        ],
        "assessments": [_serialize_assessment(a) for a in assessments],
        "reviews": [
            {
                "id": rv.id,
                "assessment_id": rv.assessment_id,
                "reviewer_username": rv.reviewer_username,
                "reviewer_role": rv.reviewer_role,
                "action": rv.action,
                "confirmed_triage_level": rv.confirmed_triage_level,
                "confirmed_department": rv.confirmed_department,
                "override_reason": rv.override_reason,
                "notes": rv.notes,
                "created_at": rv.created_at.isoformat() if rv.created_at else None,
            }
            for rv in reviews
        ],
        "queue_entries": [_serialize_queue(q) for q in queue_entries],
        "alerts": [
            {
                "id": al.id,
                "alert_type": al.alert_type,
                "severity": al.severity,
                "message": al.message,
                "acknowledged": al.acknowledged,
                "acknowledged_by": al.acknowledged_by,
                "created_at": al.created_at.isoformat() if al.created_at else None,
            }
            for al in alerts
        ],
        "history": [
            {
                "id": lg.id,
                "actor_username": lg.actor_username,
                "actor_role": lg.actor_role,
                "action": lg.action,
                "details": lg.details,
                "before_state": lg.before_state,
                "after_state": lg.after_state,
                "created_at": lg.created_at.isoformat() if lg.created_at else None,
            }
            for lg in audit_logs
        ],
    }
