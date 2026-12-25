"""Cloud persistence synchronization layer for MedNex serverless deployments (Convex + Vercel Private Blob)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import threading
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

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
)

BLOB_API_BASE = "https://vercel.com/api/blob"
BLOB_PATHNAME = "mednex/state.json"

_SYNC_LOCK = threading.Lock()
_LAST_CLOUD_TAG: Optional[str] = None
_HYDRATED_THIS_PROCESS: bool = False


def get_persistence_mode() -> str:
    if "test_mednex.db" in settings.DATABASE_URL:
        return "local_test_sqlite"
    has_convex = bool(settings.CONVEX_SITE_URL and settings.CONVEX_SYNC_SECRET)
    has_blob = bool(settings.BLOB_READ_WRITE_TOKEN)
    if has_convex and has_blob:
        return "convex_and_vercel_blob"
    if has_convex:
        return "convex_cloud"
    if has_blob:
        return "vercel_private_blob"
    return "local_sqlite"


def is_cloud_sync_enabled() -> bool:
    if "test_mednex.db" in settings.DATABASE_URL:
        return False
    return bool(
        (settings.CONVEX_SITE_URL and settings.CONVEX_SYNC_SECRET)
        or settings.BLOB_READ_WRITE_TOKEN
    )


def _dt_to_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _iso_to_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def serialize_db_snapshot(db: Session) -> Dict[str, Any]:
    """Serialize all clinical/operational tables cleanly into Convex-compatible JSON arrays."""
    departments = [
        {
            "ext_id": d.id,
            "name": d.name,
            "code": d.code,
            "active_doctors": int(d.active_doctors),
            "avg_consult_minutes": float(d.avg_consult_minutes),
            "description": d.description or "",
            "is_active": bool(d.is_active),
            "created_at": _dt_to_iso(d.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for d in db.query(Department).order_by(Department.id).all()
    ]
    patients = [
        {
            "ext_id": p.id,
            "patient_code": p.patient_code,
            "display_name": p.display_name,
            "age": p.age,
            "sex": p.sex or "unknown",
            "is_synthetic": bool(p.is_synthetic),
            "created_at": _dt_to_iso(p.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for p in db.query(Patient).order_by(Patient.id).all()
    ]
    patient_intake_records = [
        {
            "ext_id": r.id,
            "patient_id": r.patient_id,
            "chief_complaint": r.chief_complaint,
            "detected_languages": list(r.detected_languages or []),
            "symptom_duration_hours": r.symptom_duration_hours,
            "systolic_bp": r.systolic_bp,
            "diastolic_bp": r.diastolic_bp,
            "pulse_rate": r.pulse_rate,
            "temperature": r.temperature,
            "temperature_unit": r.temperature_unit,
            "spo2": r.spo2,
            "known_conditions": r.known_conditions or "",
            "current_medications": r.current_medications or "",
            "additional_observations": r.additional_observations or "",
            "is_demo_scenario": bool(r.is_demo_scenario),
            "demo_scenario_key": r.demo_scenario_key,
            "created_at": _dt_to_iso(r.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for r in db.query(PatientIntakeRecord).order_by(PatientIntakeRecord.id).all()
    ]
    triage_assessments = [
        {
            "ext_id": a.id,
            "patient_id": a.patient_id,
            "intake_record_id": a.intake_record_id,
            "preliminary_triage_level": a.preliminary_triage_level,
            "recommended_department": a.recommended_department,
            "ml_triage_level": a.ml_triage_level,
            "ml_recommended_department": a.ml_recommended_department,
            "calibrated_confidence": a.calibrated_confidence,
            "probability_distribution": a.probability_distribution or {},
            "detected_red_flags": list(a.detected_red_flags or []),
            "reasons": list(a.reasons or []),
            "missing_fields": list(a.missing_fields or []),
            "invalid_fields": a.invalid_fields or [],
            "escalation_triggered": bool(a.escalation_triggered),
            "triggered_rule_id": a.triggered_rule_id,
            "triggered_rule_name": a.triggered_rule_name,
            "abstained": bool(a.abstained),
            "abstention_reason": a.abstention_reason,
            "requires_immediate_review": bool(a.requires_immediate_review),
            "processing_time_ms": float(a.processing_time_ms or 0.0),
            "model_version": a.model_version,
            "model_mode": a.model_mode,
            "rule_version": a.rule_version,
            "rule_source": a.rule_source,
            "is_preliminary": bool(a.is_preliminary),
            "created_at": _dt_to_iso(a.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for a in db.query(TriageAssessment).order_by(TriageAssessment.id).all()
    ]
    clinical_reviews = [
        {
            "ext_id": rv.id,
            "assessment_id": rv.assessment_id,
            "patient_id": rv.patient_id,
            "reviewer_username": rv.reviewer_username,
            "reviewer_role": rv.reviewer_role,
            "action": rv.action,
            "confirmed_triage_level": int(rv.confirmed_triage_level),
            "confirmed_department": rv.confirmed_department,
            "override_reason": rv.override_reason,
            "notes": rv.notes,
            "created_at": _dt_to_iso(rv.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for rv in db.query(ClinicalReview).order_by(ClinicalReview.id).all()
    ]
    queue_entries = [
        {
            "ext_id": q.id,
            "patient_id": q.patient_id,
            "assessment_id": q.assessment_id,
            "token_number": q.token_number,
            "confirmed_priority": q.confirmed_priority,
            "preliminary_priority": q.preliminary_priority,
            "recommended_department": q.recommended_department,
            "confirmed_department": q.confirmed_department,
            "status": q.status,
            "arrival_time": _dt_to_iso(q.arrival_time) or _dt_to_iso(datetime.now(timezone.utc)),
            "review_confirmed_at": _dt_to_iso(q.review_confirmed_at),
            "consultation_started_at": _dt_to_iso(q.consultation_started_at),
            "completed_at": _dt_to_iso(q.completed_at),
            "created_at": _dt_to_iso(q.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for q in db.query(QueueEntry).order_by(QueueEntry.id).all()
    ]
    escalation_alerts = [
        {
            "ext_id": al.id,
            "patient_id": al.patient_id,
            "assessment_id": al.assessment_id,
            "rule_id": al.rule_id,
            "alert_type": al.alert_type,
            "severity": al.severity,
            "message": al.message,
            "acknowledged": bool(al.acknowledged),
            "acknowledged_by": al.acknowledged_by,
            "acknowledged_at": _dt_to_iso(al.acknowledged_at),
            "created_at": _dt_to_iso(al.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for al in db.query(EscalationAlert).order_by(EscalationAlert.id).all()
    ]
    model_evaluation_results = [
        {
            "ext_id": ev.id,
            "evaluation_scope": ev.evaluation_scope,
            "is_official": bool(ev.is_official),
            "model_version": ev.model_version,
            "dataset_source": ev.dataset_source,
            "triage_accuracy": ev.triage_accuracy,
            "emergency_recall": ev.emergency_recall,
            "emergency_false_negatives": ev.emergency_false_negatives,
            "department_accuracy": ev.department_accuracy,
            "precision_macro": ev.precision_macro,
            "recall_macro": ev.recall_macro,
            "f1_macro": ev.f1_macro,
            "weighted_undertriage_error": ev.weighted_undertriage_error,
            "abstention_rate": ev.abstention_rate,
            "mean_latency_ms": ev.mean_latency_ms,
            "full_report": ev.full_report,
            "evaluated_at": _dt_to_iso(ev.evaluated_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for ev in db.query(ModelEvaluationResult).order_by(ModelEvaluationResult.id).all()
    ]
    audit_logs = [
        {
            "ext_id": lg.id,
            "actor_username": lg.actor_username,
            "actor_role": lg.actor_role,
            "action": lg.action,
            "entity_type": lg.entity_type,
            "entity_id": lg.entity_id,
            "before_state": lg.before_state,
            "after_state": lg.after_state,
            "details": lg.details or "",
            "created_at": _dt_to_iso(lg.created_at) or _dt_to_iso(datetime.now(timezone.utc)),
        }
        for lg in db.query(AuditLog).order_by(AuditLog.id).all()
    ]
    return {
        "departments": departments,
        "patients": patients,
        "patient_intake_records": patient_intake_records,
        "triage_assessments": triage_assessments,
        "clinical_reviews": clinical_reviews,
        "queue_entries": queue_entries,
        "escalation_alerts": escalation_alerts,
        "model_evaluation_results": model_evaluation_results,
        "audit_logs": audit_logs,
    }


def restore_db_snapshot(db: Session, snap: Dict[str, Any]) -> None:
    """Replace local SQLite clinical/operational tables atomically from a cloud snapshot."""
    if not snap or "departments" not in snap:
        return

    db.query(AuditLog).delete()
    db.query(ModelEvaluationResult).delete()
    db.query(EscalationAlert).delete()
    db.query(QueueEntry).delete()
    db.query(ClinicalReview).delete()
    db.query(TriageAssessment).delete()
    db.query(PatientIntakeRecord).delete()
    db.query(Patient).delete()
    db.query(Department).delete()
    db.flush()

    for d in snap.get("departments") or []:
        db.add(Department(
            id=d["ext_id"],
            name=d["name"],
            code=d["code"],
            active_doctors=d["active_doctors"],
            avg_consult_minutes=d["avg_consult_minutes"],
            description=d.get("description", ""),
            is_active=d.get("is_active", True),
            created_at=_iso_to_dt(d.get("created_at")),
        ))
    db.flush()

    for p in snap.get("patients") or []:
        db.add(Patient(
            id=p["ext_id"],
            patient_code=p["patient_code"],
            display_name=p["display_name"],
            age=p.get("age"),
            sex=p.get("sex", "unknown"),
            is_synthetic=p.get("is_synthetic", True),
            created_at=_iso_to_dt(p.get("created_at")),
        ))
    db.flush()

    for r in snap.get("patient_intake_records") or []:
        db.add(PatientIntakeRecord(
            id=r["ext_id"],
            patient_id=r["patient_id"],
            chief_complaint=r["chief_complaint"],
            detected_languages=r.get("detected_languages") or [],
            symptom_duration_hours=r.get("symptom_duration_hours"),
            systolic_bp=r.get("systolic_bp"),
            diastolic_bp=r.get("diastolic_bp"),
            pulse_rate=r.get("pulse_rate"),
            temperature=r.get("temperature"),
            temperature_unit=r.get("temperature_unit"),
            spo2=r.get("spo2"),
            known_conditions=r.get("known_conditions", ""),
            current_medications=r.get("current_medications", ""),
            additional_observations=r.get("additional_observations", ""),
            is_demo_scenario=r.get("is_demo_scenario", False),
            demo_scenario_key=r.get("demo_scenario_key"),
            created_at=_iso_to_dt(r.get("created_at")),
        ))
    db.flush()

    for a in snap.get("triage_assessments") or []:
        db.add(TriageAssessment(
            id=a["ext_id"],
            patient_id=a["patient_id"],
            intake_record_id=a["intake_record_id"],
            preliminary_triage_level=a.get("preliminary_triage_level"),
            recommended_department=a.get("recommended_department"),
            ml_triage_level=a.get("ml_triage_level"),
            ml_recommended_department=a.get("ml_recommended_department"),
            calibrated_confidence=a.get("calibrated_confidence"),
            probability_distribution=a.get("probability_distribution") or {},
            detected_red_flags=a.get("detected_red_flags") or [],
            reasons=a.get("reasons") or [],
            missing_fields=a.get("missing_fields") or [],
            invalid_fields=a.get("invalid_fields") or [],
            escalation_triggered=a.get("escalation_triggered", False),
            triggered_rule_id=a.get("triggered_rule_id"),
            triggered_rule_name=a.get("triggered_rule_name"),
            abstained=a.get("abstained", False),
            abstention_reason=a.get("abstention_reason"),
            requires_immediate_review=a.get("requires_immediate_review", False),
            processing_time_ms=a.get("processing_time_ms", 0.0),
            model_version=a["model_version"],
            model_mode=a["model_mode"],
            rule_version=a["rule_version"],
            rule_source=a["rule_source"],
            is_preliminary=a.get("is_preliminary", True),
            created_at=_iso_to_dt(a.get("created_at")),
        ))
    db.flush()

    for rv in snap.get("clinical_reviews") or []:
        db.add(ClinicalReview(
            id=rv["ext_id"],
            assessment_id=rv["assessment_id"],
            patient_id=rv["patient_id"],
            reviewer_username=rv["reviewer_username"],
            reviewer_role=rv["reviewer_role"],
            action=rv["action"],
            confirmed_triage_level=rv["confirmed_triage_level"],
            confirmed_department=rv["confirmed_department"],
            override_reason=rv.get("override_reason"),
            notes=rv.get("notes"),
            created_at=_iso_to_dt(rv.get("created_at")),
        ))

    for q in snap.get("queue_entries") or []:
        db.add(QueueEntry(
            id=q["ext_id"],
            patient_id=q["patient_id"],
            assessment_id=q["assessment_id"],
            token_number=q["token_number"],
            confirmed_priority=q.get("confirmed_priority"),
            preliminary_priority=q.get("preliminary_priority"),
            recommended_department=q.get("recommended_department") or "General Medicine",
            confirmed_department=q.get("confirmed_department"),
            status=q.get("status", "awaiting_review"),
            arrival_time=_iso_to_dt(q.get("arrival_time")),
            review_confirmed_at=_iso_to_dt(q.get("review_confirmed_at")),
            consultation_started_at=_iso_to_dt(q.get("consultation_started_at")),
            completed_at=_iso_to_dt(q.get("completed_at")),
            created_at=_iso_to_dt(q.get("created_at")),
        ))

    for al in snap.get("escalation_alerts") or []:
        db.add(EscalationAlert(
            id=al["ext_id"],
            patient_id=al["patient_id"],
            assessment_id=al["assessment_id"],
            rule_id=al.get("rule_id"),
            alert_type=al.get("alert_type", "safety_escalation"),
            severity=al.get("severity", "HIGH"),
            message=al["message"],
            acknowledged=al.get("acknowledged", False),
            acknowledged_by=al.get("acknowledged_by"),
            acknowledged_at=_iso_to_dt(al.get("acknowledged_at")),
            created_at=_iso_to_dt(al.get("created_at")),
        ))

    for ev in snap.get("model_evaluation_results") or []:
        db.add(ModelEvaluationResult(
            id=ev["ext_id"],
            evaluation_scope=ev["evaluation_scope"],
            is_official=ev.get("is_official", False),
            model_version=ev["model_version"],
            dataset_source=ev["dataset_source"],
            triage_accuracy=ev.get("triage_accuracy"),
            emergency_recall=ev.get("emergency_recall"),
            emergency_false_negatives=ev.get("emergency_false_negatives"),
            department_accuracy=ev.get("department_accuracy"),
            precision_macro=ev.get("precision_macro"),
            recall_macro=ev.get("recall_macro"),
            f1_macro=ev.get("f1_macro"),
            weighted_undertriage_error=ev.get("weighted_undertriage_error"),
            abstention_rate=ev.get("abstention_rate"),
            mean_latency_ms=ev.get("mean_latency_ms"),
            full_report=ev.get("full_report") or {},
            evaluated_at=_iso_to_dt(ev.get("evaluated_at")),
        ))

    for lg in snap.get("audit_logs") or []:
        db.add(AuditLog(
            id=lg["ext_id"],
            actor_username=lg["actor_username"],
            actor_role=lg["actor_role"],
            action=lg["action"],
            entity_type=lg["entity_type"],
            entity_id=str(lg["entity_id"]),
            before_state=lg.get("before_state"),
            after_state=lg.get("after_state"),
            details=lg.get("details", ""),
            created_at=_iso_to_dt(lg.get("created_at")),
        ))

    db.commit()


def _convex_headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.CONVEX_SYNC_SECRET}",
        "Content-Type": "application/json",
    }


def _blob_headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.BLOB_READ_WRITE_TOKEN}",
        "x-api-version": "12",
    }


def hydrate_db_from_cloud(db: Session) -> None:
    """Pull latest state from Convex (or Vercel Private Blob) if remote snapshot is newer."""
    global _LAST_CLOUD_TAG, _HYDRATED_THIS_PROCESS
    if not is_cloud_sync_enabled():
        return

    with _SYNC_LOCK:
        # 1. Primary: Convex Cloud
        if settings.CONVEX_SITE_URL and settings.CONVEX_SYNC_SECRET:
            try:
                with httpx.Client(timeout=8.0) as client:
                    v_resp = client.get(f"{settings.CONVEX_SITE_URL}/mednex/version", headers=_convex_headers())
                    if v_resp.status_code == 200:
                        rev = str(v_resp.json().get("revision", 0))
                        conv_tag = f"convex:{rev}"
                        if rev != "0" and conv_tag != _LAST_CLOUD_TAG:
                            ex_resp = client.get(f"{settings.CONVEX_SITE_URL}/mednex/export", headers=_convex_headers())
                            if ex_resp.status_code == 200:
                                snap = ex_resp.json()
                                if snap.get("departments"):
                                    restore_db_snapshot(db, snap)
                                _LAST_CLOUD_TAG = conv_tag
                                _HYDRATED_THIS_PROCESS = True
                                return
                        elif conv_tag == _LAST_CLOUD_TAG:
                            return
                        elif rev == "0":
                            _LAST_CLOUD_TAG = "convex:0"
                            _HYDRATED_THIS_PROCESS = True
                            return
            except Exception:
                logger.exception("Failed to hydrate state from Convex cloud sync")

        # 2. Fallback / Immediate Active Persistence: Vercel Private Blob (`mednex-db`)
        if settings.BLOB_READ_WRITE_TOKEN:
            try:
                with httpx.Client(timeout=10.0) as client:
                    l_resp = client.get(
                        BLOB_API_BASE,
                        params={"prefix": BLOB_PATHNAME, "limit": "5"},
                        headers=_blob_headers(),
                    )
                    if l_resp.status_code == 200:
                        blobs = l_resp.json().get("blobs") or []
                        match = next((b for b in blobs if b.get("pathname") == BLOB_PATHNAME), None)
                        if match:
                            tag = f"blob:{match.get('etag') or match.get('uploadedAt')}"
                            if tag != _LAST_CLOUD_TAG:
                                dl_url = match.get("downloadUrl") or match.get("url")
                                if dl_url:
                                    dl_resp = client.get(
                                        dl_url,
                                        headers={**_blob_headers(), "cache-control": "no-cache"},
                                        follow_redirects=True,
                                    )
                                    if dl_resp.status_code == 200:
                                        snap = dl_resp.json()
                                        if snap.get("departments"):
                                            restore_db_snapshot(db, snap)
                                        _LAST_CLOUD_TAG = tag
                                        _HYDRATED_THIS_PROCESS = True
                                        return
                        else:
                            # Cloud Blob store is empty -> bootstrap from current container SQLite
                            _HYDRATED_THIS_PROCESS = True
            except Exception:
                logger.exception("Failed to hydrate state from Vercel Private Blob")


def push_db_to_cloud(db: Session, source: str = "mednex-api") -> bool:
    """Persist committed database state atomically to Convex (and/or Vercel Private Blob). Returns True on success."""
    global _LAST_CLOUD_TAG
    if not is_cloud_sync_enabled():
        return True

    with _SYNC_LOCK:
        snap = serialize_db_snapshot(db)
        body_bytes = json.dumps(snap, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        any_target = False
        any_success = False

        if settings.CONVEX_SITE_URL and settings.CONVEX_SYNC_SECRET:
            any_target = True
            expected_rev: Optional[int] = None
            if _LAST_CLOUD_TAG and _LAST_CLOUD_TAG.startswith("convex:"):
                try:
                    expected_rev = int(_LAST_CLOUD_TAG.split(":", 1)[1])
                except ValueError:
                    expected_rev = None
            payload: Dict[str, Any] = {"snapshot": snap, "source": source}
            if expected_rev is not None:
                payload["expected_revision"] = expected_rev
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.post(
                        f"{settings.CONVEX_SITE_URL}/mednex/sync",
                        headers=_convex_headers(),
                        json=payload,
                    )
                    if resp.status_code == 200:
                        rev = resp.json().get("revision")
                        if rev is not None:
                            _LAST_CLOUD_TAG = f"convex:{rev}"
                        any_success = True
                    elif resp.status_code == 409:
                        logger.warning("Convex optimistic concurrency conflict on %s: %s", source, resp.text)
                    else:
                        logger.error("Convex sync push failed (%s) on %s", resp.status_code, source)
            except Exception:
                logger.exception("Failed to push state snapshot to Convex cloud sync")

        if settings.BLOB_READ_WRITE_TOKEN:
            any_target = True
            try:
                with httpx.Client(timeout=12.0) as client:
                    resp = client.put(
                        BLOB_API_BASE,
                        params={"pathname": BLOB_PATHNAME},
                        headers={
                            **_blob_headers(),
                            "x-vercel-blob-access": "private",
                            "x-allow-overwrite": "1",
                            "x-add-random-suffix": "0",
                            "x-cache-control-max-age": "0",
                            "content-type": "application/json",
                        },
                        content=body_bytes,
                    )
                    if resp.status_code == 200:
                        etag = resp.json().get("etag")
                        if etag and not (settings.CONVEX_SITE_URL and settings.CONVEX_SYNC_SECRET):
                            _LAST_CLOUD_TAG = f"blob:{etag}"
                        any_success = True
                    else:
                        logger.error("Vercel Blob sync push failed (%s) on %s", resp.status_code, source)
            except Exception:
                logger.exception("Failed to push state snapshot to Vercel Private Blob")

        return (not any_target) or any_success
