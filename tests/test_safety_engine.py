"""Unit tests for MedNex deterministic Clinical Safety Engine and non-silent vital validation."""

from __future__ import annotations

from backend.app.safety_engine import ClinicalSafetyEngine
from backend.app.triage_service import run_triage_inference


def test_critical_spo2_triggers_deterministic_escalation():
    engine = ClinicalSafetyEngine()
    res = engine.evaluate({
        "age": 55,
        "sex": "male",
        "chief_complaint": "Mild tiredness",
        "systolic_bp": 122,
        "diastolic_bp": 78,
        "pulse_rate": 84,
        "temperature": 36.8,
        "temperature_unit": "C",
        "spo2": 85,
    })
    assert res.escalation_triggered is True
    assert res.triggered_rule_id == "DEMO-ESC-001"
    assert res.override_triage_level == 1
    assert res.override_department == "Emergency Medicine"
    assert res.requires_immediate_review is True


def test_multilingual_chest_pain_red_flag_triggers_escalation():
    engine = ClinicalSafetyEngine()
    for text in [
        "सीने में दर्द और पसीना",
        "seene mein dard ho raha hai",
        "ఛాతీ నొప్పి ఉంది",
        "gunde noppi ekkuva undi",
    ]:
        res = engine.evaluate({
            "age": 58,
            "sex": "male",
            "chief_complaint": text,
            "systolic_bp": 130,
            "diastolic_bp": 84,
            "pulse_rate": 92,
            "temperature": 37.0,
            "temperature_unit": "C",
            "spo2": 97,
        })
        assert res.escalation_triggered is True, f"Failed to escalate multilingual text: {text}"
        assert res.override_triage_level in (1, 2)


def test_invalid_temperature_unit_not_silently_corrected():
    engine = ClinicalSafetyEngine()
    res = engine.evaluate({
        "age": 30,
        "sex": "female",
        "chief_complaint": "Body ache and cough for 2 days",
        "systolic_bp": 118,
        "diastolic_bp": 76,
        "pulse_rate": 88,
        "temperature": 102.8,
        "temperature_unit": "C",
        "spo2": 98,
    })
    assert res.validated_temp_c is None
    assert any(item["field"] == "temperature" for item in res.invalid_fields)
    assert res.force_abstain_if_no_escalation is True


def test_missing_temperature_unit_flagged():
    engine = ClinicalSafetyEngine()
    res = engine.evaluate({
        "age": 30,
        "sex": "female",
        "chief_complaint": "Fever for 2 days",
        "systolic_bp": 118,
        "diastolic_bp": 76,
        "pulse_rate": 88,
        "temperature": 101.2,
        "temperature_unit": "",
        "spo2": 98,
    })
    assert res.validated_temp_c is None
    assert any(item["field"] == "temperature_unit" for item in res.invalid_fields)


def test_contradictory_blood_pressure_flagged():
    engine = ClinicalSafetyEngine()
    res = engine.evaluate({
        "age": 44,
        "sex": "male",
        "chief_complaint": "Headache",
        "systolic_bp": 80,
        "diastolic_bp": 120,
        "pulse_rate": 80,
        "temperature": 37.0,
        "temperature_unit": "C",
        "spo2": 98,
    })
    assert any(item["field"] == "blood_pressure" for item in res.invalid_fields)
    assert res.force_abstain_if_no_escalation is True


def test_missing_core_vitals_triggers_abstention():
    out = run_triage_inference({
        "age": 42,
        "sex": "male",
        "chief_complaint": "Intermittent abdominal discomfort since yesterday",
        "systolic_bp": None,
        "diastolic_bp": None,
        "pulse_rate": None,
        "temperature": None,
        "temperature_unit": "",
        "spo2": 97,
    })
    assert out["abstained"] is True
    assert out["preliminary_triage_level"] is None
    assert out["is_preliminary"] is True
    assert len(out["missing_fields"]) >= 4


def test_no_autonomous_diagnosis_or_prescription_in_output():
    out = run_triage_inference({
        "age": 54,
        "sex": "male",
        "chief_complaint": "Routine BP medication refill checkup",
        "systolic_bp": 124,
        "diastolic_bp": 80,
        "pulse_rate": 74,
        "temperature": 36.7,
        "temperature_unit": "C",
        "spo2": 99,
    })
    joined = " ".join(out["reasons"]).lower()
    assert "prescribe" not in joined
    assert "no diagnosis or treatment is generated" in joined
    assert out["is_preliminary"] is True
