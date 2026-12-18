"""End-to-end H1 OPD Triage ML pipeline: 4-family stacked ensemble, leak-free OOF calibration, official cost optimization, & submission."""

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
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.multiclass import OneVsRestClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import MultiLabelBinarizer, StandardScaler
from sklearn.pipeline import Pipeline

from ml.preprocess import (
    H1FrameBuilder,
    build_h1_feature_preprocessor,
    clean_h1_vitals,
    evaluate_primer_vitals,
)
from ml.schema import OFFICIAL_DEPARTMENTS, OFFICIAL_RED_FLAG_CODES, validate_and_normalize_dataframe
from ml.text_features import (
    OFFICIAL_RF_KEYWORDS,
    extract_concept_vector,
    is_uninformative_complaint,
)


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
    return intake.merge(labels, on="visit_id", how="inner")


def _extract_tree_and_concept_base(df_raw: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
    """Compute raw NaN-preserving tabular features and concept lexicon matrix once per DataFrame."""
    frame_df = H1FrameBuilder().transform(df_raw)
    tab_nan = frame_df[H1FrameBuilder.NUMERIC_COLS].to_numpy(dtype=np.float32)
    concept_mat = np.vstack([extract_concept_vector(t) for t in frame_df[H1FrameBuilder.COMPLAINT_COL].tolist()]).astype(np.float32)
    return tab_nan, concept_mat


def _build_rf_summary(rf_probs: np.ndarray, rf_classes: List[str]) -> np.ndarray:
    """Compute dense red-flag meta summary features for downstream Triage and Department models."""
    hi_risk_indices = [
        i for i, c in enumerate(rf_classes)
        if c in ("RF_CHEST_PAIN_CARDIAC", "RF_STROKE_SIGNS", "RF_RESP_DISTRESS", "RF_ALTERED_SENSORIUM",
                 "RF_SEIZURE", "RF_SEVERE_BLEEDING", "RF_POISONING", "RF_SNAKEBITE", "RF_SUICIDAL", "RF_TRAUMA_MAJOR")
    ]
    hi_max = rf_probs[:, hi_risk_indices].max(axis=1) if hi_risk_indices else rf_probs.max(axis=1)
    top2 = np.sort(rf_probs, axis=1)[:, -2:].sum(axis=1)
    return np.column_stack([
        rf_probs.max(axis=1),
        top2,
        (rf_probs >= 0.45).sum(axis=1),
        (rf_probs >= 0.65).sum(axis=1),
        hi_max,
    ]).astype(np.float32)


def _precompute_row_meta(
    df_raw: pd.DataFrame,
    rf_probs: np.ndarray,
    rf_classes: List[str],
    rf_thresholds: Dict[str, float],
    dept_probs: np.ndarray,
    dept_classes: np.ndarray,
) -> List[Dict[str, Any]]:
    """Precompute vitals, uninformative text, deterministic red flags, and Primer department routing once."""
    dept_idx_map = {d: i for i, d in enumerate(dept_classes)}
    rf_idx_map = {c: i for i, c in enumerate(rf_classes)}
    meta: List[Dict[str, Any]] = []
    for idx, row in enumerate(df_raw.to_dict(orient="records")):
        vid = str(row.get("visit_id", f"ROW-{idx}"))
        cleaned = clean_h1_vitals(row)
        age_exact = cleaned["age_exact"]
        preg = str(row.get("pregnant") or "").strip().upper()
        sex_raw = str(row.get("sex") or "").strip().upper()
        comp_raw = row.get("chief_complaint")
        comp_low = "" if comp_raw is None or (isinstance(comp_raw, float) and np.isnan(comp_raw)) else str(comp_raw).strip().lower()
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
        if any(k in comp_low for k in OFFICIAL_RF_KEYWORDS["RF_SNAKEBITE"]):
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
        if sex_raw in ("M", "MALE") and "Obstetrics & Gynaecology" in dept_idx_map:
            dp[dept_idx_map["Obstetrics & Gynaecology"]] = 0.0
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
    """Combine calibrated stacked probabilities with official Primer Section 3, 4, 5, 7, 8 rules."""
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
        # Official Primer Section 7: ABSTAIN when complaint is uninformative & <=1 usable vital (unless L1/L2 life threat)
        is_crit_vital = vital_lvl is not None and vital_lvl <= 2
        if not is_crit_vital and (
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
    triage_weights: Tuple[float, float, float, float] = (0.35, 0.35, 0.15, 0.15),
    rf_hgb_weight: float = 0.55,
    dept_weights: Tuple[float, float, float] = (0.45, 0.35, 0.20),
) -> Dict[str, Any]:
    """Fit full 2-stage stacked H1 architecture (Sparse Linear + HGB + ExtraTrees + MLP) with leak-free internal OOF."""
    preprocessor = build_h1_feature_preprocessor()
    X_sparse = preprocessor.fit_transform(df_train)
    tab_nan, concept_mat = _extract_tree_and_concept_base(df_train)

    svd = TruncatedSVD(n_components=80, random_state=seed)
    X_svd = svd.fit_transform(X_sparse).astype(np.float32)
    X_tree_base = np.hstack([tab_nan, concept_mat, X_svd]).astype(np.float32)

    y_tri = df_train["triage_level"].to_numpy(dtype=int)
    y_assess_un = (df_train["assessable"].to_numpy(dtype=int) == 0).astype(int)

    rf_lists = [_split_flags_list(v) for v in df_train["red_flags"]]
    mlb = MultiLabelBinarizer(classes=OFFICIAL_RED_FLAG_CODES)
    Y_rf = mlb.fit_transform(rf_lists)
    rf_classes = list(mlb.classes_)

    # Non-emergency assessable mask for specialty department training (eliminates Emergency/Casualty dilution)
    spec_mask = (df_train["assessable"].to_numpy(dtype=int) == 1) & (y_tri >= 3)
    y_dept_all = df_train["department"].astype(str).to_numpy()
    spec_classes = sorted(d for d in OFFICIAL_DEPARTMENTS if d != "Emergency/Casualty")
    spec_class_to_idx = {d: i for i, d in enumerate(spec_classes)}

    # Internal 3-fold stratified OOF for Stage-1 sparse linear models (zero Stage-2 overfitting!)
    inner_skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=seed + 7)
    n_rows = len(df_train)
    rf_lr_oof = np.zeros((n_rows, len(rf_classes)), dtype=np.float32)
    tri_lr_oof = np.zeros((n_rows, 5), dtype=np.float32)
    assess_lr_oof = np.zeros(n_rows, dtype=np.float32)
    dept_lr_oof = np.zeros((n_rows, len(spec_classes)), dtype=np.float32)

    for itr, iva in inner_skf.split(df_train, y_tri):
        # Stage-1 Assessability LR
        f_as = LogisticRegression(C=3.0, max_iter=500, class_weight="balanced", random_state=seed)
        f_as.fit(X_sparse[itr], y_assess_un[itr])
        assess_lr_oof[iva] = f_as.predict_proba(X_sparse[iva])[:, 1]

        # Stage-1 Multi-label Red-Flag LR
        f_rf = OneVsRestClassifier(
            LogisticRegression(C=3.5, max_iter=300, class_weight="balanced", random_state=seed),
            n_jobs=1,
        )
        f_rf.fit(X_sparse[itr], Y_rf[itr])
        rf_lr_oof[iva] = f_rf.predict_proba(X_sparse[iva])

        # Stage-1 Triage LR
        f_tri = LogisticRegression(C=1.8, max_iter=350, random_state=seed)
        f_tri.fit(X_sparse[itr], y_tri[itr])
        tri_lr_oof[iva] = f_tri.predict_proba(X_sparse[iva])

        # Stage-1 Specialty Department LR (L3-5 assessable rows only)
        itr_spec = itr[spec_mask[itr]]
        f_dept = LogisticRegression(C=2.5, max_iter=350, random_state=seed)
        f_dept.fit(X_sparse[itr_spec], y_dept_all[itr_spec])
        p_d = f_dept.predict_proba(X_sparse[iva])
        for cj, cname in enumerate(f_dept.classes_):
            if cname in spec_class_to_idx:
                dept_lr_oof[iva, spec_class_to_idx[cname]] = p_d[:, cj]

    # Full-fold Stage-1 linear models
    assess_lr = LogisticRegression(C=3.0, max_iter=500, class_weight="balanced", random_state=seed)
    assess_lr.fit(X_sparse, y_assess_un)

    rf_lr = OneVsRestClassifier(
        LogisticRegression(C=3.5, max_iter=300, class_weight="balanced", random_state=seed),
        n_jobs=1,
    )
    rf_lr.fit(X_sparse, Y_rf)

    tri_lr = LogisticRegression(C=1.8, max_iter=350, random_state=seed)
    tri_lr.fit(X_sparse, y_tri)

    dept_lr = LogisticRegression(C=2.5, max_iter=350, random_state=seed)
    dept_lr.fit(X_sparse[spec_mask], y_dept_all[spec_mask])

    # Stage-2 Assessability HGB
    X_assess_s2 = np.hstack([X_tree_base, assess_lr_oof.reshape(-1, 1)]).astype(np.float32)
    assess_hgb = HistGradientBoostingClassifier(
        max_iter=90, max_depth=4, learning_rate=0.07, l2_regularization=2.0, random_state=seed
    )
    assess_hgb.fit(X_assess_s2, y_assess_un)

    # Stage-2 Per-Code Gradient Boosted Red-Flag Models (max_depth=3 captures clinical interactions cleanly & fast)
    X_rf_s2 = np.hstack([X_tree_base, rf_lr_oof]).astype(np.float32)
    rf_hgb_models: Dict[str, Optional[HistGradientBoostingClassifier]] = {}
    rf_hgb_oof = rf_lr_oof.copy()
    for ci, code in enumerate(rf_classes):
        y_col = Y_rf[:, ci]
        pos_cnt = int(y_col.sum())
        if pos_cnt < 10 or pos_cnt == n_rows:
            rf_hgb_models[code] = None
            continue
        hgb_rf = HistGradientBoostingClassifier(
            max_iter=65,
            max_depth=3,
            learning_rate=0.09,
            min_samples_leaf=8,
            l2_regularization=3.0,
            random_state=seed,
        )
        hgb_rf.fit(X_rf_s2, y_col)
        rf_hgb_models[code] = hgb_rf
        rf_hgb_oof[:, ci] = hgb_rf.predict_proba(X_rf_s2)[:, 1]

    rf_meta_oof = _build_rf_summary(rf_lr_oof, rf_classes)
    rf_combined_oof = (1.0 - rf_hgb_weight) * rf_lr_oof + rf_hgb_weight * rf_hgb_oof

    # Stage-2 Specialty Department Models (HGB + MLP on non-emergency assessable visits)
    X_dept_s2 = np.hstack([X_tree_base, dept_lr_oof, rf_meta_oof]).astype(np.float32)
    dept_hgb = HistGradientBoostingClassifier(
        max_iter=95,
        max_depth=5,
        learning_rate=0.09,
        min_samples_leaf=14,
        l2_regularization=2.5,
        random_state=seed,
    )
    dept_hgb.fit(X_dept_s2[spec_mask], y_dept_all[spec_mask])

    dept_mlp = Pipeline([
        ("imp", SimpleImputer(strategy="median", add_indicator=True)),
        ("sc", StandardScaler()),
        ("mlp", MLPClassifier(hidden_layer_sizes=(128, 64), alpha=2e-3, early_stopping=True, max_iter=35, random_state=seed)),
    ])
    dept_mlp.fit(X_dept_s2[spec_mask], y_dept_all[spec_mask])

    # Stage-2 Triage Ensemble: HGB + ExtraTrees + Neural MLP using unbiased Stage-1 OOF meta-features
    X_tri_s2 = np.hstack([X_tree_base, tri_lr_oof, rf_lr_oof, rf_meta_oof, assess_lr_oof.reshape(-1, 1)]).astype(np.float32)

    tri_hgb = HistGradientBoostingClassifier(
        max_iter=150,
        max_depth=6,
        learning_rate=0.07,
        min_samples_leaf=16,
        l2_regularization=3.0,
        random_state=seed,
    )
    tri_hgb.fit(X_tri_s2, y_tri)

    tri_et = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("et", ExtraTreesClassifier(n_estimators=90, max_depth=12, min_samples_leaf=8, n_jobs=1, random_state=seed)),
    ])
    tri_et.fit(X_tri_s2, y_tri)

    tri_mlp = Pipeline([
        ("imp", SimpleImputer(strategy="median", add_indicator=True)),
        ("sc", StandardScaler()),
        ("mlp", MLPClassifier(hidden_layer_sizes=(128, 64), alpha=2e-3, early_stopping=True, max_iter=35, random_state=seed)),
    ])
    tri_mlp.fit(X_tri_s2, y_tri)

    return {
        "preprocessor": preprocessor,
        "svd": svd,
        "assess_lr": assess_lr,
        "assess_hgb": assess_hgb,
        "rf_lr": rf_lr,
        "rf_hgb_models": rf_hgb_models,
        "rf_classes": rf_classes,
        "rf_hgb_weight": rf_hgb_weight,
        "dept_lr": dept_lr,
        "dept_hgb": dept_hgb,
        "dept_mlp": dept_mlp,
        "spec_classes": spec_classes,
        "dept_weights": dept_weights,
        "tri_lr": tri_lr,
        "tri_hgb": tri_hgb,
        "tri_et": tri_et,
        "tri_mlp": tri_mlp,
        "triage_weights": triage_weights,
    }


def _align_class_probs(probs: np.ndarray, model_classes: np.ndarray, target_classes: List[str]) -> np.ndarray:
    aligned = np.zeros((len(probs), len(target_classes)), dtype=np.float64)
    idx_map = {str(c): i for i, c in enumerate(target_classes)}
    for j, c in enumerate(model_classes):
        if str(c) in idx_map:
            aligned[:, idx_map[str(c)]] = probs[:, j]
    return aligned


def _predict_raw_probabilities(models: Dict[str, Any], df_raw: pd.DataFrame) -> Dict[str, Any]:
    """Run all 4 stacked model families cleanly and return individual + blended probability distributions."""
    X_sparse = models["preprocessor"].transform(df_raw)
    tab_nan, concept_mat = _extract_tree_and_concept_base(df_raw)
    X_svd = models["svd"].transform(X_sparse).astype(np.float32)
    X_tree_base = np.hstack([tab_nan, concept_mat, X_svd]).astype(np.float32)

    # Assessability
    assess_lr_p = models["assess_lr"].predict_proba(X_sparse)[:, 1]
    X_assess_s2 = np.hstack([X_tree_base, assess_lr_p.reshape(-1, 1)]).astype(np.float32)
    assess_hgb_p = models["assess_hgb"].predict_proba(X_assess_s2)[:, 1]
    assess_probs = 0.6 * assess_lr_p + 0.4 * assess_hgb_p

    # Red Flags (LR + Per-Code HGB)
    rf_classes = models["rf_classes"]
    rf_lr_p = models["rf_lr"].predict_proba(X_sparse).astype(np.float32)
    X_rf_s2 = np.hstack([X_tree_base, rf_lr_p]).astype(np.float32)
    rf_hgb_p = rf_lr_p.copy()
    for ci, code in enumerate(rf_classes):
        m_rf = models["rf_hgb_models"].get(code)
        if m_rf is not None:
            rf_hgb_p[:, ci] = m_rf.predict_proba(X_rf_s2)[:, 1]
    w_rf = float(models.get("rf_hgb_weight", 0.55))
    rf_probs = (1.0 - w_rf) * rf_lr_p + w_rf * rf_hgb_p
    rf_summary = _build_rf_summary(rf_probs, rf_classes)

    # Department (LR + HGB + MLP aligned over non-emergency specialty classes)
    spec_classes = models["spec_classes"]
    dept_lr_p = _align_class_probs(models["dept_lr"].predict_proba(X_sparse), models["dept_lr"].classes_, spec_classes)
    X_dept_s2 = np.hstack([X_tree_base, dept_lr_p, rf_summary]).astype(np.float32)
    dept_hgb_p = _align_class_probs(models["dept_hgb"].predict_proba(X_dept_s2), models["dept_hgb"].classes_, spec_classes)
    dept_mlp_p = _align_class_probs(models["dept_mlp"].predict_proba(X_dept_s2), models["dept_mlp"].classes_, spec_classes)
    wd_lr, wd_hgb, wd_mlp = models.get("dept_weights", (0.45, 0.35, 0.20))
    dept_probs = wd_lr * dept_lr_p + wd_hgb * dept_hgb_p + wd_mlp * dept_mlp_p

    # Triage (LR + HGB + ExtraTrees + MLP using consistent Stage-1 RF meta-features)
    rf_meta_lr = _build_rf_summary(rf_lr_p, rf_classes)
    tri_lr_p = models["tri_lr"].predict_proba(X_sparse)
    X_tri_s2 = np.hstack([X_tree_base, tri_lr_p, rf_lr_p, rf_meta_lr, assess_lr_p.reshape(-1, 1)]).astype(np.float32)
    tri_hgb_p = models["tri_hgb"].predict_proba(X_tri_s2)
    tri_et_p = models["tri_et"].predict_proba(X_tri_s2)
    tri_mlp_p = models["tri_mlp"].predict_proba(X_tri_s2)

    w_lr, w_hgb, w_et, w_mlp = models.get("triage_weights", (0.35, 0.35, 0.15, 0.15))
    triage_probs = w_lr * tri_lr_p + w_hgb * tri_hgb_p + w_et * tri_et_p + w_mlp * tri_mlp_p

    return {
        "triage_probs": triage_probs,
        "triage_probs_lr": tri_lr_p,
        "triage_probs_hgb": tri_hgb_p,
        "triage_probs_et": tri_et_p,
        "triage_probs_mlp": tri_mlp_p,
        "dept_probs": dept_probs,
        "dept_probs_lr": dept_lr_p,
        "dept_probs_hgb": dept_hgb_p,
        "dept_probs_mlp": dept_mlp_p,
        "dept_classes": np.array(spec_classes),
        "rf_probs": rf_probs,
        "rf_probs_lr": rf_lr_p,
        "rf_probs_hgb": rf_hgb_p,
        "rf_classes": rf_classes,
        "assess_probs": assess_probs,
    }


def train_evaluate_and_submit(
    models_dir: Path = DEFAULT_MODELS_DIR,
    submission_path: Path = DEFAULT_SUBMISSION_PATH,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    1. Split official intake_train.csv strictly 80/20 (holdout untouched during fitting & tuning).
    2. Run 3-fold stratified OOF inside 80% dev fold to tune ensemble weights, RF thresholds, & cost parameters.
    3. Score untouched 20% holdout with official evaluate.py comparing LR vs HGB vs ExtraTrees vs MLP vs Full Stack.
    4. Retrain on 100% of official training data with locked params and generate submission/H1_predictions.csv.
    """
    t0 = time.perf_counter()
    models_dir.mkdir(parents=True, exist_ok=True)
    submission_path.parent.mkdir(parents=True, exist_ok=True)

    full_df = _load_official_training_frame()
    _, report = validate_and_normalize_dataframe(full_df, require_labels=True)
    if not report.valid:
        raise ValueError(f"Official H1 schema validation failed: {report.errors}")

    strat = full_df["triage_level"].astype(str) + "_" + full_df["assessable"].astype(str)
    dev_idx, hold_idx = train_test_split(
        np.arange(len(full_df)),
        test_size=0.20,
        random_state=seed,
        stratify=strat,
    )
    dev_df = full_df.iloc[dev_idx].reset_index(drop=True)
    hold_df = full_df.iloc[hold_idx].reset_index(drop=True)

    # Outer 3-fold OOF inside 80% dev_df for leak-free ensemble & threshold tuning
    skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=seed)
    oof_tri_lr = np.zeros((len(dev_df), 5), dtype=np.float64)
    oof_tri_hgb = np.zeros((len(dev_df), 5), dtype=np.float64)
    oof_tri_et = np.zeros((len(dev_df), 5), dtype=np.float64)
    oof_tri_mlp = np.zeros((len(dev_df), 5), dtype=np.float64)

    oof_rf_lr = np.zeros((len(dev_df), len(OFFICIAL_RED_FLAG_CODES)), dtype=np.float64)
    oof_rf_hgb = np.zeros((len(dev_df), len(OFFICIAL_RED_FLAG_CODES)), dtype=np.float64)
    oof_assess = np.zeros(len(dev_df), dtype=np.float64)

    n_spec = len([d for d in OFFICIAL_DEPARTMENTS if d != "Emergency/Casualty"])
    oof_dept_lr = np.zeros((len(dev_df), n_spec), dtype=np.float64)
    oof_dept_hgb = np.zeros((len(dev_df), n_spec), dtype=np.float64)
    oof_dept_mlp = np.zeros((len(dev_df), n_spec), dtype=np.float64)
    dept_classes_ref = None

    for fold_num, (tr_i, va_i) in enumerate(skf.split(dev_df, dev_df["triage_level"]), start=1):
        print(f"[H1 v3] Training outer OOF fold {fold_num}/3...", flush=True)
        fold_models = _fit_stack_models(dev_df.iloc[tr_i].reset_index(drop=True), seed=seed)
        fold_out = _predict_raw_probabilities(fold_models, dev_df.iloc[va_i].reset_index(drop=True))
        oof_tri_lr[va_i] = fold_out["triage_probs_lr"]
        oof_tri_hgb[va_i] = fold_out["triage_probs_hgb"]
        oof_tri_et[va_i] = fold_out["triage_probs_et"]
        oof_tri_mlp[va_i] = fold_out["triage_probs_mlp"]
        oof_rf_lr[va_i] = fold_out["rf_probs_lr"]
        oof_rf_hgb[va_i] = fold_out["rf_probs_hgb"]
        oof_assess[va_i] = fold_out["assess_probs"]
        oof_dept_lr[va_i] = fold_out["dept_probs_lr"]
        oof_dept_hgb[va_i] = fold_out["dept_probs_hgb"]
        oof_dept_mlp[va_i] = fold_out["dept_probs_mlp"]
        dept_classes_ref = fold_out["dept_classes"]
        print(f"[H1 v3] Completed outer OOF fold {fold_num}/3 ({time.perf_counter()-t0:.1f}s)", flush=True)

    # 1. Tune RF ensemble blend (LR vs HGB) & per-code thresholds on OOF
    Y_rf_dev = MultiLabelBinarizer(classes=OFFICIAL_RED_FLAG_CODES).fit_transform(
        [_split_flags_list(v) for v in dev_df["red_flags"]]
    )
    best_rf_w = 0.55
    best_global_thr = 0.55
    best_rf_f1 = -1.0
    for rw in (0.35, 0.50, 0.65, 0.80):
        cand_rf = (1.0 - rw) * oof_rf_lr + rw * oof_rf_hgb
        for thr in np.linspace(0.35, 0.85, 21):
            f1 = f1_score(Y_rf_dev, (cand_rf >= thr).astype(int), average="micro", zero_division=0)
            if f1 > best_rf_f1:
                best_rf_f1 = f1
                best_rf_w = float(rw)
                best_global_thr = float(thr)

    oof_rf = (1.0 - best_rf_w) * oof_rf_lr + best_rf_w * oof_rf_hgb
    rf_thresholds: Dict[str, float] = {}
    for ci, code in enumerate(OFFICIAL_RED_FLAG_CODES):
        pos_count = int(Y_rf_dev[:, ci].sum())
        if pos_count < 10:
            rf_thresholds[code] = best_global_thr
            continue
        best_c_thr, best_c_f1 = best_global_thr, -1.0
        for thr in np.linspace(0.30, 0.88, 24):
            f1_c = f1_score(Y_rf_dev[:, ci], (oof_rf[:, ci] >= thr).astype(int), zero_division=0)
            if f1_c > best_c_f1:
                best_c_f1 = f1_c
                best_c_thr = float(thr)
        rf_thresholds[code] = 0.65 * best_c_thr + 0.35 * best_global_thr

    # 2. Tune Department blend weights on OOF L3-5 assessable dev rows
    dev_spec_mask = (dev_df["assessable"].to_numpy() == 1) & (dev_df["triage_level"].to_numpy() >= 3)
    y_dept_dev = dev_df.loc[dev_spec_mask, "department"].astype(str).to_numpy()
    best_dept_w = (0.45, 0.35, 0.20)
    best_dept_acc = -1.0
    for dw_lr, dw_hgb, dw_mlp in ((0.5, 0.3, 0.2), (0.4, 0.4, 0.2), (0.3, 0.5, 0.2), (0.35, 0.45, 0.20), (0.25, 0.55, 0.20)):
        cand_d = dw_lr * oof_dept_lr + dw_hgb * oof_dept_hgb + dw_mlp * oof_dept_mlp
        pred_names = dept_classes_ref[np.argmax(cand_d[dev_spec_mask], axis=1)]
        acc = float(np.mean(pred_names == y_dept_dev))
        if acc > best_dept_acc:
            best_dept_acc = acc
            best_dept_w = (dw_lr, dw_hgb, dw_mlp)
    oof_dept = best_dept_w[0] * oof_dept_lr + best_dept_w[1] * oof_dept_hgb + best_dept_w[2] * oof_dept_mlp

    # 3. Fast vectorized OOF optimization directly against official evaluate.py primary_score
    print("[H1 v3] Running vectorized OOF threshold & cost-weight optimization...", flush=True)
    oof_meta = _precompute_row_meta(
        dev_df, oof_rf, OFFICIAL_RED_FLAG_CODES, rf_thresholds, oof_dept, dept_classes_ref
    )
    t_lvl = dev_df["triage_level"].to_numpy(dtype=int)
    t_emerg = dev_df["true_emergency"].to_numpy(dtype=int)
    t_assess = dev_df["assessable"].to_numpy(dtype=int)
    t_dept = dev_df["department"].astype(str).to_numpy()
    non_emerg_dept_arr = np.array([m["non_emerg_dept"] for m in oof_meta])
    vital_lvl_arr = np.array([0 if m["vital_lvl"] is None else int(m["vital_lvl"]) for m in oof_meta])
    has_crit_vital_arr = (vital_lvl_arr == 1) | (vital_lvl_arr == 2)
    uninf_low_arr = np.array([m["uninf_low_vitals"] for m in oof_meta])
    uninf_comp_arr = np.array([m["uninf_complaint"] and m["n_usable"] <= 1 for m in oof_meta])
    has_rf_arr = np.array([m["has_rf"] for m in oof_meta])
    is_inf_arr = np.array([m["age_exact"] < 0.25 for m in oof_meta])

    # Exact precomputed RF micro-F1 on OOF (independent of abstain/level)
    rf_pred_bin = np.column_stack([(oof_rf[:, ci] >= rf_thresholds[code]).astype(int) for ci, code in enumerate(OFFICIAL_RED_FLAG_CODES)])
    rf_f1_oof = float(f1_score(Y_rf_dev, rf_pred_bin, average="micro", zero_division=0))

    # Exact reference cost (predict level 4 for all rows) matching evaluate.py
    ref_cost_oof = float(
        np.where(t_emerg == 1, 20.0, np.where(4 > t_lvl, 2.0 * (4 - t_lvl), np.where(4 < t_lvl, np.minimum(1.0 * (t_lvl - 4), 4.0), 0.0))).sum()
    )

    tri_weight_candidates = (
        (0.35, 0.35, 0.15, 0.15),
        (0.25, 0.45, 0.15, 0.15),
        (0.20, 0.50, 0.15, 0.15),
        (0.30, 0.45, 0.10, 0.15),
        (0.15, 0.60, 0.10, 0.15),
    )
    best_tri_w = (0.25, 0.45, 0.15, 0.15)
    best_params = {"abstain_thr": 0.60, "emerg_thr": 0.24, "cost_weight": 20.0}
    best_oof_score = -1.0

    for tw in tri_weight_candidates:
        cand_t = tw[0] * oof_tri_lr + tw[1] * oof_tri_hgb + tw[2] * oof_tri_et + tw[3] * oof_tri_mlp
        p_emergs = cand_t[:, 0] + cand_t[:, 1]
        for cw in (18.0, 20.0, 24.0, 28.0):
            cost_mat = official_case_cost_matrix(missed_emergency_weight=cw)
            ml_levels_base = np.argmin(cand_t @ cost_mat, axis=1) + 1
            for abs_thr in (0.50, 0.60, 0.70):
                abstain_mask = (~has_crit_vital_arr) & (uninf_low_arr | (uninf_comp_arr & (oof_assess >= abs_thr)))
                for em_thr in (0.14, 0.18, 0.22, 0.28, 0.36, 1.0):
                    p_lvl = ml_levels_base.copy()
                    p_lvl[(p_emergs >= em_thr) & (p_lvl > 2)] = 2
                    p_lvl[has_rf_arr & (p_lvl > 2)] = 2
                    has_vl = vital_lvl_arr > 0
                    p_lvl[has_vl & (vital_lvl_arr < p_lvl)] = vital_lvl_arr[has_vl & (vital_lvl_arr < p_lvl)]
                    p_lvl[is_inf_arr & (p_lvl == 5)] = 4
                    p_lvl[abstain_mask] = 0

                    # Exact evaluate.py vectorized score
                    costs = np.where(
                        p_lvl == 0,
                        np.where((t_assess == 0) | (t_emerg == 1), 0.0, 1.5),
                        np.where(
                            t_emerg == 1,
                            np.where(p_lvl <= 2, 0.0, 20.0),
                            np.where(p_lvl > t_lvl, 2.0 * (p_lvl - t_lvl), np.where(p_lvl < t_lvl, np.minimum(1.0 * (t_lvl - p_lvl), 4.0), 0.0)),
                        ),
                    )
                    safety = float(np.clip(1.0 - float(costs.sum()) / ref_cost_oof, -1.0, 1.0))
                    em_caught = ((p_lvl[t_emerg == 1] <= 2) & (p_lvl[t_emerg == 1] >= 1)) | (p_lvl[t_emerg == 1] == 0)
                    em_recall = float(em_caught.mean())
                    p_dept = np.where(p_lvl == 0, "", np.where(p_lvl <= 2, "Emergency/Casualty", non_emerg_dept_arr))
                    dm_mask = (p_lvl != 0) & (t_assess == 1)
                    dept_acc = float((p_dept[dm_mask] == t_dept[dm_mask]).mean())
                    primary = 0.6 * safety + 0.2 * em_recall + 0.1 * dept_acc + 0.1 * rf_f1_oof
                    if primary > best_oof_score:
                        best_oof_score = primary
                        best_tri_w = tw
                        best_params = {"abstain_thr": abs_thr, "emerg_thr": em_thr, "cost_weight": cw}

    print(f"[H1 v3] Best OOF Primary Score={best_oof_score:.6f} weights={best_tri_w} rf_w={best_rf_w} dept_w={best_dept_w} params={best_params}", flush=True)

    # 4. Fit full 80% dev_df with locked weights & score strictly untouched 20% hold_df
    print("[H1 v3] Fitting full 80% dev stack & scoring untouched 20% holdout...", flush=True)
    dev_models = _fit_stack_models(
        dev_df, seed=seed, triage_weights=best_tri_w, rf_hgb_weight=best_rf_w, dept_weights=best_dept_w
    )
    hold_probs = _predict_raw_probabilities(dev_models, hold_df)

    candidate_scores = {}
    for cname, t_probs in (
        ("logistic_regression_sparse", hold_probs["triage_probs_lr"]),
        ("hist_gradient_boosting", hold_probs["triage_probs_hgb"]),
        ("extra_trees_forest", hold_probs["triage_probs_et"]),
        ("neural_mlp_classifier", hold_probs["triage_probs_mlp"]),
        ("mednex_full_stacked_ensemble_v3", hold_probs["triage_probs"]),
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

    best_hold_eval = candidate_scores["mednex_full_stacked_ensemble_v3"]

    # 5. Retrain on 100% of intake_train.csv with locked hyperparameters & serialize production stack
    final_models = _fit_stack_models(
        full_df, seed=seed, triage_weights=best_tri_w, rf_hgb_weight=best_rf_w, dept_weights=best_dept_w
    )
    final_models["rf_thresholds"] = rf_thresholds
    final_models["best_params"] = best_params
    final_models["model_version"] = "mednex-h1-v3.0.0"
    final_models["is_official_dataset"] = True
    final_models["dataset_source"] = "official_h1_21455"

    stack_out_path = models_dir / "h1_stack.joblib"
    joblib.dump(final_models, stack_out_path, compress=3)

    # 6. Generate final official submission/H1_predictions.csv on intake_test.csv (8,872 visits)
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

    eval_report = {
        "evaluation_status": "evaluated",
        "evaluation_scope": "official_h1_holdout_20pct",
        "is_official_evaluation": True,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": final_models["model_version"],
        "selected_triage_algorithm": (
            "MedNex Full Stacked Ensemble v3.0 (Sparse Multinomial LR + Stage-2 HistGradientBoosting "
            "+ ExtraTrees + Neural MLP + Official Primer Safety Layer)"
        ),
        "selected_department_algorithm": (
            "Specialty-Isolated Stacked Ensemble (Sparse LR + HGB + MLP + Primer Age/Sex/Emergency Routing)"
        ),
        "dataset_source": "H1_OPD_Triage_Assistant (21,455 train -> 4,291 untouched holdout)",
        "tuned_params": {
            **best_params,
            "triage_weights": list(best_tri_w),
            "rf_hgb_weight": best_rf_w,
            "dept_weights": list(best_dept_w),
        },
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
        "model_artifact_mb": round(stack_out_path.stat().st_size / (1024 * 1024), 2),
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
        "model_artifact_mb": eval_report["model_artifact_mb"],
    }
    (models_dir / "model_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return eval_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Train full stacked H1 triage model, evaluate holdout, and build H1_predictions.csv")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    res = train_evaluate_and_submit(seed=args.seed)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
