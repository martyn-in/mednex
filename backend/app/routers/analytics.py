"""Live hospital dashboard, operational analytics, and measured AI evaluation endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Dict, Optional
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.auth import get_optional_user, require_roles
from backend.app.clinical_flags import (
    build_patient_condition_summary,
    compute_wait_sla,
    get_priority_target_minutes,
    priority_sort_tuple,
)
from backend.app.config import settings
from backend.app.database import get_db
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
from backend.app.safety_engine import load_active_rules
from backend.app.triage_service import model_registry
from ml.evaluate import normalize_official_evaluate_output, run_evaluation

router = APIRouter(prefix="/api", tags=["Dashboard & Evaluation"])


@router.get("/dashboard")
def get_dashboard(
    db: Session = Depends(get_db),
    user: Optional[UserAccount] = Depends(get_optional_user),
):
    is_authenticated = user is not None
    now = datetime.now(timezone.utc)
    patients_total = db.query(Patient).count()
    queues = db.query(QueueEntry).all()
    assessments = db.query(TriageAssessment).all()
    departments = db.query(Department).order_by(Department.name).all()
    unack_alerts = (
        db.query(EscalationAlert)
        .filter(EscalationAlert.acknowledged == False)
        .order_by(desc(EscalationAlert.id))
        .all()
    )
    recent_logs = db.query(AuditLog).order_by(desc(AuditLog.id)).limit(12).all()

    waiting_count = sum(1 for q in queues if q.status == "waiting")
    awaiting_review_count = sum(1 for q in queues if q.status == "awaiting_review")
    under_consult_count = sum(1 for q in queues if q.status == "under_consultation")
    completed_count = sum(1 for q in queues if q.status == "completed")
    referred_count = sum(1 for q in queues if q.status == "referred_emergency")

    # Urgent review count: unconfirmed urgent/escalated/abstained OR unacknowledged urgent alerts
    assessment_by_id = {a.id: a for a in assessments}
    urgent_review_count = sum(
        1
        for q in queues
        if q.status == "awaiting_review"
        and (
            (assessment_by_id.get(q.assessment_id) and assessment_by_id[q.assessment_id].requires_immediate_review)
            or (q.preliminary_priority is not None and q.preliminary_priority <= 2)
        )
    )

    wait_durations = []
    for q in queues:
        arr = q.arrival_time.replace(tzinfo=timezone.utc) if q.arrival_time.tzinfo is None else q.arrival_time
        end_ref = q.consultation_started_at or q.completed_at or now
        if end_ref.tzinfo is None:
            end_ref = end_ref.replace(tzinfo=timezone.utc)
        wait_durations.append(max(0.0, (end_ref - arr).total_seconds() / 60.0))
    avg_wait = round(sum(wait_durations) / len(wait_durations), 1) if wait_durations else 0.0

    active_q = [q for q in queues if q.status != "completed"]

    # Department distribution (active queue only — completed consultations removed from queue)
    dept_counts: Dict[str, int] = {d.name: 0 for d in departments}
    for q in active_q:
        dname = q.confirmed_department or q.recommended_department
        dept_counts[dname] = dept_counts.get(dname, 0) + 1
    dept_dist = [{"department": k, "count": v} for k, v in dept_counts.items()]

    # Priority distribution across active P1..P5 + Unconfirmed/Abstained
    prio_counts: Dict[str, int] = {"P1": 0, "P2": 0, "P3": 0, "P4": 0, "P5": 0, "Pending Review": 0}
    for q in active_q:
        eff = q.confirmed_priority if q.confirmed_priority is not None else q.preliminary_priority
        if eff is None:
            prio_counts["Pending Review"] += 1
        else:
            key = f"P{eff}"
            prio_counts[key] = prio_counts.get(key, 0) + 1
    priority_dist = [{"priority": k, "count": v} for k, v in prio_counts.items()]

    # Live queue preview (top 8 active items, strictly ordered by clinical priority P1 -> P5)
    patient_by_id = {p.id: p for p in db.query(Patient).all()}
    intake_by_id = {r.id: r for r in db.query(PatientIntakeRecord).all()}
    active_q.sort(
        key=lambda q: priority_sort_tuple(
            status=q.status,
            confirmed_priority=q.confirmed_priority,
            preliminary_priority=q.preliminary_priority,
            requires_immediate_review=bool(assessment_by_id.get(q.assessment_id) and assessment_by_id[q.assessment_id].requires_immediate_review),
            abstained=bool(assessment_by_id.get(q.assessment_id) and assessment_by_id[q.assessment_id].abstained),
            arrival_iso_or_ts=q.arrival_time,
        )
    )
    rules_cfg = load_active_rules()
    targets = get_priority_target_minutes(rules_cfg)
    wait_breached_count = 0
    for q in active_q:
        a = assessment_by_id.get(q.assessment_id)
        arr = q.arrival_time.replace(tzinfo=timezone.utc) if q.arrival_time.tzinfo is None else q.arrival_time
        wm = round(max(0.0, (now - arr).total_seconds() / 60.0), 1)
        sla = compute_wait_sla(
            status=q.status,
            confirmed_priority=q.confirmed_priority,
            preliminary_priority=q.preliminary_priority,
            requires_immediate_review=bool(a.requires_immediate_review) if a else False,
            abstained=bool(a.abstained) if a else False,
            waiting_minutes=wm,
            target_minutes_map=targets,
        )
        if sla["wait_breached"]:
            wait_breached_count += 1

    live_queue_preview = []
    for q in active_q[:8]:
        p = patient_by_id.get(q.patient_id)
        a = assessment_by_id.get(q.assessment_id)
        intake = intake_by_id.get(a.intake_record_id) if a else None
        arr = q.arrival_time.replace(tzinfo=timezone.utc) if q.arrival_time.tzinfo is None else q.arrival_time
        wait_m = round(max(0.0, (now - arr).total_seconds() / 60.0), 1)
        sla = compute_wait_sla(
            status=q.status,
            confirmed_priority=q.confirmed_priority,
            preliminary_priority=q.preliminary_priority,
            requires_immediate_review=bool(a.requires_immediate_review) if a else False,
            abstained=bool(a.abstained) if a else False,
            waiting_minutes=wait_m,
            target_minutes_map=targets,
        )
        cond_summary = (
            build_patient_condition_summary(
                age=p.age if p else None,
                intake=intake,
                assessment=a,
            )
            if is_authenticated
            else {"condition_badges": [], "vitals_summary": None}
        )
        live_queue_preview.append({
            "queue_id": q.id,
            "patient_id": q.patient_id if is_authenticated else None,
            "token_number": q.token_number,
            "patient_code": p.patient_code if (is_authenticated and p) else "PROTECTED",
            "display_name": p.display_name if (is_authenticated and p) else f"Token {q.token_number}",
            "confirmed_priority": q.confirmed_priority,
            "preliminary_priority": q.preliminary_priority,
            "department": q.confirmed_department or q.recommended_department,
            "status": q.status,
            "waiting_minutes": wait_m,
            "target_review_minutes": sla["target_review_minutes"],
            "wait_breached": sla["wait_breached"],
            "wait_overdue_minutes": sla["wait_overdue_minutes"],
            "escalation_triggered": a.escalation_triggered if a else False,
            "abstained": a.abstained if a else False,
            "requires_immediate_review": a.requires_immediate_review if a else False,
            "condition_badges": cond_summary["condition_badges"],
            "vitals_summary": cond_summary["vitals_summary"],
        })

    model_registry.load()

    return {
        "kpis": {
            "total_registered_patients": patients_total,
            "patients_waiting": waiting_count + awaiting_review_count,
            "patients_confirmed_waiting": waiting_count,
            "patients_awaiting_review": awaiting_review_count,
            "patients_awaiting_urgent_review": urgent_review_count,
            "patients_under_consultation": under_consult_count,
            "completed_consultations": completed_count,
            "referred_emergency": referred_count,
            "average_waiting_time_minutes": avg_wait,
            "wait_breached_count": wait_breached_count,
        },
        "department_distribution": dept_dist,
        "priority_distribution": priority_dist,
        "live_queue_preview": live_queue_preview,
        "emergency_notifications": [
            {
                "id": al.id,
                "patient_id": al.patient_id if is_authenticated else None,
                "assessment_id": al.assessment_id if is_authenticated else None,
                "rule_id": al.rule_id if is_authenticated else None,
                "alert_type": al.alert_type,
                "severity": al.severity,
                "message": al.message if is_authenticated else "Urgent clinical review alert (sign in required)",
                "created_at": al.created_at.isoformat() if al.created_at else None,
            }
            for al in unack_alerts
        ],
        "recent_activity": (
            [
                {
                    "id": lg.id,
                    "actor_username": lg.actor_username,
                    "actor_role": lg.actor_role,
                    "action": lg.action,
                    "details": lg.details,
                    "created_at": lg.created_at.isoformat() if lg.created_at else None,
                }
                for lg in recent_logs
            ]
            if is_authenticated
            else []
        ),
        "system_context": {
            "rule_version": rules_cfg.get("rule_set_version"),
            "is_official_rubric": bool(rules_cfg.get("is_official_rubric", False)),
            "model_loaded": bool(model_registry.h1_stack or model_registry.triage_bundle),
            "model_version": model_registry.manifest.get("model_version") if model_registry.manifest else "untrained",
            "is_official_dataset": bool(model_registry.manifest.get("is_official_dataset", False)) if model_registry.manifest else False,
        },
    }


@router.get("/analytics")
def get_analytics(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    assessments = db.query(TriageAssessment).all()
    reviews = db.query(ClinicalReview).all()
    queues = db.query(QueueEntry).all()

    total_assessments = len(assessments)
    escalations = sum(1 for a in assessments if a.escalation_triggered)
    abstentions = sum(1 for a in assessments if a.abstained)
    latencies = [a.processing_time_ms for a in assessments if a.processing_time_ms is not None]
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    corrections = sum(1 for r in reviews if r.action == "corrected")
    confirmations = sum(1 for r in reviews if r.action == "confirmed")
    referrals = sum(1 for r in reviews if r.action == "referred_immediate")

    # Priority-based queue distribution & average wait per priority
    prio_stats = []
    for p in range(1, 6):
        matching = [
            q for q in queues
            if (q.confirmed_priority if q.confirmed_priority is not None else q.preliminary_priority) == p
        ]
        waits = []
        for q in matching:
            arr = q.arrival_time.replace(tzinfo=timezone.utc) if q.arrival_time.tzinfo is None else q.arrival_time
            end_ref = q.consultation_started_at or q.completed_at or now
            if end_ref.tzinfo is None:
                end_ref = end_ref.replace(tzinfo=timezone.utc)
            waits.append(max(0.0, (end_ref - arr).total_seconds() / 60.0))
        prio_stats.append({
            "priority": f"P{p}",
            "count": len(matching),
            "avg_wait_min": round(sum(waits) / len(waits), 1) if waits else 0.0,
        })

    all_waits = []
    for q in queues:
        arr = q.arrival_time.replace(tzinfo=timezone.utc) if q.arrival_time.tzinfo is None else q.arrival_time
        end_ref = q.consultation_started_at or q.completed_at or now
        if end_ref.tzinfo is None:
            end_ref = end_ref.replace(tzinfo=timezone.utc)
        all_waits.append(max(0.0, (end_ref - arr).total_seconds() / 60.0))

    eval_summary = get_evaluation(db=db)

    return {
        "operational_metrics": {
            "total_assessments": total_assessments,
            "rule_escalations": escalations,
            "model_abstentions": abstentions,
            "live_abstention_rate": round(abstentions / total_assessments, 4) if total_assessments else 0.0,
            "avg_assessment_latency_ms": avg_latency,
            "average_waiting_time_minutes": round(sum(all_waits) / len(all_waits), 1) if all_waits else 0.0,
            "clinician_confirmations": confirmations,
            "clinician_corrections": corrections,
            "immediate_referrals": referrals,
        },
        "priority_queue_distribution": prio_stats,
        "evaluation": eval_summary,
    }


@router.get("/evaluation")
def get_evaluation(db: Session = Depends(get_db)):
    """
    Return actual measured evaluation results stored in SQLite.
    NEVER fabricates metrics: returns 'not_evaluated' until evaluation has been executed or imported.
    """
    latest_official = (
        db.query(ModelEvaluationResult)
        .filter(ModelEvaluationResult.is_official == True)
        .order_by(desc(ModelEvaluationResult.id))
        .first()
    )
    latest_benchmark = (
        db.query(ModelEvaluationResult)
        .filter(ModelEvaluationResult.is_official == False)
        .order_by(desc(ModelEvaluationResult.id))
        .first()
    )

    model_registry.load()
    manifest = model_registry.manifest

    if not latest_official and not latest_benchmark:
        return {
            "evaluation_status": "not_evaluated",
            "official_evaluation_status": "not_evaluated",
            "benchmark_evaluation_status": "not_evaluated",
            "message": "Not evaluated. Run holdout evaluation or import official evaluate.py results.",
            "official_evaluation": None,
            "synthetic_benchmark": None,
            "model_manifest": manifest,
        }

    active = latest_official or latest_benchmark
    return {
        "evaluation_status": "evaluated",
        "official_evaluation_status": "evaluated" if latest_official else "not_evaluated",
        "benchmark_evaluation_status": "evaluated" if latest_benchmark else "not_evaluated",
        "active_evaluation": active.full_report,
        "official_evaluation": latest_official.full_report if latest_official else None,
        "synthetic_benchmark": latest_benchmark.full_report if latest_benchmark else None,
        "model_manifest": manifest,
    }


@router.post("/evaluation/run")
def trigger_holdout_evaluation(
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    """Execute ml.evaluate on the held-out test split and persist genuine measured metrics."""
    try:
        report = run_evaluation()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    m = report["metrics"]
    rec = ModelEvaluationResult(
        evaluation_scope=report["evaluation_scope"],
        is_official=bool(report.get("is_official_evaluation", False)),
        model_version=report.get("model_version", "mednex-v2.0.0"),
        dataset_source=report.get("dataset_source", "synthetic_demo_30k"),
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
    db.add(rec)
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="model_evaluation_executed",
            entity_type="model_evaluation",
            entity_id=str(report.get("model_version")),
            after_state={
                "evaluation_scope": report["evaluation_scope"],
                "emergency_recall": m.get("emergency_recall"),
                "weighted_undertriage_error": m.get("weighted_undertriage_error"),
            },
            details=f"Executed holdout evaluation ({report['evaluation_scope']}) on {m.get('sample_count')} samples.",
        )
    )
    db.commit()
    return report


@router.post("/evaluation/import")
def import_official_evaluation(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin", "doctor", "nurse"])),
):
    """Import measured metrics JSON generated by the official organizer evaluate.py script."""
    normalized = normalize_official_evaluate_output(payload)
    m = normalized["metrics"]
    if m.get("triage_accuracy") is None and m.get("emergency_recall") is None:
        raise HTTPException(
            status_code=422,
            detail="Imported payload does not contain recognized evaluation metrics (e.g. triage_accuracy, emergency_recall).",
        )

    rec = ModelEvaluationResult(
        evaluation_scope=normalized["evaluation_scope"],
        is_official=True,
        model_version=str(normalized.get("model_version", "official-import")),
        dataset_source=str(normalized.get("dataset_source", "official_evaluate_py")),
        triage_accuracy=m.get("triage_accuracy"),
        emergency_recall=m.get("emergency_recall"),
        emergency_false_negatives=m.get("emergency_false_negatives"),
        department_accuracy=m.get("department_accuracy"),
        precision_macro=m.get("precision_macro"),
        recall_macro=m.get("recall_macro"),
        f1_macro=m.get("f1_macro"),
        weighted_undertriage_error=m.get("weighted_undertriage_error"),
        abstention_rate=m.get("abstention_rate"),
        mean_latency_ms=normalized.get("mean_assessment_latency_ms"),
        full_report=normalized,
    )
    db.add(rec)
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="official_evaluation_imported",
            entity_type="model_evaluation",
            entity_id=str(rec.model_version),
            after_state={"evaluation_scope": normalized["evaluation_scope"], "emergency_recall": m.get("emergency_recall")},
            details="Imported external evaluate.py results.",
        )
    )
    db.commit()
    return normalized


@router.delete("/evaluation")
def clear_evaluations(
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    """Reset stored evaluation records back to 'Not evaluated' state."""
    deleted = db.query(ModelEvaluationResult).delete()
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="evaluations_cleared",
            entity_type="model_evaluation",
            entity_id="all",
            details=f"Cleared {deleted} evaluation record(s); status restored to Not evaluated.",
        )
    )
    db.commit()
    return {"cleared": deleted, "evaluation_status": "not_evaluated"}
