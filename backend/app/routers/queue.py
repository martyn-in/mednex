"""Smart OPD queue ordering, status lifecycle, and unacknowledged urgent alert management."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.auth import assert_patient_scope_authorized, get_optional_user, is_doctor_authorized_for_department, require_roles
from backend.app.database import get_db
from backend.app.models import (
    AuditLog,
    EscalationAlert,
    Patient,
    PatientIntakeRecord,
    QueueEntry,
    TriageAssessment,
    UserAccount,
)
from backend.app.schemas import AlertAcknowledgeRequest, QueueStatusUpdateRequest

router = APIRouter(prefix="/api", tags=["Queue & Alerts"])


@router.get("/queue")
def get_queue(
    department: Optional[str] = Query(default=None),
    priority: Optional[int] = Query(default=None, ge=1, le=5),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: Optional[UserAccount] = Depends(get_optional_user),
):
    is_authenticated = user is not None
    now = datetime.now(timezone.utc)
    entries = db.query(QueueEntry).all()

    items = []
    for q in entries:
        patient = db.query(Patient).filter(Patient.id == q.patient_id).first()
        if user and user.is_demo_account and patient and not patient.is_synthetic:
            continue

        assessment = (
            db.query(TriageAssessment).filter(TriageAssessment.id == q.assessment_id).first()
            if q.assessment_id is not None
            else None
        )
        intake = (
            db.query(PatientIntakeRecord)
            .filter(PatientIntakeRecord.id == assessment.intake_record_id)
            .first()
            if assessment
            else (
                db.query(PatientIntakeRecord)
                .filter(PatientIntakeRecord.patient_id == q.patient_id)
                .order_by(desc(PatientIntakeRecord.id))
                .first()
            )
        )
        unack_alerts = (
            db.query(EscalationAlert)
            .filter(EscalationAlert.assessment_id == q.assessment_id, EscalationAlert.acknowledged == False)
            .all()
            if q.assessment_id is not None
            else []
        )

        eff_dept = q.confirmed_department or q.recommended_department
        eff_prio = q.confirmed_priority

        if user and user.role == "doctor" and not is_doctor_authorized_for_department(user, eff_dept):
            continue

        if department and department != "All" and eff_dept != department:
            continue
        if priority is not None and (eff_prio != priority and q.preliminary_priority != priority):
            continue
        if status and status != "All" and q.status != status:
            continue

        can_view_clinical = is_authenticated and user.role in ("nurse", "doctor")

        arr_dt = q.arrival_time
        if arr_dt.tzinfo is None:
            arr_dt = arr_dt.replace(tzinfo=timezone.utc)
        end_ref = q.consultation_started_at or q.completed_at or now
        if end_ref.tzinfo is None:
            end_ref = end_ref.replace(tzinfo=timezone.utc)
        wait_minutes = max(0.0, round((end_ref - arr_dt).total_seconds() / 60.0, 1))

        row = {
            "id": q.id,
            "patient_id": q.patient_id,
            "patient_code": patient.patient_code if (is_authenticated and patient) else "PROTECTED",
            "display_name": patient.display_name if (is_authenticated and patient) else f"Token {q.token_number}",
            "age": patient.age if (is_authenticated and patient) else None,
            "sex": patient.sex if (is_authenticated and patient) else "unknown",
            "token_number": q.token_number,
            "assessment_id": q.assessment_id,
            "confirmed_priority": q.confirmed_priority,
            "preliminary_priority": q.preliminary_priority if can_view_clinical else None,
            "recommended_department": q.recommended_department,
            "confirmed_department": q.confirmed_department,
            "effective_department": eff_dept,
            "status": q.status,
            "chief_complaint": (
                intake.chief_complaint
                if (can_view_clinical and intake)
                else ("Intake recorded — awaiting clinical triage" if is_authenticated else "Sign in required to view clinical details")
            ),
            "detected_languages": intake.detected_languages if (can_view_clinical and intake) else [],
            "arrival_time": arr_dt.isoformat(),
            "waiting_minutes": wait_minutes,
            "escalation_triggered": assessment.escalation_triggered if assessment else False,
            "triggered_rule_id": assessment.triggered_rule_id if (can_view_clinical and assessment) else None,
            "abstained": assessment.abstained if assessment else False,
            "abstention_reason": assessment.abstention_reason if (can_view_clinical and assessment) else None,
            "requires_immediate_review": assessment.requires_immediate_review if assessment else False,
            "is_preliminary": assessment.is_preliminary if assessment else True,
            "calibrated_confidence": assessment.calibrated_confidence if (can_view_clinical and assessment) else None,
            "detected_red_flags": assessment.detected_red_flags if (can_view_clinical and assessment) else [],
            "missing_fields": assessment.missing_fields if (can_view_clinical and assessment) else [],
            "invalid_fields": assessment.invalid_fields if (can_view_clinical and assessment) else [],
            "reasons": assessment.reasons if (can_view_clinical and assessment) else [],
            "unacknowledged_alerts": [
                {
                    "id": al.id,
                    "alert_type": al.alert_type,
                    "severity": al.severity,
                    "message": al.message if can_view_clinical else "Urgent clinical review alert active",
                    "rule_id": al.rule_id if can_view_clinical else None,
                }
                for al in unack_alerts
            ],
        }

        if search:
            s = search.strip().lower()
            haystack = f"{row['token_number']} {row['patient_code']} {row['display_name']} {row['chief_complaint']} {eff_dept}".lower()
            if s not in haystack:
                continue

        items.append(row)

    # Ordering rule:
    # 1. Active queue entries ordered strictly by confirmed_priority (unconfirmed items clearly grouped for review)
    # 2. Arrival order preserved cleanly within equivalent priority groups
    # 3. Completed/referred placed after active items
    status_bucket = {
        "referred_emergency": 0,
        "awaiting_triage": 1,
        "awaiting_review": 2,
        "waiting": 3,
        "under_consultation": 4,
        "completed": 5,
    }

    def sort_key(item: dict):
        st = item["status"]
        # Confirmed priority always dictates ordering in waiting queue; awaiting_review sorts by urgency hint (preliminary or 0 if abstained/escalated)
        if item["confirmed_priority"] is not None:
            prio_key = item["confirmed_priority"]
        else:
            prio_key = 0 if item["requires_immediate_review"] else (item["preliminary_priority"] or 3)
        return (status_bucket.get(st, 9), prio_key, item["arrival_time"])

    items.sort(key=sort_key)

    active_alerts = [
        al
        for al in db.query(EscalationAlert)
        .filter(EscalationAlert.acknowledged == False)
        .order_by(desc(EscalationAlert.id))
        .all()
        if not (user and user.is_demo_account and (p := db.query(Patient).filter(Patient.id == al.patient_id).first()) and not p.is_synthetic)
    ]
    if user and user.role == "doctor":
        scoped_alerts = []
        for al in active_alerts:
            qe = db.query(QueueEntry).filter(QueueEntry.assessment_id == al.assessment_id).first()
            eff_dept = (qe.confirmed_department or qe.recommended_department) if qe else None
            if is_doctor_authorized_for_department(user, eff_dept):
                scoped_alerts.append(al)
        active_alerts = scoped_alerts

    return {
        "items": items,
        "total": len(items),
        "unacknowledged_alert_count": len(active_alerts),
        "unacknowledged_alerts": [
            {
                "id": al.id,
                "patient_id": al.patient_id if is_authenticated else None,
                "assessment_id": al.assessment_id if is_authenticated else None,
                "rule_id": al.rule_id if is_authenticated else None,
                "alert_type": al.alert_type,
                "severity": al.severity,
                "message": al.message if is_authenticated else "Urgent clinical alert pending (sign in required)",
                "created_at": al.created_at.isoformat() if al.created_at else None,
            }
            for al in active_alerts
        ],
    }


@router.patch("/queue/{queue_id}/status")
def update_queue_status(
    queue_id: int,
    payload: QueueStatusUpdateRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor"])),
):
    q = db.query(QueueEntry).filter(QueueEntry.id == queue_id).first()
    if not q:
        raise HTTPException(status_code=404, detail=f"Queue entry #{queue_id} not found.")

    patient = db.query(Patient).filter(Patient.id == q.patient_id).first()
    eff_dept = q.confirmed_department or q.recommended_department
    assert_patient_scope_authorized(user, bool(patient.is_synthetic) if patient else True, eff_dept)

    if payload.status in ("under_consultation", "completed") and user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Only an authorized Doctor in the assigned department can start or complete consultations.",
        )

    if payload.status in ("waiting", "under_consultation", "completed") and q.confirmed_priority is None:
        raise HTTPException(
            status_code=422,
            detail="Clinician review confirmation is required before advancing an unconfirmed assessment into active consultation queue.",
        )

    before_status = q.status
    now = datetime.now(timezone.utc)
    q.status = payload.status
    if payload.status == "under_consultation" and q.consultation_started_at is None:
        q.consultation_started_at = now
    elif payload.status == "completed":
        if q.consultation_started_at is None:
            q.consultation_started_at = now
        q.completed_at = now

    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="queue_status_updated",
            entity_type="queue_entry",
            entity_id=str(q.id),
            before_state={"status": before_status},
            after_state={"status": q.status},
            details=payload.notes or f"Token {q.token_number} moved {before_status} -> {q.status}.",
        )
    )
    db.commit()
    return {
        "id": q.id,
        "token_number": q.token_number,
        "status": q.status,
        "confirmed_priority": q.confirmed_priority,
        "confirmed_department": q.confirmed_department,
    }


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    payload: AlertAcknowledgeRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor"])),
):
    al = db.query(EscalationAlert).filter(EscalationAlert.id == alert_id).first()
    if not al:
        raise HTTPException(status_code=404, detail=f"Escalation alert #{alert_id} not found.")
    patient = db.query(Patient).filter(Patient.id == al.patient_id).first()
    qe = db.query(QueueEntry).filter(QueueEntry.assessment_id == al.assessment_id).first()
    eff_dept = (qe.confirmed_department or qe.recommended_department) if qe else None
    assert_patient_scope_authorized(user, bool(patient.is_synthetic) if patient else True, eff_dept)

    al.acknowledged = True
    al.acknowledged_by = user.username
    al.acknowledged_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="escalation_alert_acknowledged",
            entity_type="escalation_alert",
            entity_id=str(al.id),
            before_state={"acknowledged": False},
            after_state={"acknowledged": True, "acknowledged_by": user.username},
            details=payload.notes or f"Alert #{al.id} acknowledged by {user.full_name}.",
        )
    )
    db.commit()
    return {"id": al.id, "acknowledged": True, "acknowledged_by": al.acknowledged_by}
