"""Deterministic Clinical Safety Engine executing strictly BEFORE the ML model.

Loads escalation rules and input bounds from a separate versioned JSON configuration
(`rules/official_rubric.json` when available, otherwise clearly labelled synthetic demo rules
in `rules/clinical_rules_v1.json`). Never invents clinical thresholds, never silently alters
invalid inputs, and never outputs autonomous diagnoses, prescriptions, or treatments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from backend.app.config import settings
from backend.app.visual_safety import ALLOWED_VISUAL_SIGNS, sanitize_visual_evidence
from ml.preprocess import compute_effective_age_years, evaluate_primer_vitals
from ml.text_features import detect_complaint_languages, is_uninformative_complaint


@dataclass
class SafetyEvaluationResult:
    rule_version: str
    rule_source: str
    is_official_rubric: bool
    clinical_validity_notice: str
    escalation_triggered: bool
    triggered_rule_id: Optional[str] = None
    triggered_rule_name: Optional[str] = None
    override_triage_level: Optional[int] = None
    override_department: Optional[str] = None
    requires_immediate_review: bool = False
    detected_red_flags: List[str] = field(default_factory=list)
    missing_fields: List[str] = field(default_factory=list)
    invalid_fields: List[Dict[str, str]] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    detected_languages: List[str] = field(default_factory=list)
    validated_temp_c: Optional[float] = None
    force_abstain_if_no_escalation: bool = False
    abstention_reason: Optional[str] = None
    abstention_policy: Dict[str, Any] = field(default_factory=dict)


def load_active_rules(rules_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load official organizer rubric if present, else versioned synthetic demo rules JSON."""
    runtime_rubric_path = settings.DATA_DIR / "official_rubric.json"
    if rules_path and rules_path.exists():
        target = rules_path
    elif runtime_rubric_path.exists():
        target = runtime_rubric_path
    elif settings.OFFICIAL_RUBRIC_PATH.exists():
        target = settings.OFFICIAL_RUBRIC_PATH
    else:
        target = settings.RULES_PATH

    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


class ClinicalSafetyEngine:
    """Deterministic rule & input-integrity gate executed prior to ML inference."""

    def __init__(self, rules_path: Optional[Path] = None):
        self.rules_path = rules_path
        self.rules = load_active_rules(rules_path)

    def reload(self) -> None:
        self.rules = load_active_rules(self.rules_path)

    def evaluate(self, intake: Dict[str, Any]) -> SafetyEvaluationResult:
        rules = load_active_rules(self.rules_path)
        self.rules = rules

        bounds = rules.get("input_validation_bounds", {})
        abstain_policy = rules.get("abstention_policy", {})
        escalation_rules = rules.get("escalation_rules", [])

        complaint = str(intake.get("chief_complaint") or "").strip()
        complaint_lower = complaint.lower()
        notes_lower = str(intake.get("additional_observations") or "").strip().lower()
        combined_lower = f"{complaint_lower} {notes_lower}".strip()

        detected_langs = detect_complaint_languages(complaint)

        missing_fields: List[str] = []
        invalid_fields: List[Dict[str, str]] = []
        reasons: List[str] = []
        red_flags: List[str] = []

        # 1. Check required/core fields for missingness without fabricating defaults
        if not complaint:
            missing_fields.append("chief_complaint")
        if intake.get("age") is None:
            missing_fields.append("age")

        core_vitals = ("systolic_bp", "diastolic_bp", "pulse_rate", "temperature", "spo2")
        for vital in core_vitals:
            if intake.get(vital) is None or intake.get(vital) == "":
                missing_fields.append(vital)

        # 2. Validate numerical ranges & contradictions WITHOUT silent correction
        sbp = _safe_float(intake.get("systolic_bp"))
        dbp = _safe_float(intake.get("diastolic_bp"))
        pulse = _safe_float(intake.get("pulse_rate"))
        spo2 = _safe_float(intake.get("spo2"))
        age = _safe_float(intake.get("age"))
        raw_temp = _safe_float(intake.get("temperature"))
        temp_unit = str(intake.get("temperature_unit") or "").strip().upper()

        if age is not None:
            b = bounds.get("age", {"min": 0, "max": 120})
            if not (b["min"] <= age <= b["max"]):
                invalid_fields.append({"field": "age", "issue": f"Age {age} outside plausible range [{b['min']}, {b['max']}]."})

        valid_sbp: Optional[float] = None
        if intake.get("systolic_bp") is not None and intake.get("systolic_bp") != "":
            if sbp is None:
                invalid_fields.append({"field": "systolic_bp", "issue": "Systolic BP is non-numeric."})
            else:
                b = bounds.get("systolic_bp", {"min": 40, "max": 300})
                if not (b["min"] <= sbp <= b["max"]):
                    invalid_fields.append({"field": "systolic_bp", "issue": f"Systolic BP {sbp} outside [{b['min']}, {b['max']}] mmHg."})
                else:
                    valid_sbp = sbp

        valid_dbp: Optional[float] = None
        if intake.get("diastolic_bp") is not None and intake.get("diastolic_bp") != "":
            if dbp is None:
                invalid_fields.append({"field": "diastolic_bp", "issue": "Diastolic BP is non-numeric."})
            else:
                b = bounds.get("diastolic_bp", {"min": 20, "max": 200})
                if not (b["min"] <= dbp <= b["max"]):
                    invalid_fields.append({"field": "diastolic_bp", "issue": f"Diastolic BP {dbp} outside [{b['min']}, {b['max']}] mmHg."})
                else:
                    valid_dbp = dbp

        if valid_sbp is not None and valid_dbp is not None and valid_sbp <= valid_dbp:
            invalid_fields.append({
                "field": "blood_pressure",
                "issue": f"Contradictory blood pressure: systolic ({valid_sbp}) <= diastolic ({valid_dbp}). Not auto-corrected.",
            })
            valid_sbp = None
            valid_dbp = None

        valid_pulse: Optional[float] = None
        if intake.get("pulse_rate") is not None and intake.get("pulse_rate") != "":
            if pulse is None:
                invalid_fields.append({"field": "pulse_rate", "issue": "Pulse rate is non-numeric."})
            else:
                b = bounds.get("pulse_rate", {"min": 20, "max": 250})
                if not (b["min"] <= pulse <= b["max"]):
                    invalid_fields.append({"field": "pulse_rate", "issue": f"Pulse rate {pulse} outside [{b['min']}, {b['max']}] bpm."})
                else:
                    valid_pulse = pulse

        valid_spo2: Optional[float] = None
        if intake.get("spo2") is not None and intake.get("spo2") != "":
            if spo2 is None:
                invalid_fields.append({"field": "spo2", "issue": "SpO2 is non-numeric."})
            else:
                b = bounds.get("spo2", {"min": 30, "max": 100})
                if not (b["min"] <= spo2 <= b["max"]):
                    invalid_fields.append({"field": "spo2", "issue": f"SpO2 {spo2}% outside [{b['min']}, {b['max']}]%."})
                else:
                    valid_spo2 = spo2

        validated_temp_c: Optional[float] = None
        if intake.get("temperature") is not None and intake.get("temperature") != "":
            if raw_temp is None:
                invalid_fields.append({"field": "temperature", "issue": "Temperature is non-numeric."})
            else:
                t_bounds = bounds.get("temperature", {})
                if temp_unit in ("C", "°C", "CELSIUS"):
                    cb = t_bounds.get("C", {"min": 25.0, "max": 45.0, "likely_fahrenheit_if_above": 50.0})
                    if cb["min"] <= raw_temp <= cb["max"]:
                        validated_temp_c = raw_temp
                    elif raw_temp > cb.get("likely_fahrenheit_if_above", 50.0):
                        invalid_fields.append({
                            "field": "temperature",
                            "issue": f"Temperature {raw_temp} °C exceeds physiological Celsius range (possible Fahrenheit value entered as °C). Not silently converted.",
                        })
                    else:
                        invalid_fields.append({
                            "field": "temperature",
                            "issue": f"Temperature {raw_temp} °C outside plausible range [{cb['min']}, {cb['max']}] °C.",
                        })
                elif temp_unit in ("F", "°F", "FAHRENHEIT"):
                    fb = t_bounds.get("F", {"min": 77.0, "max": 113.0, "likely_celsius_if_below": 50.0})
                    if fb["min"] <= raw_temp <= fb["max"]:
                        validated_temp_c = round((raw_temp - 32.0) * 5.0 / 9.0, 2)
                    elif raw_temp < fb.get("likely_celsius_if_below", 50.0):
                        invalid_fields.append({
                            "field": "temperature",
                            "issue": f"Temperature {raw_temp} °F below physiological Fahrenheit range (possible Celsius value entered as °F). Not silently converted.",
                        })
                    else:
                        invalid_fields.append({
                            "field": "temperature",
                            "issue": f"Temperature {raw_temp} °F outside plausible range [{fb['min']}, {fb['max']}] °F.",
                        })
                else:
                    invalid_fields.append({
                        "field": "temperature_unit",
                        "issue": f"Temperature value ({raw_temp}) provided without explicit valid unit ('C' or 'F'). Unit is never assumed.",
                    })

        # 3. Evaluate versioned escalation rules (only on validated values and complaint text)
        valid_vitals = {
            "systolic_bp": valid_sbp,
            "diastolic_bp": valid_dbp,
            "pulse_rate": valid_pulse,
            "spo2": valid_spo2,
            "temperature_c": validated_temp_c,
        }

        age_exact = compute_effective_age_years(intake.get("age"), intake.get("age_months"))
        pregnant_flag = str(intake.get("pregnant") or "").strip().upper()
        primer_lvl, primer_rules, primer_rfs = evaluate_primer_vitals(
            age_exact,
            pregnant_flag,
            float(valid_sbp) if valid_sbp is not None else np.nan,
            float(valid_dbp) if valid_dbp is not None else np.nan,
            float(valid_pulse) if valid_pulse is not None else np.nan,
            float(validated_temp_c) if validated_temp_c is not None else np.nan,
            float(valid_spo2) if valid_spo2 is not None else np.nan,
        )

        triggered_matches: List[Dict[str, Any]] = []
        for rule in escalation_rules:
            if not rule.get("enabled", True):
                continue
            ctype = rule.get("condition_type")
            matched = False
            if ctype == "vital_lt":
                val = valid_vitals.get(rule.get("field"))
                if val is not None and val < float(rule["threshold"]):
                    matched = True
            elif ctype == "vital_ge_any":
                for spec in rule.get("fields", []):
                    val = valid_vitals.get(spec["field"])
                    if val is not None and val >= float(spec["threshold"]):
                        matched = True
                        break
            elif ctype == "vital_outside_range":
                val = valid_vitals.get(rule.get("field"))
                if val is not None and (val < float(rule["min_normal"]) or val > float(rule["max_normal"])):
                    matched = True
            elif ctype == "temp_celsius_ge":
                if validated_temp_c is not None and validated_temp_c >= float(rule["threshold"]):
                    matched = True
            elif ctype == "primer_l1_shock":
                matched = any(r.startswith("H1-L1-SHOCK") for r in primer_rules)
            elif ctype == "primer_l1_child_brady":
                matched = "H1-L1-BRADY-CHILD" in primer_rules
            elif ctype == "primer_l2_danger_vitals":
                matched = primer_lvl == 2
            elif ctype == "keyword_any":
                hits = [kw for kw in rule.get("keywords", []) if kw.lower() in combined_lower]
                if hits:
                    matched = True
                    red_flags.append(f"{rule['name']} (matched: {', '.join(hits[:2])})")

            if matched:
                triggered_matches.append(rule)
                if ctype != "keyword_any":
                    red_flags.append(rule["name"])
                reasons.append(rule["reason"])

        for rf_code in primer_rfs:
            if rf_code not in red_flags:
                red_flags.append(rf_code)

        # 3b. Clinician-confirmed visual findings (can ONLY raise urgency, never lower it)
        raw_visual_findings = intake.get("confirmed_visual_findings") or []
        for vf in raw_visual_findings:
            if isinstance(vf, dict):
                is_confirmed = bool(vf.get("confirmed", True))
                sign_key = str(vf.get("sign") or "").strip().lower()
                raw_conf = vf.get("confidence", 0.0)
                raw_ev = vf.get("evidence", "")
            else:
                is_confirmed = bool(getattr(vf, "confirmed", True))
                sign_key = str(getattr(vf, "sign", "") or "").strip().lower()
                raw_conf = getattr(vf, "confidence", 0.0)
                raw_ev = getattr(vf, "evidence", "")

            if not is_confirmed or sign_key not in ALLOWED_VISUAL_SIGNS:
                continue

            spec = ALLOWED_VISUAL_SIGNS[sign_key]
            conf = _safe_float(raw_conf)
            conf_pct = f"{max(0.0, min(1.0, conf)):.0%}" if conf is not None else "n/a"
            clean_ev, _ = sanitize_visual_evidence(str(raw_ev or ""), sign_key=sign_key)
            reason_line = f"Clinician-confirmed visual sign: {spec['label']} ({conf_pct}) — {clean_ev}"
            rf_code = spec["red_flag_code"]
            if rf_code not in red_flags:
                red_flags.append(rf_code)
            reasons.append(reason_line)
            triggered_matches.append({
                "rule_id": spec["rule_id"],
                "name": f"Visual sign: {spec['label']}",
                "override_triage_level": spec["override_level"],
                "recommended_department": spec["department"],
                "requires_immediate_clinical_review": True,
                "reason": reason_line,
            })

        escalation_triggered = len(triggered_matches) > 0
        best_rule = None
        if triggered_matches:
            # Choose highest urgency (lowest numeric level) rule
            best_rule = min(triggered_matches, key=lambda r: int(r["override_triage_level"]))

        # 4. Determine safety-gated abstention requirements when data is insufficient or contradictory
        missing_core_count = sum(1 for v in core_vitals if v in missing_fields)
        abstain_missing_limit = int(abstain_policy.get("abstain_on_missing_core_vitals_count", 3))
        abstain_on_invalid = bool(abstain_policy.get("abstain_on_invalid_vitals", True))

        force_abstain = False
        abstention_reason: Optional[str] = None

        if not complaint or (is_uninformative_complaint(complaint) and missing_core_count >= 4 and not escalation_triggered):
            force_abstain = True
            abstention_reason = "Chief complaint is missing or uninformative with insufficient vitals; clinician intake interview required."
        elif invalid_fields and abstain_on_invalid and not escalation_triggered:
            force_abstain = True
            abstention_reason = (
                f"Invalid or contradictory vital input detected ({', '.join(i['field'] for i in invalid_fields)}). "
                "System abstained instead of silently correcting measurements."
            )
        elif not bool(rules.get("is_official_rubric", False)) and missing_core_count >= abstain_missing_limit and not escalation_triggered:
            force_abstain = True
            abstention_reason = (
                f"Insufficient vital measurements ({missing_core_count} of 5 core vitals missing) and no rule-based red flag detected; "
                "human clinical review required."
            )

        if invalid_fields:
            reasons.append(
                "Vital validation warning: " + "; ".join(f"{item['field']}: {item['issue']}" for item in invalid_fields)
            )
        if missing_fields:
            reasons.append(f"Missing intake fields: {', '.join(missing_fields)}.")

        return SafetyEvaluationResult(
            rule_version=str(rules.get("rule_set_version", "unknown")),
            rule_source=str(rules.get("source", "synthetic_demo_rubric")),
            is_official_rubric=bool(rules.get("is_official_rubric", False)),
            clinical_validity_notice=str(rules.get("clinical_validity_notice", "")),
            escalation_triggered=escalation_triggered,
            triggered_rule_id=best_rule["rule_id"] if best_rule else None,
            triggered_rule_name=best_rule["name"] if best_rule else None,
            override_triage_level=int(best_rule["override_triage_level"]) if best_rule else None,
            override_department=best_rule.get("recommended_department") if best_rule else None,
            requires_immediate_review=bool(best_rule.get("requires_immediate_clinical_review", False)) if best_rule else force_abstain,
            detected_red_flags=red_flags,
            missing_fields=missing_fields,
            invalid_fields=invalid_fields,
            reasons=reasons,
            detected_languages=detected_langs,
            validated_temp_c=validated_temp_c,
            force_abstain_if_no_escalation=force_abstain,
            abstention_reason=abstention_reason,
            abstention_policy=abstain_policy,
        )


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
