"""Unit tests for ML dataset schema validation, leakage guard, and 20x under-triage metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.metrics import bayes_optimal_predict, evaluate_triage_predictions, load_cost_matrix
from ml.schema import validate_and_normalize_dataframe
from ml.text_features import detect_complaint_languages, extract_concept_vector


def test_schema_validation_rejects_leakage_columns():
    df = pd.DataFrame([{
        "age": 40,
        "sex": "male",
        "chief_complaint": "fever",
        "symptom_duration_hours": 12,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "pulse_rate": 80,
        "temperature": 37.5,
        "temperature_unit": "C",
        "spo2": 98,
        "known_conditions": "",
        "current_medications": "",
        "triage_level": 4,
        "department": "General Medicine",
        "hidden_label": 1,
    }])
    _, report = validate_and_normalize_dataframe(df, require_labels=True)
    assert report.valid is False
    assert any("leakage" in err.lower() for err in report.errors)


def test_multilingual_script_and_concept_detection():
    langs = detect_complaint_languages("सीने में दर्द and chati noppi")
    assert "hi-Deva" in langs
    assert "te-Latn" in langs
    vec = extract_concept_vector("ఛాతీ నొప్పి gunde noppi")
    assert vec[0] >= 1.0  # cardiac_chest concept hit


def test_bayes_optimal_cost_sensitive_selection():
    cost_matrix, cfg = load_cost_matrix()
    classes = np.array(cfg["levels"])
    # Ambiguous probabilities: 35% chance of Level 2 emergency vs 65% Level 4 non-urgent
    # Expected cost of predicting P2: 0.65 * 2 = 1.3; predicting P4: 0.35 * 30 = 10.5 -> picks P2!
    probs = np.array([[0.0, 0.35, 0.0, 0.65, 0.0]])
    pred = bayes_optimal_predict(probs, cost_matrix, classes)
    assert int(pred[0]) == 2


def test_evaluation_metrics_20x_penalty():
    y_true = np.array([1, 2, 4, 5])
    y_pred = np.array([1, 4, 3, 5])  # 1 emergency false negative (2 -> 4, cost=30) + 1 mild overtriage (4 -> 3, cost=1)
    metrics = evaluate_triage_predictions(y_true, y_pred)
    assert metrics["emergency_false_negatives"] == 1
    assert metrics["emergency_recall"] == 0.5
    assert metrics["weighted_undertriage_error"] == (30.0 + 1.0) / 4.0
