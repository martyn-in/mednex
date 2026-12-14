"""Evaluation metrics, 20x under-triage penalty calculation, calibration ECE, and Bayes-optimal prediction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
)


DEFAULT_COST_MATRIX_PATH = Path(__file__).resolve().parent.parent / "rules" / "evaluation_cost_matrix.json"


def load_cost_matrix(path: Optional[Path] = None) -> Tuple[np.ndarray, Dict[str, Any]]:
    target = path or DEFAULT_COST_MATRIX_PATH
    with open(target, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    levels = cfg["levels"]
    mat = np.zeros((len(levels), len(levels)), dtype=np.float64)
    for i, t_lvl in enumerate(levels):
        for j, p_lvl in enumerate(levels):
            mat[i, j] = float(cfg["matrix"][str(t_lvl)][str(p_lvl)])
    return mat, cfg


def bayes_optimal_predict(probs: np.ndarray, cost_matrix: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """
    Given calibrated class probabilities (N, K) and asymmetric cost_matrix (K, K),
    choose argmin_j sum_i P(y=i | x) * C[i, j].
    """
    expected_costs = probs @ cost_matrix
    best_indices = np.argmin(expected_costs, axis=1)
    return classes[best_indices]


def compute_ece(y_true: np.ndarray, probs: np.ndarray, classes: np.ndarray, n_bins: int = 10) -> float:
    """Expected Calibration Error on top predicted class confidence."""
    pred_idx = np.argmax(probs, axis=1)
    confidences = probs[np.arange(len(probs)), pred_idx]
    preds = classes[pred_idx]
    correct = (preds == y_true).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for b in range(n_bins):
        lo, hi = bin_edges[b], bin_edges[b + 1]
        if b == n_bins - 1:
            mask = (confidences >= lo) & (confidences <= hi)
        else:
            mask = (confidences >= lo) & (confidences < hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(correct[mask])) - float(np.mean(confidences[mask])))
    return float(ece)


def evaluate_triage_predictions(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    probs: Optional[np.ndarray] = None,
    classes: Optional[np.ndarray] = None,
    abstained_mask: Optional[np.ndarray] = None,
    dept_true: Optional[np.ndarray] = None,
    dept_pred: Optional[np.ndarray] = None,
    cost_matrix_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute comprehensive clinical triage and department evaluation metrics."""
    cost_matrix, cost_cfg = load_cost_matrix(cost_matrix_path)
    levels = np.asarray(cost_cfg["levels"], dtype=int)
    emergency_levels = set(cost_cfg.get("emergency_levels", [1, 2]))
    level_to_idx = {lvl: idx for idx, lvl in enumerate(levels)}

    y_true = np.asarray(y_true, dtype=int)
    y_pred = np.asarray(y_pred, dtype=int)
    n_total = len(y_true)

    if abstained_mask is None:
        abstained_mask = np.zeros(n_total, dtype=bool)
    else:
        abstained_mask = np.asarray(abstained_mask, dtype=bool)

    abstention_rate = float(np.mean(abstained_mask)) if n_total > 0 else 0.0

    # Weighted under-triage error across all predictions
    costs = np.array(
        [cost_matrix[level_to_idx[t], level_to_idx[p]] for t, p in zip(y_true, y_pred)],
        dtype=np.float64,
    )
    weighted_undertriage_error = float(np.mean(costs)) if n_total > 0 else 0.0

    # Emergency sensitivity / recall & false negatives (true emergency predicted as non-emergency > 2)
    is_true_emerg = np.isin(y_true, list(emergency_levels))
    is_pred_emerg = np.isin(y_pred, list(emergency_levels))
    n_true_emerg = int(np.sum(is_true_emerg))
    emergency_tp = int(np.sum(is_true_emerg & is_pred_emerg))
    emergency_fn = int(np.sum(is_true_emerg & (~is_pred_emerg)))
    emergency_recall = float(emergency_tp / n_true_emerg) if n_true_emerg > 0 else 0.0

    is_lvl1 = y_true == 1
    lvl1_recall = float(np.sum(is_lvl1 & (y_pred == 1)) / max(int(np.sum(is_lvl1)), 1))

    # Mild over-triage rate (non-emergency predicted exactly 1 tier more urgent)
    mild_overtriage = int(np.sum((~is_true_emerg) & ((y_true - y_pred) == 1)))
    mild_overtriage_rate = float(mild_overtriage / max(n_total, 1))

    acc = float(accuracy_score(y_true, y_pred))
    prec_macro = float(precision_score(y_true, y_pred, labels=levels, average="macro", zero_division=0))
    rec_macro = float(recall_score(y_true, y_pred, labels=levels, average="macro", zero_division=0))
    f1_macro = float(f1_score(y_true, y_pred, labels=levels, average="macro", zero_division=0))
    f1_weighted = float(f1_score(y_true, y_pred, labels=levels, average="weighted", zero_division=0))

    p_cls, r_cls, f_cls, sup_cls = precision_recall_fscore_support(
        y_true, y_pred, labels=levels, zero_division=0
    )
    per_class = {
        str(lvl): {
            "precision": round(float(p_cls[i]), 4),
            "recall": round(float(r_cls[i]), 4),
            "f1_score": round(float(f_cls[i]), 4),
            "support": int(sup_cls[i]),
        }
        for i, lvl in enumerate(levels)
    }

    cm = confusion_matrix(y_true, y_pred, labels=levels).tolist()

    ece = None
    if probs is not None and classes is not None:
        ece = round(compute_ece(y_true, probs, np.asarray(classes, dtype=int)), 4)

    dept_acc = None
    dept_f1 = None
    if dept_true is not None and dept_pred is not None:
        dept_acc = round(float(accuracy_score(dept_true, dept_pred)), 4)
        dept_f1 = round(float(f1_score(dept_true, dept_pred, average="macro", zero_division=0)), 4)

    # Metrics specifically on non-abstained predictions (coverage subset)
    covered_mask = ~abstained_mask
    covered_accuracy = float(accuracy_score(y_true[covered_mask], y_pred[covered_mask])) if np.any(covered_mask) else None

    return {
        "sample_count": n_total,
        "triage_accuracy": round(acc, 4),
        "covered_accuracy": round(covered_accuracy, 4) if covered_accuracy is not None else None,
        "emergency_recall": round(emergency_recall, 4),
        "level_1_recall": round(lvl1_recall, 4),
        "emergency_false_negatives": emergency_fn,
        "emergency_true_count": n_true_emerg,
        "department_accuracy": dept_acc,
        "department_f1_macro": dept_f1,
        "precision_macro": round(prec_macro, 4),
        "recall_macro": round(rec_macro, 4),
        "f1_macro": round(f1_macro, 4),
        "f1_weighted": round(f1_weighted, 4),
        "weighted_undertriage_error": round(weighted_undertriage_error, 4),
        "mild_overtriage_rate": round(mild_overtriage_rate, 4),
        "abstention_rate": round(abstention_rate, 4),
        "expected_calibration_error": ece,
        "confusion_matrix": {
            "labels": [int(l) for l in levels],
            "matrix": cm,
        },
        "per_class_metrics": per_class,
    }
