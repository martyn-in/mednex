"""AI-assisted triage assessment and clinician review/confirmation endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.auth import require_roles
from backend.app.database import get_db
from backend.app.models import (
    AuditLog,
    ClinicalReview,
    Department,
    EscalationAlert,
    Patient,
    PatientIntakeRecord,
    QueueEntry,
    TriageAssessment,
    UserAccount,
)
from backend.app.routers.patients import _serialize_assessment, _serialize_queue
from backend.app.schemas import ClinicalReviewRequest, TriageRequest
from backend.app.triage_service import next_patient_code, persist_triage_assessment, run_triage_inference
from ml.text_features import detect_complaint_languages

router = APIRouter(prefix="/api/triage", tags=["Triage"])


@router.post("")
def execute_triage(
    payload: TriageRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor"])),
):
    if payload.patient_id is not None:
        patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
        if not patient:
            raise HTTPException(status_code=404, detail=f"Patient #{payload.patient_id} not found.")
        if payload.intake_record_id is not None:
            intake = (
                db.query(PatientIntakeRecord)
                .filter(
                    PatientIntakeRecord.id == payload.intake_record_id,
                    PatientIntakeRecord.patient_id == patient.id,
                )
                .first()
            )
            if not intake:
                raise HTTPException(status_code=404, detail="Intake record not found for patient.")
        else:
            intake = (
                db.query(PatientIntakeRecord)
                .filter(PatientIntakeRecord.patient_id == patient.id)
                .order_by(desc(PatientIntakeRecord.id))
                .first()
            )
            if not intake:
                raise HTTPException(status_code=404, detail="No intake record exists for patient.")

        intake_dict = {
            "age": patient.age,
            "sex": patient.sex,
            "chief_complaint": intake.chief_complaint,
            "symptom_duration_hours": intake.symptom_duration_hours,
            "systolic_bp": intake.systolic_bp,
            "diastolic_bp": intake.diastolic_bp,
            "pulse_rate": intake.pulse_rate,
            "temperature": intake.temperature,
            "temperature_unit": intake.temperature_unit,
            "spo2": intake.spo2,
            "known_conditions": intake.known_conditions,
            "current_medications": intake.current_medications,
            "additional_observations": intake.additional_observations,
            "confirmed_visual_findings": [vf.model_dump() for vf in (payload.confirmed_visual_findings or [])],
        }
        result = run_triage_inference(intake_dict)

        if not payload.persist:
            return {"persisted": False, "triage_detail": result}

        # Avoid duplicate queue entry if already assessed & queued for same intake
        existing_q = (
            db.query(QueueEntry)
            .join(TriageAssessment, QueueEntry.assessment_id == TriageAssessment.id)
            .filter(TriageAssessment.intake_record_id == intake.id)
            .first()
        )
        if existing_q:
            existing_a = db.query(TriageAssessment).filter(TriageAssessment.id == existing_q.assessment_id).first()
            return {
                "persisted": True,
                "assessment": _serialize_assessment(existing_a),
                "queue_entry": _serialize_queue(existing_q),
                "triage_detail": result,
            }

        assessment, queue_entry = persist_triage_assessment(
            db,
            patient=patient,
            intake_record=intake,
            result=result,
            actor_username=user.username,
            actor_role=user.role,
        )
        db.commit()
        return {
            "persisted": True,
            "assessment": _serialize_assessment(assessment),
            "queue_entry": _serialize_queue(queue_entry),
            "triage_detail": result,
        }

    # Stateless preview or new quick intake
    if not payload.chief_complaint or not payload.chief_complaint.strip():
        raise HTTPException(status_code=422, detail="Either patient_id or chief_complaint must be provided.")

    intake_dict = payload.model_dump()
    result = run_triage_inference(intake_dict)
    if not payload.persist:
        return {"persisted": False, "triage_detail": result}

    patient = Patient(
        patient_code=next_patient_code(db),
        display_name=payload.display_name or "Walk-in Outpatient",
        age=payload.age,
        sex=payload.sex,
        is_synthetic=True,
    )
    db.add(patient)
    db.flush()
    intake = PatientIntakeRecord(
        patient_id=patient.id,
        chief_complaint=payload.chief_complaint.strip(),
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
    )
    db.add(intake)
    db.flush()
    assessment, queue_entry = persist_triage_assessment(
        db,
        patient=patient,
        intake_record=intake,
        result=result,
        actor_username=user.username,
        actor_role=user.role,
    )
    db.commit()
    return {
        "persisted": True,
        "patient_id": patient.id,
        "patient_code": patient.patient_code,
        "assessment": _serialize_assessment(assessment),
        "queue_entry": _serialize_queue(queue_entry),
        "triage_detail": result,
    }


@router.post("/{assessment_id}/review")
def review_triage_assessment(
    assessment_id: int,
    payload: ClinicalReviewRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor"])),
):
    assessment = db.query(TriageAssessment).filter(TriageAssessment.id == assessment_id).first()
    if not assessment:
        raise HTTPException(status_code=404, detail=f"Triage assessment #{assessment_id} not found.")

    dept = db.query(Department).filter(Department.name == payload.confirmed_department).first()
    if not dept:
        raise HTTPException(status_code=422, detail=f"Unknown department '{payload.confirmed_department}'.")

    queue_entry = db.query(QueueEntry).filter(QueueEntry.assessment_id == assessment.id).first()
    if queue_entry and queue_entry.status in ("under_consultation", "completed"):
        raise HTTPException(
            status_code=422,
            detail=(
                "Triage assessment cannot be edited once the patient is in consultation or completed."
            ),
        )
    now = datetime.now(timezone.utc)

    prior_dept = (
        (queue_entry.confirmed_department or queue_entry.recommended_department)
        if queue_entry
        else assessment.recommended_department
    )
    dept_changed = bool(queue_entry and prior_dept and payload.confirmed_department != prior_dept)
    reason_clean = (payload.override_reason or "").strip()

    if dept_changed and len(reason_clean) < 3:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Explanation is required when changing a queued patient's department "
                f"({prior_dept} -> {payload.confirmed_department})."
            ),
        )
    if payload.action == "corrected" and not reason_clean:
        raise HTTPException(status_code=422, detail="Override reason is required when correcting a suggested priority.")

    before_state = {
        "preliminary_triage_level": assessment.preliminary_triage_level,
        "recommended_department": assessment.recommended_department,
        "confirmed_priority": queue_entry.confirmed_priority if queue_entry else None,
        "confirmed_department": queue_entry.confirmed_department if queue_entry else None,
        "queue_status": queue_entry.status if queue_entry else None,
    }

    review = ClinicalReview(
        assessment_id=assessment.id,
        patient_id=assessment.patient_id,
        reviewer_username=user.username,
        reviewer_role=user.role,
        action=payload.action,
        confirmed_triage_level=payload.confirmed_triage_level,
        confirmed_department=payload.confirmed_department,
        override_reason=payload.override_reason,
        notes=payload.notes,
    )
    db.add(review)
    assessment.is_preliminary = False

    if queue_entry:
        queue_entry.confirmed_priority = payload.confirmed_triage_level
        queue_entry.confirmed_department = payload.confirmed_department
        queue_entry.review_confirmed_at = now
        if payload.action == "referred_immediate":
            queue_entry.status = "referred_emergency"
        elif queue_entry.status == "awaiting_review":
            queue_entry.status = "waiting"

    if payload.action == "referred_immediate":
        db.add(
            EscalationAlert(
                patient_id=assessment.patient_id,
                assessment_id=assessment.id,
                rule_id=assessment.triggered_rule_id,
                alert_type="immediate_referral",
                severity="critical",
                message=(
                    f"Immediate clinical review referral issued by {user.full_name} "
                    f"(P{payload.confirmed_triage_level} -> {payload.confirmed_department})."
                ),
            )
        )

    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action=f"clinical_review_{payload.action}",
            entity_type="queue_entry" if queue_entry else "triage_assessment",
            entity_id=str(queue_entry.id if queue_entry else assessment.id),
            before_state=before_state,
            after_state={
                "confirmed_priority": payload.confirmed_triage_level,
                "confirmed_department": payload.confirmed_department,
                "queue_status": queue_entry.status if queue_entry else None,
                "department_reassigned": dept_changed,
            },
            details=(
                f"Department changed {prior_dept} -> {payload.confirmed_department}: {reason_clean}"
                if dept_changed
                else (reason_clean or payload.notes or f"Clinician action: {payload.action}")
            ),
        )
    )
    db.commit()

    return {
        "review_id": review.id,
        "assessment": _serialize_assessment(assessment),
        "queue_entry": _serialize_queue(queue_entry) if queue_entry else None,
    }
