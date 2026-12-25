"""System settings, rules management, audit logs, data import/export, demo reset, and health endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import tempfile
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import desc, text
from sqlalchemy.orm import Session

from backend.app.auth import require_roles
from backend.app.cloud_sync import get_persistence_mode
from backend.app.config import settings
from backend.app.database import get_db
from backend.app.demo_seed import DEMO_SCENARIOS, reset_all_demo_data
from backend.app.models import (
    AuditLog,
    ClinicalReview,
    EscalationAlert,
    Patient,
    PatientIntakeRecord,
    TriageAssessment,
    UserAccount,
)
from backend.app.safety_engine import load_active_rules
from backend.app.triage_service import model_registry, next_patient_code, persist_triage_assessment, run_triage_inference, safety_engine
from ml.text_features import detect_complaint_languages

router = APIRouter(prefix="/api", tags=["System & Audit"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    model_registry.load()
    rules = load_active_rules()
    return {
        "status": "healthy" if db_ok else "degraded",
        "app_name": settings.APP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database_connected": db_ok,
        "database_persistence": get_persistence_mode(),
        "ml_models_loaded": bool(model_registry.h1_stack or (model_registry.triage_bundle and model_registry.dept_bundle)),
        "model_version": model_registry.manifest.get("model_version") if model_registry.manifest else "untrained",
        "dataset_source": model_registry.manifest.get("dataset_source") if model_registry.manifest else "none",
        "is_official_dataset": bool(model_registry.manifest.get("is_official_dataset", False)) if model_registry.manifest else False,
        "rule_version": rules.get("rule_set_version"),
        "rule_source": rules.get("source"),
        "is_official_rubric": bool(rules.get("is_official_rubric", False)),
    }


@router.get("/admin/model-tests")
def get_admin_model_tests(
    user: UserAccount = Depends(require_roles(["admin"])),
):
    """Admin-only view of the last verified pytest run across ML, safety, voice, vision, SLA, and API suites."""
    report_path = settings.RULES_PATH.parent / "model_test_report.json"
    if not report_path.exists():
        return {
            "available": False,
            "message": "No verified test report generated yet. Run: python3 -m ml.generate_test_report",
            "command": "python3 -m pytest -v tests/",
            "summary": None,
            "suites": [],
        }
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unable to read model test report: {exc}") from exc

    model_registry.load()
    return {
        "available": True,
        "model_version": model_registry.manifest.get("model_version") if model_registry.manifest else "untrained",
        "dataset_source": model_registry.manifest.get("dataset_source") if model_registry.manifest else "none",
        **payload,
    }


@router.get("/audit-logs")
def get_audit_logs(
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    q = db.query(AuditLog).order_by(desc(AuditLog.id))
    if action and action != "All":
        q = q.filter(AuditLog.action == action)
    logs = q.limit(limit).all()

    reviews = db.query(ClinicalReview).order_by(desc(ClinicalReview.id)).limit(50).all()
    alerts = db.query(EscalationAlert).order_by(desc(EscalationAlert.id)).limit(50).all()

    return {
        "logs": [
            {
                "id": lg.id,
                "actor_username": lg.actor_username,
                "actor_role": lg.actor_role,
                "action": lg.action,
                "entity_type": lg.entity_type,
                "entity_id": lg.entity_id,
                "before_state": lg.before_state,
                "after_state": lg.after_state,
                "details": lg.details,
                "created_at": lg.created_at.isoformat() if lg.created_at else None,
            }
            for lg in logs
        ],
        "nurse_corrections": [
            {
                "id": rv.id,
                "assessment_id": rv.assessment_id,
                "patient_id": rv.patient_id,
                "reviewer_username": rv.reviewer_username,
                "reviewer_role": rv.reviewer_role,
                "action": rv.action,
                "confirmed_triage_level": rv.confirmed_triage_level,
                "confirmed_department": rv.confirmed_department,
                "override_reason": rv.override_reason,
                "created_at": rv.created_at.isoformat() if rv.created_at else None,
            }
            for rv in reviews
            if rv.action in ("corrected", "referred_immediate")
        ],
        "escalation_records": [
            {
                "id": al.id,
                "patient_id": al.patient_id,
                "assessment_id": al.assessment_id,
                "rule_id": al.rule_id,
                "alert_type": al.alert_type,
                "severity": al.severity,
                "message": al.message,
                "acknowledged": al.acknowledged,
                "acknowledged_by": al.acknowledged_by,
                "created_at": al.created_at.isoformat() if al.created_at else None,
            }
            for al in alerts
        ],
    }


@router.get("/demo/scenarios")
def list_demo_scenarios():
    return {"scenarios": DEMO_SCENARIOS}


class _EscalationRuleFieldThreshold(BaseModel):
    field: str = Field(..., min_length=1, max_length=64)
    threshold: float


class _EscalationRuleSchema(BaseModel):
    rule_id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=160)
    enabled: bool = True
    condition_type: Literal[
        "vital_lt",
        "vital_ge_any",
        "vital_outside_range",
        "temp_celsius_ge",
        "primer_l1_shock",
        "primer_l1_child_brady",
        "primer_l2_danger_vitals",
        "keyword_any",
    ] = "keyword_any"
    field: Optional[str] = Field(default=None, max_length=64)
    threshold: Optional[float] = None
    fields: Optional[List[_EscalationRuleFieldThreshold]] = None
    min_normal: Optional[float] = None
    max_normal: Optional[float] = None
    keywords: Optional[List[str]] = None
    override_triage_level: int = Field(..., ge=1, le=5)
    recommended_department: Optional[str] = Field(default=None, max_length=100)
    requires_immediate_clinical_review: bool = True
    reason: str = Field(..., min_length=1, max_length=500)


class _ClinicalRulesImportSchema(BaseModel):
    rule_set_version: str = Field(..., min_length=1, max_length=64)
    source: Optional[str] = Field(default="official_import", max_length=100)
    is_official_rubric: bool = True
    clinical_validity_notice: Optional[str] = Field(default="", max_length=1000)
    input_validation_bounds: Dict[str, Any] = Field(default_factory=dict)
    abstention_policy: Dict[str, Any] = Field(default_factory=dict)
    priority_scale: Dict[str, Any] = Field(default_factory=dict)
    escalation_rules: List[_EscalationRuleSchema] = Field(..., max_length=200)


@router.post("/demo/reset")
def reset_demo(
    preserve_evaluations: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    if settings.ENV == "production":
        raise HTTPException(
            status_code=403,
            detail="Demo database reset is disabled in production environments.",
        )
    summary = reset_all_demo_data(db, preserve_evaluations=preserve_evaluations)
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="demo_data_reset",
            entity_type="system",
            entity_id="demo",
            after_state=summary,
            details=f"Reset demo database and seeded {summary['seeded_patients']} synthetic patients (audit log preserved).",
        )
    )
    db.commit()
    return {"status": "reset_complete", **summary}


@router.get("/rules")
def get_rules():
    return load_active_rules()


@router.post("/rules/import")
def import_official_rules(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    if len(json.dumps(payload)) > 262144:
        raise HTTPException(status_code=422, detail="Clinical rubric payload exceeds 256 KB limit.")
    try:
        validated = _ClinicalRulesImportSchema.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Invalid clinical rubric JSON schema.",
        ) from exc

    version = validated.rule_set_version.strip()
    target_path = (
        settings.DATA_DIR / "official_rubric.json"
        if settings.IS_VERCEL
        else settings.OFFICIAL_RUBRIC_PATH
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write via temporary file + os.replace to prevent truncated/corrupt rubric files
    fd, tmp_path = tempfile.mkstemp(prefix=".rubric_", suffix=".json", dir=str(target_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(validated.model_dump(exclude_none=True), f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    safety_engine.reload()
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="clinical_rules_imported",
            entity_type="rules",
            entity_id=version,
            after_state={"is_official_rubric": validated.is_official_rubric},
            details=f"Imported clinical ruleset {version}.",
        )
    )
    db.commit()
    return {"status": "imported", "rule_set_version": version}


@router.get("/export/patients")
def export_patients_json(
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    patients = db.query(Patient).all()
    exported: List[Dict[str, Any]] = []
    for p in patients:
        intake = db.query(PatientIntakeRecord).filter(PatientIntakeRecord.patient_id == p.id).order_by(desc(PatientIntakeRecord.id)).first()
        assessment = db.query(TriageAssessment).filter(TriageAssessment.patient_id == p.id).order_by(desc(TriageAssessment.id)).first()
        exported.append({
            "patient_code": p.patient_code,
            "display_name": p.display_name,
            "age": p.age,
            "sex": p.sex,
            "is_synthetic": p.is_synthetic,
            "chief_complaint": intake.chief_complaint if intake else "",
            "symptom_duration_hours": intake.symptom_duration_hours if intake else None,
            "systolic_bp": intake.systolic_bp if intake else None,
            "diastolic_bp": intake.diastolic_bp if intake else None,
            "pulse_rate": intake.pulse_rate if intake else None,
            "temperature": intake.temperature if intake else None,
            "temperature_unit": intake.temperature_unit if intake else "",
            "spo2": intake.spo2 if intake else None,
            "known_conditions": intake.known_conditions if intake else "",
            "current_medications": intake.current_medications if intake else "",
            "preliminary_triage_level": assessment.preliminary_triage_level if assessment else None,
            "recommended_department": assessment.recommended_department if assessment else None,
        })
    return {"exported_at": datetime.now(timezone.utc).isoformat(), "count": len(exported), "records": exported}


def _opt_float(val: Any, field_name: str, row_idx: int) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Record #{row_idx}: invalid numeric value for '{field_name}'.") from exc
    return num


def _opt_int(val: Any, field_name: str, row_idx: int) -> Optional[int]:
    num = _opt_float(val, field_name, row_idx)
    return None if num is None else int(round(num))


@router.post("/import/patients")
def import_patients_json(
    records: List[Dict[str, Any]] = Body(...),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    if not isinstance(records, list) or len(records) == 0:
        raise HTTPException(status_code=422, detail="Provide a non-empty JSON array of synthetic patient intake records.")
    imported = 0
    for idx, rec in enumerate(records[:100], start=1):
        if not isinstance(rec, dict):
            raise HTTPException(status_code=422, detail=f"Record #{idx} must be a JSON object.")
        complaint = str(rec.get("chief_complaint") or "").strip()[:2000]
        if not complaint:
            continue
        p = Patient(
            patient_code=next_patient_code(db),
            display_name=str(rec.get("display_name") or f"Outpatient #{imported + 1}").strip()[:120],
            age=_opt_int(rec.get("age"), "age", idx),
            sex=str(rec.get("sex") or "unknown").lower()[:24],
            is_synthetic=True,
        )
        db.add(p)
        db.flush()
        intake = PatientIntakeRecord(
            patient_id=p.id,
            chief_complaint=complaint,
            detected_languages=detect_complaint_languages(complaint),
            symptom_duration_hours=_opt_float(rec.get("symptom_duration_hours"), "symptom_duration_hours", idx),
            systolic_bp=_opt_float(rec.get("systolic_bp"), "systolic_bp", idx),
            diastolic_bp=_opt_float(rec.get("diastolic_bp"), "diastolic_bp", idx),
            pulse_rate=_opt_float(rec.get("pulse_rate"), "pulse_rate", idx),
            temperature=_opt_float(rec.get("temperature"), "temperature", idx),
            temperature_unit=str(rec.get("temperature_unit") or "")[:16],
            spo2=_opt_float(rec.get("spo2"), "spo2", idx),
            known_conditions=str(rec.get("known_conditions") or "")[:1000],
            current_medications=str(rec.get("current_medications") or "")[:1000],
            additional_observations=str(rec.get("additional_observations") or "Imported patient record")[:2000],
        )
        db.add(intake)
        db.flush()
        result = run_triage_inference(rec)
        persist_triage_assessment(db, p, intake, result, actor_username=user.username, actor_role=user.role)
        imported += 1

    if imported == 0:
        raise HTTPException(status_code=422, detail="No valid records found (each record requires non-empty 'chief_complaint').")

    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="patients_batch_imported",
            entity_type="patient",
            entity_id="batch",
            after_state={"imported_count": imported},
            details=f"Imported {imported} synthetic patient intake records.",
        )
    )
    db.commit()
    return {"imported_count": imported}
