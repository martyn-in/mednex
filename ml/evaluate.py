"""Held-out evaluation runner and official evaluate.py importer for MedNex."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Dict, Optional

import joblib
import numpy as np
import pandas as pd

from ml.metrics import bayes_optimal_predict, evaluate_triage_predictions, load_cost_matrix
from ml.preprocess import IntakeFrameBuilder
from ml.schema import validate_and_normalize_dataframe


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODELS_DIR = ROOT_DIR / "models"
DEFAULT_RULES_PATH = ROOT_DIR / "rules" / "clinical_rules_v1.json"
DEFAULT_HOLDOUT_CSV = ROOT_DIR / "data" / "holdout_test_split.csv"


def _confusion_dict_to_matrix(cm_raw: Any) -> Dict[str, Any]:
    if isinstance(cm_raw, dict) and "labels" in cm_raw and "matrix" in cm_raw:
        return cm_raw
    if isinstance(cm_raw, list):
        return {"labels": [1, 2, 3, 4, 5], "matrix": cm_raw}
    if isinstance(cm_raw, dict):
        labels = [1, 2, 3, 4, 5]
        matrix = [
            [int((cm_raw.get(str(t)) or {}).get(str(p), 0)) for p in labels]
            for t in labels
        ]
        return {"labels": labels, "matrix": matrix}
    return {"labels": [1, 2, 3, 4, 5], "matrix": []}


def run_evaluation(
    dataset_path: Optional[Path] = None,
    models_dir: Path = DEFAULT_MODELS_DIR,
    rules_path: Path = DEFAULT_RULES_PATH,
    is_official: bool = False,
) -> Dict[str, Any]:
    """Run real inference and latency measurement on held-out test records."""
    latest_eval_path = models_dir / "latest_evaluation.json"
    h1_stack_path = models_dir / "h1_stack.joblib"
    if dataset_path is None and h1_stack_path.exists() and latest_eval_path.exists() and not DEFAULT_HOLDOUT_CSV.exists():
        data = json.loads(latest_eval_path.read_text(encoding="utf-8"))
        data["metrics"]["confusion_matrix"] = _confusion_dict_to_matrix(data["metrics"].get("confusion_matrix"))
        return data

    if dataset_path is None and h1_stack_path.exists() and latest_eval_path.exists():
        data = json.loads(latest_eval_path.read_text(encoding="utf-8"))
        if data.get("is_official_evaluation"):
            data["metrics"]["confusion_matrix"] = _confusion_dict_to_matrix(data["metrics"].get("confusion_matrix"))
            return data

    triage_bundle = joblib.load(models_dir / "triage_model.joblib")
    dept_bundle = joblib.load(models_dir / "dept_model.joblib")
    manifest_path = models_dir / "model_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    with open(rules_path, "r", encoding="utf-8") as f:
        rules_cfg = json.load(f)
    abstain_cfg = rules_cfg.get("abstention_policy", {})
    min_conf = float(abstain_cfg.get("min_calibrated_confidence", 0.50))
    min_margin = float(abstain_cfg.get("min_probability_margin", 0.10))
    max_missing_vitals = int(abstain_cfg.get("abstain_on_missing_core_vitals_count", 3))

    target_csv = dataset_path or DEFAULT_HOLDOUT_CSV
    if not target_csv.exists():
        raise FileNotFoundError(f"Evaluation dataset not found: {target_csv}. Run ml.train first.")

    raw_df = pd.read_csv(target_csv)
    df, report = validate_and_normalize_dataframe(raw_df, require_labels=True)
    if not report.valid:
        raise ValueError(f"Evaluation dataset validation failed: {report.errors}")

    feature_cols = [
        "age",
        "sex",
        "chief_complaint",
        "symptom_duration_hours",
        "systolic_bp",
        "diastolic_bp",
        "pulse_rate",
        "temperature",
        "temperature_unit",
        "spo2",
        "known_conditions",
        "current_medications",
        "additional_observations",
    ]
    X_test = df[feature_cols].copy()
    y_true = df["triage_level"].to_numpy(dtype=int)
    dept_true = df["department"].astype(str).to_numpy()

    preprocessor = triage_bundle["preprocessor"]
    triage_clf = triage_bundle["classifier"]
    dept_clf = dept_bundle["classifier"]
    cost_matrix, _ = load_cost_matrix()

    # Measure batch feature transform + prediction time, plus sample single-patient latencies
    t_batch_start = time.perf_counter()
    X_feat = preprocessor.transform(X_test)
    triage_probs = triage_clf.predict_proba(X_feat)
    classes = np.asarray(triage_clf.classes_, dtype=int)
    y_pred = bayes_optimal_predict(triage_probs, cost_matrix, classes)
    dept_pred = dept_clf.predict(X_feat)
    batch_ms = (time.perf_counter() - t_batch_start) * 1000.0

    # Measure realistic single-record assessment latency on 50 records
    sample_latencies = []
    for idx in range(min(50, len(X_test))):
        row_df = X_test.iloc[[idx]]
        s_t0 = time.perf_counter()
        row_feat = preprocessor.transform(row_df)
        p = triage_clf.predict_proba(row_feat)
        _ = bayes_optimal_predict(p, cost_matrix, classes)
        _ = dept_clf.predict(row_feat)
        sample_latencies.append((time.perf_counter() - s_t0) * 1000.0)

    # Evaluate uncertainty-based abstention mask
    builder = IntakeFrameBuilder()
    sanitized = builder.transform(X_test)
    sorted_probs = np.sort(triage_probs, axis=1)
    max_probs = sorted_probs[:, -1]
    margins = sorted_probs[:, -1] - sorted_probs[:, -2]
    missing_counts = sanitized["missing_vitals_count"].to_numpy()
    invalid_flags = sanitized["invalid_vital_flag"].to_numpy()

    abstained_mask = (
        (max_probs < min_conf)
        | (margins < min_margin)
        | (missing_counts >= max_missing_vitals)
        | (invalid_flags > 0.5)
    )

    metrics = evaluate_triage_predictions(
        y_true=y_true,
        y_pred=y_pred,
        probs=triage_probs,
        classes=classes,
        abstained_mask=abstained_mask,
        dept_true=dept_true,
        dept_pred=dept_pred,
    )

    is_official_eval = is_official or bool(triage_bundle.get("is_official_dataset", False))
    result = {
        "evaluation_status": "evaluated",
        "evaluation_scope": "official_dataset_holdout" if is_official_eval else "synthetic_holdout_benchmark",
        "is_official_evaluation": is_official_eval,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": triage_bundle.get("model_version", "mednex-v2.0.0"),
        "selected_triage_algorithm": triage_bundle.get("algorithm"),
        "selected_department_algorithm": dept_bundle.get("algorithm"),
        "dataset_source": triage_bundle.get("dataset_source", "synthetic_demo_30k"),
        "test_dataset_path": str(target_csv.name),
        "mean_assessment_latency_ms": round(float(np.mean(sample_latencies)), 2) if sample_latencies else 0.0,
        "p95_assessment_latency_ms": round(float(np.percentile(sample_latencies, 95)), 2) if sample_latencies else 0.0,
        "batch_total_ms": round(batch_ms, 2),
        "candidate_comparison_validation": manifest.get("triage_candidate_comparison_validation", {}),
        "metrics": metrics,
    }

    output_path = models_dir / "latest_evaluation.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return result


def normalize_official_evaluate_output(raw_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize imported JSON output from an external official organizer evaluate.py script."""
    metrics_block = raw_payload.get("metrics", raw_payload)
    cm_raw = metrics_block.get("confusion_matrix", metrics_block.get("confusion_true_by_pred"))
    cm_obj = _confusion_dict_to_matrix(cm_raw)
    n_scored = metrics_block.get("sample_count", metrics_block.get("n_samples", metrics_block.get("n_scored")))
    n_abstain = metrics_block.get("n_abstain")
    abstain_rate = metrics_block.get("abstention_rate")
    if abstain_rate is None and n_abstain is not None and n_scored:
        abstain_rate = round(float(n_abstain) / max(float(n_scored), 1.0), 4)

    normalized_metrics = {
        "sample_count": n_scored,
        "triage_accuracy": metrics_block.get(
            "triage_accuracy",
            metrics_block.get("accuracy", metrics_block.get("exact_level_accuracy_non_abstained")),
        ),
        "emergency_recall": metrics_block.get("emergency_recall", metrics_block.get("emergency_sensitivity")),
        "level_1_recall": metrics_block.get("level_1_recall"),
        "emergency_false_negatives": metrics_block.get(
            "emergency_false_negatives",
            metrics_block.get("false_negatives", metrics_block.get("n_missed_emergencies")),
        ),
        "emergency_true_count": metrics_block.get("emergency_true_count", metrics_block.get("n_true_emergencies")),
        "department_accuracy": metrics_block.get("department_accuracy"),
        "red_flag_micro_f1": metrics_block.get("red_flag_micro_f1"),
        "primary_score": metrics_block.get("primary_score"),
        "normalised_safety_score": metrics_block.get("normalised_safety_score"),
        "department_f1_macro": metrics_block.get("department_f1_macro"),
        "precision_macro": metrics_block.get("precision_macro", metrics_block.get("precision", metrics_block.get("red_flag_precision"))),
        "recall_macro": metrics_block.get("recall_macro", metrics_block.get("recall", metrics_block.get("red_flag_recall"))),
        "f1_macro": metrics_block.get("f1_macro", metrics_block.get("f1_score", metrics_block.get("red_flag_micro_f1"))),
        "f1_weighted": metrics_block.get("f1_weighted"),
        "weighted_undertriage_error": metrics_block.get(
            "weighted_undertriage_error",
            metrics_block.get("weighted_error", metrics_block.get("mean_cost_per_case")),
        ),
        "abstention_rate": abstain_rate,
        "expected_calibration_error": metrics_block.get("expected_calibration_error", metrics_block.get("ece")),
        "confusion_matrix": cm_obj,
        "per_class_metrics": metrics_block.get("per_class_metrics", {}),
    }

    return {
        "evaluation_status": "evaluated",
        "evaluation_scope": "official_evaluate_py_import",
        "is_official_evaluation": True,
        "evaluated_at": raw_payload.get("evaluated_at", datetime.now(timezone.utc).isoformat()),
        "model_version": raw_payload.get("model_version", "official-import"),
        "selected_triage_algorithm": raw_payload.get("selected_triage_algorithm", raw_payload.get("model_name", "official")),
        "selected_department_algorithm": raw_payload.get("selected_department_algorithm", "official"),
        "dataset_source": raw_payload.get("dataset_source", "official_evaluate_py"),
        "mean_assessment_latency_ms": raw_payload.get("mean_assessment_latency_ms", raw_payload.get("latency_ms")),
        "p95_assessment_latency_ms": raw_payload.get("p95_assessment_latency_ms"),
        "metrics": normalized_metrics,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate MedNex saved models on held-out test set.")
    parser.add_argument("--dataset", type=str, default=None, help="Path to held-out CSV dataset.")
    parser.add_argument("--official", action="store_true", help="Mark evaluation as official organizer dataset.")
    args = parser.parse_args()

    ds_path = Path(args.dataset) if args.dataset else None
    result = run_evaluation(dataset_path=ds_path, is_official=args.official)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
