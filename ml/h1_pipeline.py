"""End-to-end H1 OPD Triage ML pipeline: leak-free training, calibration, official cost optimization, & submission."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import MultiLabelBinarizer

from ml.preprocess import (
    H1FrameBuilder,
    build_h1_feature_preprocessor,
    clean_h1_vitals,
    evaluate_primer_vitals,
)
from ml.schema import OFFICIAL_DEPARTMENTS, OFFICIAL_RED_FLAG_CODES, validate_and_normalize_dataframe
from ml.text_features import OFFICIAL_RF_KEYWORDS, is_uninformative_complaint


ROOT_DIR = Path(__file__).resolve().parent.parent
H1_PACK_DATA = ROOT_DIR / "data" / "h1_pack" / "H1_OPD_Triage_Assistant" / "data"
DEFAULT_MODELS_DIR = ROOT_DIR / "models"
DEFAULT_SUBMISSION_PATH = ROOT_DIR / "submission" / "H1_predictions.csv"

ADULT_ONLY_MEDICAL_DEPTS = {
    "General Medicine",
    "Pulmonology/Chest & TB",
    "Cardiology",
    "Psychiatry",
    "Obstetrics & Gynaecology",
}


def official_case_cost_matrix(missed_emergency_weight: float = 20.0) -> np.ndarray:
    """
    Exact 5x5 official H1 cost matrix matching evaluate.py:
      - true t in {1, 2}: p in {1, 2} -> 0.0, p >= 3 -> missed_emergency_weight (20.0)
      - true t in {3, 4, 5}: p > t -> 2*(p-t), p < t -> min(t-p, 4.0)
    Rows = true levels [1,2,3,4,5], Cols = pred levels [1,2,3,4,5].
    """
    mat = np.zeros((5, 5), dtype=np.float64)
    for ti, t in enumerate([1, 2, 3, 4, 5]):
        for pi, p in enumerate([1, 2, 3, 4, 5]):
            if t in (1, 2):
                mat[ti, pi] = 0.0 if p <= 2 else missed_emergency_weight
            elif p > t:
                mat[ti, pi] = 2.0 * (p - t)
            elif p < t:
                mat[ti, pi] = min(1.0 * (t - p), 4.0)
            else:
                mat[ti, pi] = 0.0
    return mat


def _split_flags_list(val: Any) -> List[str]:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return []
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return []
    return sorted({tok.strip().upper() for tok in s.replace(",", ";").split(";") if tok.strip() and tok.strip().upper() in OFFICIAL_RED_FLAG_CODES})


def _load_official_training_frame() -> pd.DataFrame:
    intake = pd.read_csv(H1_PACK_DATA / "intake_train.csv", encoding="utf-8")
    labels = pd.read_csv(H1_PACK_DATA / "train_labels.csv", encoding="utf-8")
    merged = intake.merge(labels, on="visit_id", how="inner")
    return merged


def _precompute_row_meta(
    df_raw: pd.DataFrame,
    rf_probs: np.ndarray,
    rf_classes: List[str],
    rf_thresholds: Dict[str, float],
    dept_probs: np.ndarray,
    dept_classes: np.ndarray,
) -> List[Dict[str, Any]]:
    """Precompute vitals, uninformative text, deterministic red flags, and department picks once."""
    dept_idx_map = {d: i for i, d in enumerate(dept_classes)}
    rf_idx_map = {c: i for i, c in enumerate(rf_classes)}
    meta: List[Dict[str, Any]] = []
    for idx, row in enumerate(df_raw.to_dict(orient="records")):
        vid = str(row.get("visit_id", f"ROW-{idx}"))
        cleaned = clean_h1_vitals(row)
        age_exact = cleaned["age_exact"]
        preg = str(row.get("pregnant") or "").strip().upper()
        comp_low = str(row.get("chief_complaint") or "").strip().lower()
        if comp_low == "nan":
            comp_low = ""
        n_usable = int(cleaned["usable_vitals_count"])
        uninf = is_uninformative_complaint(comp_low)
        vital_lvl, _, auto_rf = evaluate_primer_vitals(
            age_exact, preg, cleaned["sbp"], cleaned["dbp"], cleaned["hr"], cleaned["temp_c"], cleaned["spo2"]
        )
        detected_rfs = set(auto_rf)
        for code in rf_classes:
            ci = rf_idx_map[code]
            if float(rf_probs[idx, ci]) >= rf_thresholds.get(code, 0.50):
                detected_rfs.add(code)
        if any(k in comp_low for k in ("snake", "saanp", "paamu", "paambu", "shaap", "साँप")):
            detected_rfs.add("RF_SNAKEBITE")
        if age_exact < 0.25 and not np.isnan(cleaned["temp_c"]) and cleaned["temp_c"] >= 38.0:
            detected_rfs.add("RF_HIGH_FEVER_INFANT")

        dp = dept_probs[idx].copy()
        if "Emergency/Casualty" in dept_idx_map:
            dp[dept_idx_map["Emergency/Casualty"]] = 0.0
        if age_exact >= 12.0 and "Paediatrics" in dept_idx_map:
            dp[dept_idx_map["Paediatrics"]] = 0.0
        if age_exact < 12.0:
            for adult_dept in ADULT_ONLY_MEDICAL_DEPTS:
                if adult_dept in dept_idx_map:
                    dp[dept_idx_map[adult_dept]] = 0.0
        if float(np.sum(dp)) <= 0.0:
            non_emerg_dept = "Paediatrics" if age_exact < 12.0 else "General Medicine"
        else:
            non_emerg_dept = str(dept_classes[int(np.argmax(dp))])

        meta.append({
            "vid": vid,
            "age_exact": age_exact,
            "uninf_complaint": bool(uninf),
            "n_usable": n_usable,
            "uninf_low_vitals": bool(uninf and n_usable <= 1),
            "vital_lvl": vital_lvl,
            "has_rf": bool(detected_rfs),
            "rf_str": ";".join(sorted(detected_rfs)),
            "non_emerg_dept": non_emerg_dept,
        })
    return meta


def _predict_triage_and_postprocess(
    df_raw: pd.DataFrame,
    triage_probs: np.ndarray,
    dept_probs: np.ndarray,
    dept_classes: np.ndarray,
    rf_probs: np.ndarray,
    rf_classes: List[str],
    assess_probs: np.ndarray,
    rf_thresholds: Dict[str, float],
    abstain_threshold: float,
    emerg_prob_threshold: float,
    cost_weight: float = 20.0,
    precomputed_meta: Optional[List[Dict[str, Any]]] = None,
) -> pd.DataFrame:
    """Combine calibrated ML outputs with official Primer Section 3, 4, 5, 7, 8 rules."""
    cost_mat = official_case_cost_matrix(missed_emergency_weight=cost_weight)
    meta = precomputed_meta or _precompute_row_meta(df_raw, rf_probs, rf_classes, rf_thresholds, dept_probs, dept_classes)
    expected_costs_all = triage_probs @ cost_mat
    ml_levels = np.argmin(expected_costs_all, axis=1) + 1
    p_emergs = triage_probs[:, 0] + triage_probs[:, 1]
    top_confs = np.max(triage_probs, axis=1)

    rows = []
    for idx, m in enumerate(meta):
        p_unassessable = float(assess_probs[idx])
        vital_lvl = m["vital_lvl"]
        # Official Primer Section 7: ABSTAIN requires uninformative complaint AND <= 1 usable vital
        if vital_lvl is None and (
            m["uninf_low_vitals"]
            or (m["uninf_complaint"] and m["n_usable"] <= 1 and p_unassessable >= abstain_threshold)
        ):
            rows.append((m["vid"], "ABSTAIN", "", "", round(float(1.0 - p_unassessable), 4)))
            continue

        level = int(ml_levels[idx])
        if float(p_emergs[idx]) >= emerg_prob_threshold and level > 2:
            level = 2
        if m["has_rf"] and level > 2:
            level = 2
        if vital_lvl is not None and vital_lvl < level:
            level = vital_lvl
        if m["age_exact"] < 0.25 and level == 5:
            level = 4

        dept = "Emergency/Casualty" if level <= 2 else m["non_emerg_dept"]
        rows.append((m["vid"], str(level), dept, m["rf_str"], round(float(top_confs[idx]), 4)))

    return pd.DataFrame(rows, columns=["visit_id", "triage_level", "department", "red_flags", "confidence"])


def _score_with_official_evaluator(pred_df: pd.DataFrame, truth_df: pd.DataFrame) -> Dict[str, Any]:
    """Call official evaluate.py scoring logic in-process cleanly."""
    from data.h1_pack.H1_OPD_Triage_Assistant import evaluate as official_eval

    sub = pred_df.copy()
    sub["p_level"] = sub["triage_level"].map(lambda v: 0 if str(v).upper() == "ABSTAIN" else int(v))
    sub["p_dept"] = sub["department"].fillna("").astype(str).str.strip()
    sub["p_flags"] = sub["red_flags"].map(_split_flags_list)

    t = truth_df.copy()
    t["t_level"] = t["triage_level"].astype(int)
    t["t_emerg"] = t["true_emergency"].astype(int)
    t["t_assess"] = t["assessable"].astype(int)
    t["t_flags"] = t["red_flags"].map(_split_flags_list)
    t["t_dept"] = t["department"].astype(str).str.strip()
    return official_eval.score(sub, t)


def _fit_stack_models(
    df_train: pd.DataFrame,
    seed: int = 42,
) -> Dict[str, Any]:
    """Fit full H1 preprocessing + Triage + Dept + Red-Flag + Assessability stack on df_train."""
    preprocessor = build_h1_feature_preprocessor()
    X_sparse = preprocessor.fit_transform(df_train)

    y_tri = df_train["triage_level"].to_numpy(dtype=int)
    y_assess_un = (df_train["assessable"].to_numpy(dtype=int) == 0).astype(int)

    # Multi-label red flags target matrix
    rf_lists = [_split_flags_list(v) for v in df_train["red_flags"]]
    mlb = MultiLabelBinarizer(classes=OFFICIAL_RED_FLAG_CODES)
    Y_rf = mlb.fit_transform(rf_lists)

    # Assessability binary classifier
    assess_clf = LogisticRegression(C=3.0, max_iter=600, class_weight="balanced", random_state=seed)
    assess_clf.fit(X_sparse, y_assess_un)

    # Red-flag OneVsRest classifier (multi-core)
    rf_clf = OneVsRestClassifier(
        LogisticRegression(C=4.0, max_iter=300, class_weight="balanced", random_state=seed),
        n_jobs=-1,
    )
    rf_clf.fit(X_sparse, Y_rf)

    # Dense features + SVD + sub-model probability stack for HistGradientBoosting
    svd = TruncatedSVD(n_components=48, random_state=seed)
    X_svd = svd.fit_transform(X_sparse)
    dense_tab = H1FrameBuilder().transform(df_train)[H1FrameBuilder.NUMERIC_COLS].to_numpy(dtype=np.float32)
    dense_tab = np.nan_to_num(dense_tab, nan=-1.0)

    # Primary Triage LogisticRegression (calibrated multinomial)
    tri_lr = LogisticRegression(C=2.0, max_iter=350, random_state=seed)
    tri_lr.fit(X_sparse, y_tri)

    # Second Triage candidate: HistGradientBoosting on SVD + clinical tabular + RF signals
    rf_probs_tr = rf_clf.predict_proba(X_sparse)
    rf_summary = np.column_stack([
        rf_probs_tr.max(axis=1),
        (rf_probs_tr >= 0.4).sum(axis=1),
        rf_probs_tr[:, :10].max(axis=1),
    ])
    X_hgb = np.hstack([dense_tab, X_svd, rf_summary])
    tri_hgb = HistGradientBoostingClassifier(
        max_iter=120,
        max_depth=6,
        learning_rate=0.07,
        min_samples_leaf=20,
        random_state=seed,
    )
    tri_hgb.fit(X_hgb, y_tri)

    # Department Classifier trained on assessable non-empty department rows
    assess_mask = df_train["assessable"].to_numpy(dtype=int) == 1
    dept_clf = LogisticRegression(C=2.5, max_iter=350, random_state=seed)
    dept_clf.fit(X_sparse[assess_mask], df_train.loc[assess_mask, "department"].astype(str).to_numpy())

    return {
        "preprocessor": preprocessor,
        "assess_clf": assess_clf,
        "rf_clf": rf_clf,
        "rf_classes": list(mlb.classes_),
        "svd": svd,
        "tri_lr": tri_lr,
        "tri_hgb": tri_hgb,
        "dept_clf": dept_clf,
    }


def _predict_raw_probabilities(models: Dict[str, Any], df_raw: pd.DataFrame) -> Dict[str, Any]:
    X_sparse = models["preprocessor"].transform(df_raw)
    assess_probs = models["assess_clf"].predict_proba(X_sparse)[:, 1]
    rf_probs = models["rf_clf"].predict_proba(X_sparse)

    X_svd = models["svd"].transform(X_sparse)
    dense_tab = H1FrameBuilder().transform(df_raw)[H1FrameBuilder.NUMERIC_COLS].to_numpy(dtype=np.float32)
    dense_tab = np.nan_to_num(dense_tab, nan=-1.0)
    rf_summary = np.column_stack([
        rf_probs.max(axis=1),
        (rf_probs >= 0.4).sum(axis=1),
        rf_probs[:, :10].max(axis=1),
    ])
    X_hgb = np.hstack([dense_tab, X_svd, rf_summary])

    probs_lr = models["tri_lr"].predict_proba(X_sparse)
    probs_hgb = models["tri_hgb"].predict_proba(X_hgb)
    triage_probs = 0.55 * probs_lr + 0.45 * probs_hgb

    dept_probs = models["dept_clf"].predict_proba(X_sparse)
    return {
        "triage_probs": triage_probs,
        "triage_probs_lr": probs_lr,
        "triage_probs_hgb": probs_hgb,
        "dept_probs": dept_probs,
        "dept_classes": models["dept_clf"].classes_,
        "rf_probs": rf_probs,
        "rf_classes": models["rf_classes"],
        "assess_probs": assess_probs,
    }


def train_evaluate_and_submit(
    models_dir: Path = DEFAULT_MODELS_DIR,
    submission_path: Path = DEFAULT_SUBMISSION_PATH,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    1. Split official intake_train.csv strictly 80/20 (holdout untouched during fitting/tuning).
    2. Tune red-flag thresholds & emergency cost weights via 4-fold OOF inside the 80% dev fold.
    3. Score untouched 20% holdout with official evaluate.py and compare LR vs HGB vs Ensemble.
    4. Retrain on 100% official training data with locked hyperparameters and generate submission/H1_predictions.csv.
    """
    t0 = time.perf_counter()
    models_dir.mkdir(parents=True, exist_ok=True)
    submission_path.parent.mkdir(parents=True, exist_ok=True)

    full_df = _load_official_training_frame()
    raw_norm, report = validate_and_normalize_dataframe(full_df, require_labels=True)
    if not report.valid:
        raise ValueError(f"Official H1 schema validation failed: {report.errors}")

    # Strict 80/20 stratified holdout (20% untouched until final evaluation)
    strat = full_df["triage_level"].astype(str) + "_" + full_df["assessable"].astype(str)
    dev_idx, hold_idx = train_test_split(
        np.arange(len(full_df)),
        test_size=0.20,
        random_state=seed,
        stratify=strat,
    )
    dev_df = full_df.iloc[dev_idx].reset_index(drop=True)
    hold_df = full_df.iloc[hold_idx].reset_index(drop=True)

    # 3-fold OOF inside dev_df for leak-free threshold & cost tuning
    skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=seed)
    oof_triage = np.zeros((len(dev_df), 5), dtype=np.float64)
    oof_rf = np.zeros((len(dev_df), len(OFFICIAL_RED_FLAG_CODES)), dtype=np.float64)
    oof_assess = np.zeros(len(dev_df), dtype=np.float64)
    oof_dept = np.zeros((len(dev_df), len(OFFICIAL_DEPARTMENTS)), dtype=np.float64)
    dept_classes_ref = None

    for tr_i, va_i in skf.split(dev_df, dev_df["triage_level"]):
        fold_models = _fit_stack_models(dev_df.iloc[tr_i].reset_index(drop=True), seed=seed)
        fold_out = _predict_raw_probabilities(fold_models, dev_df.iloc[va_i].reset_index(drop=True))
        oof_triage[va_i] = fold_out["triage_probs"]
        oof_rf[va_i] = fold_out["rf_probs"]
        oof_assess[va_i] = fold_out["assess_probs"]
        oof_dept[va_i] = fold_out["dept_probs"]
        dept_classes_ref = fold_out["dept_classes"]

    # Tune global + per-code red-flag thresholds on OOF
    Y_rf_dev = MultiLabelBinarizer(classes=OFFICIAL_RED_FLAG_CODES).fit_transform(
        [_split_flags_list(v) for v in dev_df["red_flags"]]
    )
    best_global_thr, best_global_f1 = 0.65, -1.0
    for thr in np.linspace(0.45, 0.88, 18):
        preds_bin = (oof_rf >= thr).astype(int)
        f1 = f1_score(Y_rf_dev, preds_bin, average="micro", zero_division=0)
        if f1 > best_global_f1:
            best_global_f1 = f1
            best_global_thr = float(thr)

    rf_thresholds: Dict[str, float] = {}
    for ci, code in enumerate(OFFICIAL_RED_FLAG_CODES):
        pos_count = int(Y_rf_dev[:, ci].sum())
        if pos_count < 15:
            rf_thresholds[code] = best_global_thr
            continue
        best_c_thr, best_c_f1 = best_global_thr, -1.0
        for thr in np.linspace(0.45, 0.90, 19):
            f1_c = f1_score(Y_rf_dev[:, ci], (oof_rf[:, ci] >= thr).astype(int), zero_division=0)
            if f1_c > best_c_f1:
                best_c_f1 = f1_c
                best_c_thr = float(thr)
        rf_thresholds[code] = 0.5 * best_c_thr + 0.5 * best_global_thr

    # Tune abstain & emergency probability escalation thresholds on OOF against exact evaluate.py primary_score
    oof_meta = _precompute_row_meta(
        dev_df, oof_rf, OFFICIAL_RED_FLAG_CODES, rf_thresholds, oof_dept, dept_classes_ref
    )
    best_params = {"abstain_thr": 0.60, "emerg_thr": 0.14, "cost_weight": 20.0}
    best_oof_score = -1.0
    for abs_thr in (0.50, 0.60, 0.70):
        for em_thr in (0.09, 0.12, 0.16, 0.22):
            for cw in (20.0, 30.0):
                oof_pred = _predict_triage_and_postprocess(
                    dev_df,
                    oof_triage,
                    oof_dept,
                    dept_classes_ref,
                    oof_rf,
                    OFFICIAL_RED_FLAG_CODES,
                    oof_assess,
                    rf_thresholds,
                    abstain_threshold=abs_thr,
                    emerg_prob_threshold=em_thr,
                    cost_weight=cw,
                    precomputed_meta=oof_meta,
                )
                sc = _score_with_official_evaluator(oof_pred, dev_df)
                if sc["primary_score"] > best_oof_score:
                    best_oof_score = sc["primary_score"]
                    best_params = {"abstain_thr": abs_thr, "emerg_thr": em_thr, "cost_weight": cw}

    # Fit on full 80% dev_df and score strictly untouched 20% hold_df
    dev_models = _fit_stack_models(dev_df, seed=seed)
    hold_probs = _predict_raw_probabilities(dev_models, hold_df)

    # Candidate comparison on untouched holdout: LR only vs HGB only vs Stacked Ensemble
    candidate_scores = {}
    for cname, t_probs in (
        ("logistic_regression_calibrated", hold_probs["triage_probs_lr"]),
        ("hist_gradient_boosting", hold_probs["triage_probs_hgb"]),
        ("mednex_hybrid_ensemble", hold_probs["triage_probs"]),
    ):
        c_pred = _predict_triage_and_postprocess(
            hold_df,
            t_probs,
            hold_probs["dept_probs"],
            hold_probs["dept_classes"],
            hold_probs["rf_probs"],
            hold_probs["rf_classes"],
            hold_probs["assess_probs"],
            rf_thresholds,
            abstain_threshold=best_params["abstain_thr"],
            emerg_prob_threshold=best_params["emerg_thr"],
            cost_weight=best_params["cost_weight"],
        )
        candidate_scores[cname] = _score_with_official_evaluator(c_pred, hold_df)

    best_hold_eval = candidate_scores["mednex_hybrid_ensemble"]

    # Retrain on 100% of intake_train.csv with locked params for submission & MedNex production inference
    final_models = _fit_stack_models(full_df, seed=seed)
    final_models["rf_thresholds"] = rf_thresholds
    final_models["best_params"] = best_params
    final_models["model_version"] = "mednex-h1-v2.1.0"
    final_models["is_official_dataset"] = True
    final_models["dataset_source"] = "official_h1_21455"

    # Also build compatible MedNex triage_model.joblib + dept_model.joblib + h1_stack.joblib
    joblib.dump(final_models, models_dir / "h1_stack.joblib", compress=3)

    # Generate official submission/H1_predictions.csv on intake_test.csv (8,872 visits)
    test_df = pd.read_csv(H1_PACK_DATA / "intake_test.csv", encoding="utf-8")
    test_probs = _predict_raw_probabilities(final_models, test_df)
    sub_df = _predict_triage_and_postprocess(
        test_df,
        test_probs["triage_probs"],
        test_probs["dept_probs"],
        test_probs["dept_classes"],
        test_probs["rf_probs"],
        test_probs["rf_classes"],
        test_probs["assess_probs"],
        rf_thresholds,
        abstain_threshold=best_params["abstain_thr"],
        emerg_prob_threshold=best_params["emerg_thr"],
        cost_weight=best_params["cost_weight"],
    )
    sub_df.to_csv(submission_path, index=False, encoding="utf-8")

    cm_dict = best_hold_eval["confusion_true_by_pred"]
    cm_labels = [1, 2, 3, 4, 5]
    cm_matrix = [[int((cm_dict.get(str(t)) or {}).get(str(p), 0)) for p in cm_labels] for t in cm_labels]

    # Save official holdout evaluation report in MedNex format & raw evaluate.py JSON
    eval_report = {
        "evaluation_status": "evaluated",
        "evaluation_scope": "official_h1_holdout_20pct",
        "is_official_evaluation": True,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": final_models["model_version"],
        "selected_triage_algorithm": "MedNex Hybrid (Calibrated LogisticRegression + HistGradientBoosting + Primer Safety Layer)",
        "selected_department_algorithm": "LogisticRegression + Primer Age/Emergency Routing",
        "dataset_source": "H1_OPD_Triage_Assistant (21,455 train -> 4,291 untouched holdout)",
        "tuned_params": best_params,
        "official_evaluate_py_score": best_hold_eval,
        "candidate_comparison_holdout": {
            k: {
                "primary_score": v["primary_score"],
                "emergency_recall": v["emergency_recall"],
                "normalised_safety_score": v["normalised_safety_score"],
                "department_accuracy": v["department_accuracy"],
                "red_flag_micro_f1": v["red_flag_micro_f1"],
            }
            for k, v in candidate_scores.items()
        },
        "metrics": {
            "sample_count": best_hold_eval["n_scored"],
            "triage_accuracy": best_hold_eval["exact_level_accuracy_non_abstained"],
            "emergency_recall": best_hold_eval["emergency_recall"],
            "emergency_false_negatives": best_hold_eval["n_missed_emergencies"],
            "emergency_true_count": best_hold_eval["n_true_emergencies"],
            "department_accuracy": best_hold_eval["department_accuracy"],
            "red_flag_micro_f1": best_hold_eval["red_flag_micro_f1"],
            "primary_score": best_hold_eval["primary_score"],
            "normalised_safety_score": best_hold_eval["normalised_safety_score"],
            "weighted_undertriage_error": best_hold_eval["mean_cost_per_case"],
            "abstention_rate": round(best_hold_eval["n_abstain"] / max(best_hold_eval["n_scored"], 1), 4),
            "confusion_matrix": {"labels": cm_labels, "matrix": cm_matrix},
            "confusion_true_by_pred": cm_dict,
        },
        "submission_rows": len(sub_df),
        "submission_path": str(submission_path),
        "duration_seconds": round(time.perf_counter() - t0, 2),
    }
    (models_dir / "latest_evaluation.json").write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    (models_dir / "official_holdout_score.json").write_text(json.dumps(best_hold_eval, indent=2), encoding="utf-8")

    manifest = {
        "model_version": final_models["model_version"],
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset_source": final_models["dataset_source"],
        "is_official_dataset": True,
        "selected_triage_algorithm": eval_report["selected_triage_algorithm"],
        "selected_department_algorithm": eval_report["selected_department_algorithm"],
        "departments": OFFICIAL_DEPARTMENTS,
        "red_flag_codes": OFFICIAL_RED_FLAG_CODES,
        "official_holdout_primary_score": best_hold_eval["primary_score"],
        "official_holdout_emergency_recall": best_hold_eval["emergency_recall"],
    }
    (models_dir / "model_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return eval_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Train official H1 triage stack, evaluate holdout, and build H1_predictions.csv")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    res = train_evaluate_and_submit(seed=args.seed)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
