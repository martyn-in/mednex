"""Triage orchestration service combining the deterministic Clinical Safety Engine and calibrated ML models."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models import (
    AuditLog,
    EscalationAlert,
    Patient,
    PatientIntakeRecord,
    QueueEntry,
    TriageAssessment,
)
from backend.app.safety_engine import ClinicalSafetyEngine, SafetyEvaluationResult
from ml.metrics import bayes_optimal_predict, load_cost_matrix
from ml.text_features import MULTILINGUAL_CONCEPT_LEXICONS

logger = logging.getLogger(__name__)


class ModelRegistry:
    """Lazy-cached loader for serialized Joblib triage & department pipelines."""

    def __init__(self):
        self.h1_stack: Optional[Dict[str, Any]] = None
        self.triage_bundle: Optional[Dict[str, Any]] = None
        self.dept_bundle: Optional[Dict[str, Any]] = None
        self.manifest: Optional[Dict[str, Any]] = None
        self.cost_matrix: Optional[np.ndarray] = None
        self.loaded: bool = False

    def load(self, force: bool = False) -> None:
        if self.loaded and not force:
            return
        h1_path = settings.MODELS_DIR / "h1_stack.joblib"
        triage_path = settings.MODELS_DIR / "triage_model.joblib"
        dept_path = settings.MODELS_DIR / "dept_model.joblib"
        manifest_path = settings.MODELS_DIR / "model_manifest.json"
        if h1_path.exists():
            try:
                self.h1_stack = joblib.load(h1_path)
            except Exception as exc:
                logger.exception("Failed to load h1_stack model bundle from %s: %s", h1_path, exc)
                self.h1_stack = None
        else:
            self.h1_stack = None
        if triage_path.exists() and dept_path.exists():
            try:
                self.triage_bundle = joblib.load(triage_path)
                self.dept_bundle = joblib.load(dept_path)
            except Exception as exc:
                logger.exception("Failed to load triage/dept bundles: %s", exc)
                self.triage_bundle = None
                self.dept_bundle = None
        else:
            self.triage_bundle = None
            self.dept_bundle = None
        if manifest_path.exists():
            self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if settings.COST_MATRIX_PATH.exists():
            self.cost_matrix, _ = load_cost_matrix(settings.COST_MATRIX_PATH)
        self.loaded = True


model_registry = ModelRegistry()
safety_engine = ClinicalSafetyEngine()


def run_triage_inference(intake: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute deterministic safety layer FIRST, then calibrated ML inference & abstention check.
    Returns structured assessment payload without autonomous diagnoses or treatment advice.
    """
    t0 = time.perf_counter()
    model_registry.load()

    # Step 1: Deterministic Clinical Safety Engine ALWAYS executes BEFORE ML
    safety: SafetyEvaluationResult = safety_engine.evaluate(intake)

    # Step 2: ML inference (or clearly-labelled demo fallback if model files not trained yet)
    ml_level: Optional[int] = None
    ml_dept: Optional[str] = None
    calibrated_conf: Optional[float] = None
    prob_dist: Dict[str, float] = {}
    prob_margin: float = 0.0
    model_version = "untrained-demo-fallback"
    model_mode = "demo_heuristic_fallback"

    ml_detected_rf_codes: List[str] = []
    if model_registry.h1_stack is not None:
        from ml.h1_pipeline import _predict_raw_probabilities, _predict_triage_and_postprocess

        stack = model_registry.h1_stack
        row_df = pd.DataFrame([{
            "visit_id": "LIVE",
            "age_years": intake.get("age", 35),
            "age_months": intake.get("age_months"),
            "sex": intake.get("sex", "unknown"),
            "pregnant": intake.get("pregnant", ""),
            "arrival_mode": intake.get("arrival_mode", "walk-in"),
            "bp_systolic": intake.get("systolic_bp"),
            "bp_diastolic": intake.get("diastolic_bp"),
            "pulse_bpm": intake.get("pulse_rate"),
            "temp_c": (
                (float(intake["temperature"]) - 32.0) * 5.0 / 9.0
                if safety.validated_temp_c is None
                and str(intake.get("temperature_unit") or "").upper() in ("F", "°F")
                and intake.get("temperature") not in (None, "")
                else safety.validated_temp_c
            ),
            "temperature_unit": "C",
            "spo2_pct": intake.get("spo2"),
            "chief_complaint": intake.get("chief_complaint", ""),
            "known_conditions": intake.get("known_conditions", ""),
            "current_medications": intake.get("current_medications", ""),
            "additional_observations": intake.get("additional_observations", ""),
        }])
        raw_out = _predict_raw_probabilities(stack, row_df)
        params = stack.get("best_params", {"abstain_thr": 0.60, "emerg_thr": 0.14, "cost_weight": 20.0})
        post_df = _predict_triage_and_postprocess(
            row_df,
            raw_out["triage_probs"],
            raw_out["dept_probs"],
            raw_out["dept_classes"],
            raw_out["rf_probs"],
            raw_out["rf_classes"],
            raw_out["assess_probs"],
            stack.get("rf_thresholds", {}),
            abstain_threshold=params["abstain_thr"],
            emerg_prob_threshold=params["emerg_thr"],
            cost_weight=params["cost_weight"],
        )
        probs = raw_out["triage_probs"][0]
        classes = np.array([1, 2, 3, 4, 5], dtype=int)
        pred_lvl_str = str(post_df["triage_level"].iloc[0])
        ml_level = None if pred_lvl_str == "ABSTAIN" else int(pred_lvl_str)
        ml_dept = str(post_df["department"].iloc[0]) or "General Medicine"
        ml_rf_str = str(post_df["red_flags"].iloc[0] or "")
        ml_detected_rf_codes = [c for c in ml_rf_str.split(";") if c]

        prob_dist = {str(int(c)): round(float(p), 4) for c, p in zip(classes, probs)}
        sorted_p = np.sort(probs)
        calibrated_conf = round(float(sorted_p[-1]), 4)
        prob_margin = float(sorted_p[-1] - sorted_p[-2]) if len(sorted_p) > 1 else float(sorted_p[-1])
        model_version = str(stack.get("model_version", "mednex-h1-v2.1.0"))
        model_mode = "official_dataset_trained"
    elif model_registry.triage_bundle and model_registry.dept_bundle and model_registry.cost_matrix is not None:
        row_df = pd.DataFrame([{
            "age": intake.get("age"),
            "sex": intake.get("sex", "unknown"),
            "chief_complaint": intake.get("chief_complaint", ""),
            "symptom_duration_hours": intake.get("symptom_duration_hours"),
            "systolic_bp": intake.get("systolic_bp"),
            "diastolic_bp": intake.get("diastolic_bp"),
            "pulse_rate": intake.get("pulse_rate"),
            "temperature": intake.get("temperature"),
            "temperature_unit": intake.get("temperature_unit", ""),
            "spo2": intake.get("spo2"),
            "known_conditions": intake.get("known_conditions", ""),
            "current_medications": intake.get("current_medications", ""),
            "additional_observations": intake.get("additional_observations", ""),
        }])
        pre = model_registry.triage_bundle["preprocessor"]
        tri_clf = model_registry.triage_bundle["classifier"]
        dept_clf = model_registry.dept_bundle["classifier"]

        X_feat = pre.transform(row_df)
        probs = tri_clf.predict_proba(X_feat)[0]
        classes = np.asarray(tri_clf.classes_, dtype=int)
        ml_level = int(bayes_optimal_predict(probs.reshape(1, -1), model_registry.cost_matrix, classes)[0])
        dept_probs = dept_clf.predict_proba(X_feat)[0]
        dept_classes = dept_clf.classes_
        ml_dept = str(dept_classes[int(np.argmax(dept_probs))])

        prob_dist = {str(int(c)): round(float(p), 4) for c, p in zip(classes, probs)}
        sorted_p = np.sort(probs)
        calibrated_conf = round(float(sorted_p[-1]), 4)
        prob_margin = float(sorted_p[-1] - sorted_p[-2]) if len(sorted_p) > 1 else float(sorted_p[-1])

        model_version = str(model_registry.triage_bundle.get("model_version", "mednex-triage-v2.0.0"))
        is_official_ds = bool(model_registry.triage_bundle.get("is_official_dataset", False))
        model_mode = "official_dataset_trained" if is_official_ds else "synthetic_demo_trained"
    else:
        # Uncalibrated fallback only if joblib artifacts are missing; confidence explicitly withheld
        ml_dept = "General Medicine"
        ml_level = 4

    # Step 3: Reconcile Safety Override + Uncertainty Abstention
    reasons: List[str] = list(safety.reasons)
    abstained = False
    abstention_reason: Optional[str] = None
    preliminary_level: Optional[int] = None
    recommended_dept: Optional[str] = ml_dept or "General Medicine"
    requires_immediate = safety.requires_immediate_review

    min_conf = float(safety.abstention_policy.get("min_calibrated_confidence", 0.50))
    min_margin = float(safety.abstention_policy.get("min_probability_margin", 0.10))

    if safety.escalation_triggered:
        # Deterministic escalation rule overrides ML prediction when stricter or specified
        rule_lvl = safety.override_triage_level
        if ml_level is not None and rule_lvl is not None:
            preliminary_level = min(rule_lvl, ml_level)
        else:
            preliminary_level = rule_lvl
        if safety.override_department:
            recommended_dept = safety.override_department
        requires_immediate = True
        reasons.insert(
            0,
            f"Safety Gate Override ({safety.triggered_rule_id}): Deterministic clinical rule superseded ML scoring.",
        )
    elif safety.force_abstain_if_no_escalation:
        abstained = True
        abstention_reason = safety.abstention_reason
        preliminary_level = None
        requires_immediate = True
    elif model_mode == "official_dataset_trained":
        if ml_level is None:
            abstained = True
            abstention_reason = (
                "Insufficient or uninformative clinical intake details; "
                "Primer Section 7 requires direct nurse review (ABSTAIN)."
            )
            preliminary_level = None
            requires_immediate = True
            reasons.append(abstention_reason)
        else:
            preliminary_level = ml_level
            if ml_level in (1, 2):
                requires_immediate = True
    elif calibrated_conf is not None and (calibrated_conf < min_conf or prob_margin < min_margin):
        abstained = True
        abstention_reason = (
            f"Low calibrated model certainty (top probability {calibrated_conf:.1%}, margin {prob_margin:.1%}); "
            "model abstained to prevent unsafe automated prioritization."
        )
        preliminary_level = None
        requires_immediate = True
        reasons.append(abstention_reason)
    else:
        preliminary_level = ml_level

    # Add interpretable feature cues supporting the assessment
    complaint = str(intake.get("chief_complaint") or "")
    matched_concepts = [
        concept.replace("_", " ")
        for concept, kws in MULTILINGUAL_CONCEPT_LEXICONS.items()
        if any(kw in complaint.lower() for kw in kws)
    ]
    if matched_concepts:
        reasons.append(f"Multilingual complaint concepts identified: {', '.join(matched_concepts)}.")
    if safety.detected_languages:
        reasons.append(f"Complaint language/script detected: {', '.join(safety.detected_languages)}.")
    if safety.validated_temp_c is not None:
        reasons.append(f"Validated temperature: {safety.validated_temp_c:.1f} °C.")
    if ml_level is not None and calibrated_conf is not None and not safety.escalation_triggered:
        reasons.append(
            f"Cost-sensitive ML model ({model_mode}) calibrated probability {calibrated_conf:.1%} "
            f"for preliminary priority P{ml_level} -> {ml_dept}."
        )
    reasons.append(
        "Advisory notice: Preliminary triage support only. Confirmed clinician judgment is mandatory; no diagnosis or treatment is generated."
    )

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "preliminary_triage_level": preliminary_level,
        "recommended_department": recommended_dept,
        "ml_triage_level": ml_level,
        "ml_recommended_department": ml_dept,
        "calibrated_confidence": calibrated_conf,
        "probability_distribution": prob_dist,
        "detected_red_flags": list(dict.fromkeys(list(safety.detected_red_flags) + ml_detected_rf_codes)),
        "reasons": reasons,
        "missing_fields": safety.missing_fields,
        "invalid_fields": safety.invalid_fields,
        "escalation_triggered": safety.escalation_triggered,
        "triggered_rule_id": safety.triggered_rule_id,
        "triggered_rule_name": safety.triggered_rule_name,
        "abstained": abstained,
        "abstention_reason": abstention_reason,
        "requires_immediate_review": requires_immediate,
        "processing_time_ms": latency_ms,
        "model_version": model_version,
        "model_mode": model_mode,
        "rule_version": safety.rule_version,
        "rule_source": safety.rule_source,
        "is_official_rubric": safety.is_official_rubric,
        "clinical_validity_notice": safety.clinical_validity_notice,
        "detected_languages": safety.detected_languages,
        "is_preliminary": True,
    }


def next_token_number(db: Session) -> str:
    """Generate sequential OPD token number like OPD-101."""
    count = db.query(QueueEntry).count()
    candidate_num = 101 + count
    while db.query(QueueEntry).filter(QueueEntry.token_number == f"OPD-{candidate_num}").first():
        candidate_num += 1
    return f"OPD-{candidate_num}"


def next_patient_code(db: Session) -> str:
    """Generate unique synthetic patient identifier like MNX-2026-0001."""
    count = db.query(Patient).count() + 1
    while db.query(Patient).filter(Patient.patient_code == f"MNX-2026-{count:04d}").first():
        count += 1
    return f"MNX-2026-{count:04d}"


def persist_triage_assessment(
    db: Session,
    patient: Patient,
    intake_record: PatientIntakeRecord,
    result: Dict[str, Any],
    actor_username: str = "system",
    actor_role: str = "nurse",
    arrival_time: Optional[datetime] = None,
) -> Tuple[TriageAssessment, QueueEntry]:
    """Save TriageAssessment, QueueEntry, EscalationAlert(s), and AuditLog atomically."""
    assessment = TriageAssessment(
        patient_id=patient.id,
        intake_record_id=intake_record.id,
        preliminary_triage_level=result["preliminary_triage_level"],
        recommended_department=result["recommended_department"],
        ml_triage_level=result["ml_triage_level"],
        ml_recommended_department=result["ml_recommended_department"],
        calibrated_confidence=result["calibrated_confidence"],
        probability_distribution=result["probability_distribution"],
        detected_red_flags=result["detected_red_flags"],
        reasons=result["reasons"],
        missing_fields=result["missing_fields"],
        invalid_fields=[f"{x['field']}: {x['issue']}" for x in result["invalid_fields"]],
        escalation_triggered=result["escalation_triggered"],
        triggered_rule_id=result["triggered_rule_id"],
        triggered_rule_name=result["triggered_rule_name"],
        abstained=result["abstained"],
        abstention_reason=result["abstention_reason"],
        requires_immediate_review=result["requires_immediate_review"],
        processing_time_ms=result["processing_time_ms"],
        model_version=result["model_version"],
        model_mode=result["model_mode"],
        rule_version=result["rule_version"],
        rule_source=result["rule_source"],
        is_preliminary=True,
    )
    db.add(assessment)
    db.flush()

    queue_entry: Optional[QueueEntry] = None
    for attempt in range(5):
        token_num = next_token_number(db)
        candidate = QueueEntry(
            patient_id=patient.id,
            assessment_id=assessment.id,
            token_number=token_num,
            confirmed_priority=None,
            preliminary_priority=result["preliminary_triage_level"],
            recommended_department=result["recommended_department"] or "General Medicine",
            confirmed_department=None,
            status="awaiting_review",
            arrival_time=arrival_time or datetime.now(timezone.utc),
        )
        try:
            with db.begin_nested():
                db.add(candidate)
                db.flush()
            queue_entry = candidate
            break
        except IntegrityError:
            if attempt == 4:
                raise
    assert queue_entry is not None

    # Create explicit EscalationAlert for urgent escalation, abstention, or invalid vitals
    if result["escalation_triggered"]:
        db.add(
            EscalationAlert(
                patient_id=patient.id,
                assessment_id=assessment.id,
                rule_id=result["triggered_rule_id"],
                alert_type="rule_escalation",
                severity="critical" if (result["preliminary_triage_level"] or 5) == 1 else "high",
                message=(
                    f"{patient.patient_code} ({queue_entry.token_number}): {result['triggered_rule_name']} "
                    f"-> Preliminary P{result['preliminary_triage_level']} ({result['recommended_department']}). "
                    "Requires immediate clinician verification."
                ),
            )
        )
    elif result["invalid_fields"]:
        db.add(
            EscalationAlert(
                patient_id=patient.id,
                assessment_id=assessment.id,
                rule_id=None,
                alert_type="vital_contradiction",
                severity="warning",
                message=(
                    f"{patient.patient_code} ({queue_entry.token_number}): Invalid/contradictory vitals flagged "
                    f"({', '.join(x['field'] for x in result['invalid_fields'])}). Manual nurse re-check required."
                ),
            )
        )
    elif result["abstained"]:
        db.add(
            EscalationAlert(
                patient_id=patient.id,
                assessment_id=assessment.id,
                rule_id=None,
                alert_type="model_abstention",
                severity="high",
                message=(
                    f"{patient.patient_code} ({queue_entry.token_number}): AI model abstained "
                    f"({result['abstention_reason']}). Clinician priority assignment required."
                ),
            )
        )

    db.add(
        AuditLog(
            actor_username=actor_username,
            actor_role=actor_role,
            action="triage_assessed",
            entity_type="triage_assessment",
            entity_id=str(assessment.id),
            before_state=None,
            after_state={
                "patient_code": patient.patient_code,
                "token_number": queue_entry.token_number,
                "preliminary_triage_level": result["preliminary_triage_level"],
                "recommended_department": result["recommended_department"],
                "escalation_triggered": result["escalation_triggered"],
                "abstained": result["abstained"],
            },
            details=(
                f"Preliminary assessment generated in {result['processing_time_ms']} ms "
                f"(rule={result['triggered_rule_id'] or 'none'}, abstained={result['abstained']})."
            ),
        )
    )
    return assessment, queue_entry
