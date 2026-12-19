"""Smart OPD queue ordering, status lifecycle, and unacknowledged urgent alert management."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.auth import get_optional_user, require_roles
from backend.app.clinical_flags import (
    build_patient_condition_summary,
    compute_wait_sla,
    get_priority_target_minutes,
    priority_sort_tuple,
)
from backend.app.database import get_db
from backend.app.safety_engine import load_active_rules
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
from backend.app.schemas import AlertAcknowledgeRequest, QueueStatusUpdateRequest

router = APIRouter(prefix="/api", tags=["Queue & Alerts"])


@router.get("/queue")
def get_queue(
    department: Optional[str] = Query(default=None),
    priority: Optional[int] = Query(default=None, ge=1, le=5),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    breached_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: Optional[UserAccount] = Depends(get_optional_user),
):
    is_authenticated = user is not None
    now = datetime.now(timezone.utc)
    targets = get_priority_target_minutes(load_active_rules())
    entries = db.query(QueueEntry).all()

    items = []
    breached_count = 0
    for q in entries:
        patient = db.query(Patient).filter(Patient.id == q.patient_id).first()
        assessment = db.query(TriageAssessment).filter(TriageAssessment.id == q.assessment_id).first()
        intake = (
            db.query(PatientIntakeRecord)
            .filter(PatientIntakeRecord.id == assessment.intake_record_id)
            .first()
            if assessment
            else None
        )
        unack_alerts = (
            db.query(EscalationAlert)
            .filter(EscalationAlert.assessment_id == q.assessment_id, EscalationAlert.acknowledged == False)
            .all()
        )
        latest_review = (
            db.query(ClinicalReview)
            .filter(ClinicalReview.assessment_id == q.assessment_id)
            .order_by(desc(ClinicalReview.id))
            .first()
            if is_authenticated
            else None
        )

        eff_dept = q.confirmed_department or q.recommended_department
        eff_prio = q.confirmed_priority

        if department and department != "All" and eff_dept != department:
            continue
        if priority is not None and (eff_prio != priority and q.preliminary_priority != priority):
            continue
        if status and status != "All":
            if q.status != status:
                continue
        elif q.status == "completed":
            # Once consultation is completed, remove from active live queue by default
            continue

        arr_dt = q.arrival_time
        if arr_dt.tzinfo is None:
            arr_dt = arr_dt.replace(tzinfo=timezone.utc)
        end_ref = q.consultation_started_at or q.completed_at or now
        if end_ref.tzinfo is None:
            end_ref = end_ref.replace(tzinfo=timezone.utc)
        wait_minutes = max(0.0, round((end_ref - arr_dt).total_seconds() / 60.0, 1))
        sla = compute_wait_sla(
            status=q.status,
            confirmed_priority=q.confirmed_priority,
            preliminary_priority=q.preliminary_priority,
            requires_immediate_review=bool(assessment.requires_immediate_review) if assessment else False,
            abstained=bool(assessment.abstained) if assessment else False,
            waiting_minutes=wait_minutes,
            target_minutes_map=targets,
        )
        if sla["wait_breached"]:
            breached_count += 1
        if breached_only and not sla["wait_breached"]:
            continue

        cond_summary = (
            build_patient_condition_summary(
                age=patient.age if patient else None,
                intake=intake,
                assessment=assessment,
            )
            if is_authenticated
            else {"condition_badges": [], "vitals_summary": None}
        )

        row = {
            "id": q.id,
            "patient_id": q.patient_id if is_authenticated else None,
            "patient_code": patient.patient_code if (is_authenticated and patient) else "PROTECTED",
            "display_name": patient.display_name if (is_authenticated and patient) else f"Token {q.token_number}",
            "age": patient.age if (is_authenticated and patient) else None,
            "sex": patient.sex if (is_authenticated and patient) else "unknown",
            "token_number": q.token_number,
            "assessment_id": q.assessment_id if is_authenticated else None,
            "confirmed_priority": q.confirmed_priority,
            "preliminary_priority": q.preliminary_priority,
            "recommended_department": q.recommended_department,
            "confirmed_department": q.confirmed_department,
            "effective_department": eff_dept,
            "status": q.status,
            "chief_complaint": intake.chief_complaint if (is_authenticated and intake) else "Sign in required to view clinical details",
            "detected_languages": intake.detected_languages if (is_authenticated and intake) else [],
            "symptom_duration_hours": intake.symptom_duration_hours if (is_authenticated and intake) else None,
            "systolic_bp": intake.systolic_bp if (is_authenticated and intake) else None,
            "diastolic_bp": intake.diastolic_bp if (is_authenticated and intake) else None,
            "pulse_rate": intake.pulse_rate if (is_authenticated and intake) else None,
            "temperature": intake.temperature if (is_authenticated and intake) else None,
            "temperature_unit": intake.temperature_unit if (is_authenticated and intake) else None,
            "spo2": intake.spo2 if (is_authenticated and intake) else None,
            "known_conditions": intake.known_conditions if (is_authenticated and intake) else "",
            "current_medications": intake.current_medications if (is_authenticated and intake) else "",
            "additional_observations": intake.additional_observations if (is_authenticated and intake) else "",
            "latest_review": (
                {
                    "reviewer_username": latest_review.reviewer_username,
                    "reviewer_role": latest_review.reviewer_role,
                    "action": latest_review.action,
                    "confirmed_triage_level": latest_review.confirmed_triage_level,
                    "confirmed_department": latest_review.confirmed_department,
                    "override_reason": latest_review.override_reason,
                    "notes": latest_review.notes,
                    "created_at": latest_review.created_at.isoformat() if latest_review.created_at else None,
                }
                if latest_review
                else None
            ),
            "condition_badges": cond_summary["condition_badges"],
            "vitals_summary": cond_summary["vitals_summary"],
            "arrival_time": arr_dt.isoformat(),
            "waiting_minutes": wait_minutes,
            "target_review_minutes": sla["target_review_minutes"],
            "wait_breached": sla["wait_breached"],
            "wait_overdue_minutes": sla["wait_overdue_minutes"],
            "escalation_triggered": assessment.escalation_triggered if assessment else False,
            "triggered_rule_id": assessment.triggered_rule_id if (is_authenticated and assessment) else None,
            "abstained": assessment.abstained if assessment else False,
            "abstention_reason": assessment.abstention_reason if (is_authenticated and assessment) else None,
            "requires_immediate_review": assessment.requires_immediate_review if assessment else False,
            "is_preliminary": assessment.is_preliminary if assessment else True,
            "calibrated_confidence": assessment.calibrated_confidence if (is_authenticated and assessment) else None,
            "detected_red_flags": assessment.detected_red_flags if (is_authenticated and assessment) else [],
            "missing_fields": assessment.missing_fields if (is_authenticated and assessment) else [],
            "invalid_fields": assessment.invalid_fields if (is_authenticated and assessment) else [],
            "reasons": assessment.reasons if (is_authenticated and assessment) else [],
            "unacknowledged_alerts": [
                {
                    "id": al.id,
                    "alert_type": al.alert_type,
                    "severity": al.severity,
                    "message": al.message if is_authenticated else "Urgent clinical alert pending (sign in required)",
                    "rule_id": al.rule_id if is_authenticated else None,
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

    # Strict priority-first ordering: P1 -> P5 (urgent escalations/abstentions first), arrival order preserved inside ties
    def sort_key(item: dict):
        return priority_sort_tuple(
            status=item["status"],
            confirmed_priority=item["confirmed_priority"],
            preliminary_priority=item["preliminary_priority"],
            requires_immediate_review=bool(item["requires_immediate_review"]),
            abstained=bool(item["abstained"]),
            arrival_iso_or_ts=item["arrival_time"],
        )

    items.sort(key=sort_key)

    active_alerts = (
        db.query(EscalationAlert)
        .filter(EscalationAlert.acknowledged == False)
        .order_by(desc(EscalationAlert.id))
        .all()
    )

    return {
        "items": items,
        "total": len(items),
        "breached_count": breached_count,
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


@router.get("/queue/public-display")
def get_public_waiting_display(
    department: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """
    Strictly ZERO-PII read-only feed for the public waiting-room TV display (/display).
    Returns only token number, department, status, confirmed priority (never preliminary),
    wait duration, called timestamp, and SLA breach flag.
    """
    now = datetime.now(timezone.utc)
    targets = get_priority_target_minutes(load_active_rules())
    entries = db.query(QueueEntry).filter(QueueEntry.status != "completed").all()
    assessments = {a.id: a for a in db.query(TriageAssessment).all()}

    public_items = []
    departments_seen: set[str] = set()
    for q in entries:
        eff_dept = q.confirmed_department or q.recommended_department
        departments_seen.add(eff_dept)
        if department and department != "All" and eff_dept != department:
            continue

        arr_dt = q.arrival_time.replace(tzinfo=timezone.utc) if q.arrival_time.tzinfo is None else q.arrival_time
        end_ref = q.consultation_started_at or now
        if end_ref.tzinfo is None:
            end_ref = end_ref.replace(tzinfo=timezone.utc)
        wait_minutes = max(0.0, round((end_ref - arr_dt).total_seconds() / 60.0, 1))

        assessment = assessments.get(q.assessment_id)
        sla = compute_wait_sla(
            status=q.status,
            confirmed_priority=q.confirmed_priority,
            preliminary_priority=q.preliminary_priority,
            requires_immediate_review=bool(assessment.requires_immediate_review) if assessment else False,
            abstained=bool(assessment.abstained) if assessment else False,
            waiting_minutes=wait_minutes,
            target_minutes_map=targets,
        )
        called_iso = None
        if q.consultation_started_at is not None:
            cs = q.consultation_started_at
            if cs.tzinfo is None:
                cs = cs.replace(tzinfo=timezone.utc)
            called_iso = cs.isoformat()

        public_items.append({
            "token_number": q.token_number,
            "priority_level": q.confirmed_priority if q.status != "awaiting_review" else None,
            "department": eff_dept,
            "status": q.status,
            "waiting_minutes": wait_minutes,
            "called_at": called_iso,
            "wait_breached": sla["wait_breached"],
            "_sort_key": priority_sort_tuple(
                status=q.status,
                confirmed_priority=q.confirmed_priority,
                preliminary_priority=q.preliminary_priority,
                requires_immediate_review=bool(assessment.requires_immediate_review) if assessment else False,
                abstained=bool(assessment.abstained) if assessment else False,
                arrival_iso_or_ts=arr_dt.isoformat(),
            ),
        })

    public_items.sort(key=lambda x: x["_sort_key"])
    for it in public_items:
        it.pop("_sort_key", None)

    now_serving = [it for it in public_items if it["status"] == "under_consultation"]
    waiting_list = [it for it in public_items if it["status"] != "under_consultation"]
    urgent_pending = sum(
        1 for it in waiting_list if it["status"] == "referred_emergency" or it["priority_level"] in (1, 2)
    )

    return {
        "updated_at": now.isoformat(),
        "now_serving": now_serving,
        "waiting": waiting_list,
        "departments": sorted(departments_seen),
        "counts": {
            "serving": len(now_serving),
            "waiting": len(waiting_list),
            "urgent_pending": urgent_pending,
        },
    }


@router.patch("/queue/{queue_id}/status")
def update_queue_status(
    queue_id: int,
    payload: QueueStatusUpdateRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    q = db.query(QueueEntry).filter(QueueEntry.id == queue_id).first()
    if not q:
        raise HTTPException(status_code=404, detail=f"Queue entry #{queue_id} not found.")

    if payload.status in ("waiting", "under_consultation", "completed") and q.confirmed_priority is None:
        raise HTTPException(
            status_code=422,
            detail="Clinician review confirmation is required before advancing an unconfirmed assessment into active consultation queue.",
        )

    before_status = q.status
    if before_status == "completed" and payload.status != "completed" and user.role != "admin":
        raise HTTPException(
            status_code=422,
            detail="Completed consultations can only be reopened by an Administrator.",
        )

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
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    al = db.query(EscalationAlert).filter(EscalationAlert.id == alert_id).first()
    if not al:
        raise HTTPException(status_code=404, detail=f"Escalation alert #{alert_id} not found.")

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
