"""Reproducible cost-sensitive, calibrated ML training pipeline for MedNex OPD triage."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.frozen import FrozenEstimator
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

from ml.metrics import bayes_optimal_predict, evaluate_triage_predictions, load_cost_matrix
from ml.preprocess import build_feature_preprocessor
from ml.schema import validate_and_normalize_dataframe
from ml.synthetic_generator import generate_synthetic_dataset


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = ROOT_DIR / "data"
DEFAULT_MODELS_DIR = ROOT_DIR / "models"
DEFAULT_OFFICIAL_CSV = DEFAULT_DATA_DIR / "official_opd_records.csv"
DEFAULT_SYNTHETIC_CSV = DEFAULT_DATA_DIR / "synthetic_opd_30000.csv"


def train_and_select_models(
    dataset_path: Path | None = None,
    is_official: bool = False,
    models_dir: Path = DEFAULT_MODELS_DIR,
    data_dir: Path = DEFAULT_DATA_DIR,
    seed: int = 42,
    n_synthetic: int = 30000,
) -> Dict[str, Any]:
    """
    Train, compare, calibrate, and serialize MedNex triage & department models.
    Never touches the held-out test split during training, calibration, or model selection.
    """
    t0 = time.perf_counter()
    data_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    if dataset_path is not None and dataset_path.exists():
        raw_df = pd.read_csv(dataset_path)
        dataset_source = "official_dataset" if is_official else f"custom_dataset:{dataset_path.name}"
    elif DEFAULT_OFFICIAL_CSV.exists():
        raw_df = pd.read_csv(DEFAULT_OFFICIAL_CSV)
        dataset_source = "official_dataset"
        is_official = True
    else:
        raw_df = generate_synthetic_dataset(n_records=n_synthetic, seed=seed, output_path=DEFAULT_SYNTHETIC_CSV)
        dataset_source = "synthetic_demo_30k"
        is_official = False

    df, schema_report = validate_and_normalize_dataframe(raw_df, require_labels=True)
    if not schema_report.valid:
        raise ValueError(f"Dataset schema validation failed: {schema_report.errors}")

    # Drop non-feature origin/ID metadata so model cannot learn synthetic metadata shortcuts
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
    X = df[feature_cols].copy()
    y_triage = df["triage_level"].to_numpy(dtype=int)
    y_dept = df["department"].astype(str).to_numpy()

    # Stratify jointly by triage_level and department when counts permit
    joint_strata = df["triage_level"].astype(str) + "__" + df["department"].astype(str)
    strata_counts = joint_strata.value_counts()
    strat_col = joint_strata if (strata_counts >= 5).all() else df["triage_level"]

    # 3-way split: 60% train, 20% validation/calibration, 20% strictly untouched test
    X_train_val, X_test, y_tri_tv, y_tri_test, y_dept_tv, y_dept_test, strat_tv, _ = train_test_split(
        X, y_triage, y_dept, strat_col,
        test_size=0.20,
        random_state=seed,
        stratify=strat_col,
    )

    strat_tv_counts = pd.Series(strat_tv).value_counts()
    strat_tv_clean = strat_tv if (strat_tv_counts >= 4).all() else y_tri_tv

    X_train, X_val, y_tri_train, y_tri_val, y_dept_train, y_dept_val = train_test_split(
        X_train_val, y_tri_tv, y_dept_tv,
        test_size=0.25,  # 0.25 of 0.80 = 0.20 overall
        random_state=seed,
        stratify=strat_tv_clean,
    )

    # Save held-out test split exclusively for separate ml/evaluate.py evaluation
    test_export = X_test.copy()
    test_export["triage_level"] = y_tri_test
    test_export["department"] = y_dept_test
    test_split_path = data_dir / "holdout_test_split.csv"
    test_export.to_csv(test_split_path, index=False)

    # Fit leak-free feature preprocessor ONLY on training fold
    preprocessor = build_feature_preprocessor()
    X_train_feat = preprocessor.fit_transform(X_train)
    X_val_feat = preprocessor.transform(X_val)

    cost_matrix, cost_cfg = load_cost_matrix()
    # Moderate emergency-aware class weights prior to Platt probability calibration;
    # Bayes minimum expected cost decoding applies the full 20x cost matrix on calibrated posteriors.
    triage_class_weights = {1: 4.0, 2: 3.0, 3: 1.2, 4: 1.0, 5: 1.0}

    candidates = {
        "logistic_regression": LogisticRegression(
            max_iter=500,
            C=1.5,
            class_weight=triage_class_weights,
            random_state=seed,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=120,
            max_depth=24,
            min_samples_leaf=3,
            class_weight=triage_class_weights,
            n_jobs=-1,
            random_state=seed,
        ),
    }

    triage_comparison: Dict[str, Any] = {}
    calibrated_triage_models: Dict[str, Any] = {}

    for name, base_clf in candidates.items():
        fit_start = time.perf_counter()
        base_clf.fit(X_train_feat, y_tri_train)
        cal_clf = CalibratedClassifierCV(FrozenEstimator(base_clf), method="sigmoid")
        cal_clf.fit(X_val_feat, y_tri_val)
        fit_secs = round(time.perf_counter() - fit_start, 2)

        val_probs = cal_clf.predict_proba(X_val_feat)
        val_pred_bayes = bayes_optimal_predict(val_probs, cost_matrix, cal_clf.classes_)
        val_metrics = evaluate_triage_predictions(
            y_true=y_tri_val,
            y_pred=val_pred_bayes,
            probs=val_probs,
            classes=cal_clf.classes_,
        )
        triage_comparison[name] = {
            "train_seconds": fit_secs,
            "validation_weighted_undertriage_error": val_metrics["weighted_undertriage_error"],
            "validation_emergency_recall": val_metrics["emergency_recall"],
            "validation_emergency_false_negatives": val_metrics["emergency_false_negatives"],
            "validation_accuracy": val_metrics["triage_accuracy"],
            "validation_f1_macro": val_metrics["f1_macro"],
            "validation_ece": val_metrics["expected_calibration_error"],
        }
        calibrated_triage_models[name] = cal_clf

    # Select winning triage classifier by lowest weighted under-triage error, then highest emergency recall
    winner_triage_name = min(
        triage_comparison.keys(),
        key=lambda k: (
            triage_comparison[k]["validation_weighted_undertriage_error"],
            -triage_comparison[k]["validation_emergency_recall"],
        ),
    )
    winner_triage_clf = calibrated_triage_models[winner_triage_name]

    # Train and compare Department Classification candidates
    dept_candidates = {
        "logistic_regression": LogisticRegression(
            max_iter=500,
            C=2.0,
            class_weight="balanced",
            random_state=seed,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=120,
            max_depth=24,
            min_samples_leaf=3,
            class_weight="balanced",
            n_jobs=-1,
            random_state=seed,
        ),
    }

    dept_comparison: Dict[str, Any] = {}
    calibrated_dept_models: Dict[str, Any] = {}

    for name, base_dept_clf in dept_candidates.items():
        base_dept_clf.fit(X_train_feat, y_dept_train)
        cal_dept = CalibratedClassifierCV(FrozenEstimator(base_dept_clf), method="sigmoid")
        cal_dept.fit(X_val_feat, y_dept_val)
        dept_pred = cal_dept.predict(X_val_feat)
        dept_comparison[name] = {
            "validation_accuracy": round(float(accuracy_score(y_dept_val, dept_pred)), 4),
            "validation_f1_macro": round(float(f1_score(y_dept_val, dept_pred, average="macro", zero_division=0)), 4),
        }
        calibrated_dept_models[name] = cal_dept

    winner_dept_name = max(
        dept_comparison.keys(),
        key=lambda k: (
            dept_comparison[k]["validation_f1_macro"],
            dept_comparison[k]["validation_accuracy"],
        ),
    )
    winner_dept_clf = calibrated_dept_models[winner_dept_name]

    # Package preprocessor + calibrated classifier bundles cleanly with Joblib
    triage_bundle = {
        "model_version": "mednex-triage-v2.0.0",
        "algorithm": winner_triage_name,
        "preprocessor": preprocessor,
        "classifier": winner_triage_clf,
        "classes": winner_triage_clf.classes_.tolist(),
        "cost_matrix_version": cost_cfg["version"],
        "is_official_dataset": is_official,
        "dataset_source": dataset_source,
    }
    dept_bundle = {
        "model_version": "mednex-dept-v2.0.0",
        "algorithm": winner_dept_name,
        "preprocessor": preprocessor,
        "classifier": winner_dept_clf,
        "classes": winner_dept_clf.classes_.tolist(),
        "is_official_dataset": is_official,
        "dataset_source": dataset_source,
    }

    joblib.dump(triage_bundle, models_dir / "triage_model.joblib", compress=3)
    joblib.dump(dept_bundle, models_dir / "dept_model.joblib", compress=3)

    manifest = {
        "model_version": "mednex-v2.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "total_duration_seconds": round(time.perf_counter() - t0, 2),
        "dataset_source": dataset_source,
        "is_official_dataset": is_official,
        "record_count": len(df),
        "splits": {
            "train_count": len(X_train),
            "validation_calibration_count": len(X_val),
            "holdout_test_count": len(X_test),
            "holdout_test_path": str(test_split_path.relative_to(ROOT_DIR)),
        },
        "departments": schema_report.departments_found,
        "triage_distribution": schema_report.triage_distribution,
        "selected_triage_model": winner_triage_name,
        "triage_candidate_comparison_validation": triage_comparison,
        "selected_department_model": winner_dept_name,
        "department_candidate_comparison_validation": dept_comparison,
        "optimization_objective": "Bayes minimum expected asymmetric cost (~20x emergency under-triage penalty)",
        "calibration_method": "sigmoid (Platt scaling on held-out validation fold)",
    }

    with open(models_dir / "model_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Train MedNex OPD triage & department ML models.")
    parser.add_argument("--dataset", type=str, default=None, help="Path to CSV dataset.")
    parser.add_argument("--official", action="store_true", help="Mark dataset as official organizer data.")
    parser.add_argument("--n-synthetic", type=int, default=30000, help="Synthetic records count when official dataset absent.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    args = parser.parse_args()

    ds_path = Path(args.dataset) if args.dataset else None
    manifest = train_and_select_models(
        dataset_path=ds_path,
        is_official=args.official,
        seed=args.seed,
        n_synthetic=args.n_synthetic,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
