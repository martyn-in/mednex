"""Unit tests for the MedNex OPD voice transcript normalizer (fever, high fever & safety guards)."""

from __future__ import annotations

from pathlib import Path
from ml.train_voice_model import train_and_save_voice_model
from ml.voice_normalizer import normalize_voice_transcript


def test_trained_voice_normalizer_fever_and_high_fever(tmp_path: Path):
    metrics = train_and_save_voice_model(tmp_path)
    model_path = tmp_path / "voice_domain_model.joblib"

    assert model_path.exists()
    assert metrics["heldout_accuracy"] >= 0.90
    assert metrics["heldout_fever_subset_accuracy"] >= 0.95
    assert metrics["fever_asr_probe_accuracy"] == 1.0

    cases = [
        ("favor", "Fever"),
        ("fever.", "Fever"),
        ("high favor", "High fever"),
        ("hi fever", "High fever"),
        ("hive fever", "High fever"),
        ("high forever", "High fever"),
        ("high feaver.", "High fever"),
        ("very high favor", "Very high fever"),
        ("high favor with chils", "High fever with chills"),
        ("tez bhukar", "Tez bukhar"),
        ("मुझी कल राद सिक टेज बुखार है", "मुझे कल रात से तेज़ बुखार है"),
        ("chali zwaram", "Chali jwaram"),
    ]
    for raw, expected in cases:
        res = normalize_voice_transcript(raw, model_path=model_path)
        assert res["text"] == expected, f"Expected {expected!r} for {raw!r}, got {res}"


def test_voice_normalizer_preserves_unrelated_symptoms_and_negations(tmp_path: Path):
    train_and_save_voice_model(tmp_path)
    model_path = tmp_path / "voice_domain_model.joblib"

    untouched = [
        ("ear pain", "Ear pain"),
        ("chest pain", "Chest pain"),
        ("toothache", "Toothache"),
        ("stomach pain", "Stomach pain"),
        ("no fever, only cough", "No fever, only cough"),
        ("chest pain forever", "Chest pain forever"),
    ]
    for raw, expected in untouched:
        res = normalize_voice_transcript(raw, model_path=model_path)
        assert res["text"] == expected, f"Unexpected rewrite of {raw!r} -> {res}"
