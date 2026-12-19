"""Deterministic physiological stress & condition summary + shared priority-first sorting helpers."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from ml.preprocess import compute_effective_age_years

RF_LABELS: Dict[str, str] = {
    "RF_CHEST_PAIN_CARDIAC": "Cardiac Pain",
    "RF_STROKE_SIGNS": "Stroke Signs",
    "RF_RESP_DISTRESS": "Respiratory Distress",
    "RF_ALTERED_SENSORIUM": "Altered Sensorium",
    "RF_SEIZURE": "Active Seizure",
    "RF_SEVERE_BLEEDING": "Severe Bleeding",
    "RF_PREGNANCY_BLEEDING": "Pregnancy Bleeding",
    "RF_ECLAMPSIA_SIGNS": "Eclampsia Risk",
    "RF_REDUCED_FETAL_MOVEMENT": "Reduced Fetal Movement",
    "RF_POISONING": "Poisoning / Overdose",
    "RF_SNAKEBITE": "Snakebite Envenomation",
    "RF_SCORPION_STING": "Scorpion Sting",
    "RF_SEVERE_DEHYDRATION": "Severe Dehydration",
    "RF_HIGH_FEVER_INFANT": "Infant High Fever",
    "RF_CHILD_DANGER_SIGNS": "Child Danger Signs",
    "RF_SEPSIS_SIGNS": "Sepsis Signs",
    "RF_MENINGITIS_SIGNS": "Meningitis Signs",
    "RF_DENGUE_WARNING": "Dengue Warning",
    "RF_SUICIDAL": "Self-Harm Risk",
    "RF_ACUTE_PSYCHOSIS_AGITATION": "Acute Agitation",
    "RF_TRAUMA_MAJOR": "Major Trauma",
    "RF_ANAPHYLAXIS": "Anaphylaxis Risk",
    "RF_DKA_SIGNS": "DKA Warning",
    "RF_HYPOGLYCAEMIA": "Hypoglycaemia Risk",
    "RF_HEAT_STROKE": "Heat Stress / Stroke",
    "RF_ACUTE_ABDOMEN": "Acute Abdomen",
    "RF_THUNDERCLAP_HEADACHE": "Thunderclap Headache",
    "RF_TESTICULAR_TORSION": "Acute Scrotal Pain",
    "RF_EYE_EMERGENCY": "Ocular Emergency",
    "RF_BURNS_MAJOR": "Major Burns",
}

SEVERITY_ORDER = {"critical": 0, "high": 1, "moderate": 2, "warning": 3, "info": 4}


def priority_sort_tuple(
    status: str,
    confirmed_priority: Optional[int],
    preliminary_priority: Optional[int],
    requires_immediate_review: bool,
    abstained: bool,
    arrival_iso_or_ts: Any,
) -> Tuple[int, int, int, Any]:
    """
    Shared priority-first sorting tuple:
    1. Active cases always appear above completed consultations.
    2. Highest clinical urgency (P1 -> P5) strictly governs order regardless of review state;
       unconfirmed immediate-review / abstained items surface at tier 0 so they are never buried.
    3. Active stage sub-order (immediate referral -> awaiting review -> waiting -> under consultation).
    4. Arrival timestamp ascending (FIFO fairness inside equal priority tiers).
    """
    is_completed = 1 if status == "completed" else 0
    if status == "referred_emergency":
        prio_rank = 0
    elif confirmed_priority is not None:
        prio_rank = int(confirmed_priority)
    elif requires_immediate_review or abstained:
        prio_rank = 0
    else:
        prio_rank = int(preliminary_priority or 3)

    stage_order = {
        "referred_emergency": 0,
        "awaiting_review": 1,
        "waiting": 2,
        "under_consultation": 3,
        "completed": 4,
    }.get(status, 5)
    return (is_completed, prio_rank, stage_order, arrival_iso_or_ts)


def get_priority_target_minutes(rules_cfg: Dict[str, Any]) -> Dict[int, int]:
    """Read official target review minutes per priority level (1..5) from active rubric JSON."""
    defs = (rules_cfg.get("priority_scale") or {}).get("definitions") or {}
    targets: Dict[int, int] = {}
    for lvl in (1, 2, 3, 4, 5):
        entry = defs.get(str(lvl)) or defs.get(lvl) or {}
        if "target_review_minutes" in entry:
            try:
                targets[lvl] = int(entry["target_review_minutes"])
            except (TypeError, ValueError):
                continue
    return targets


def compute_wait_sla(
    *,
    status: str,
    confirmed_priority: Optional[int],
    preliminary_priority: Optional[int],
    requires_immediate_review: bool,
    abstained: bool,
    waiting_minutes: float,
    target_minutes_map: Dict[int, int],
) -> Dict[str, Any]:
    """
    Compare an active pre-consultation patient's wait time against the rubric's target_review_minutes.
    Never flags patients already under consultation or completed.
    """
    if status in ("under_consultation", "completed"):
        return {
            "target_review_minutes": None,
            "wait_breached": False,
            "wait_overdue_minutes": 0.0,
        }

    if status == "referred_emergency":
        eff_lvl = confirmed_priority if confirmed_priority in (1, 2) else 1
    elif confirmed_priority is not None:
        eff_lvl = int(confirmed_priority)
    elif requires_immediate_review or abstained:
        eff_lvl = 2
    elif preliminary_priority is not None:
        eff_lvl = int(preliminary_priority)
    else:
        return {
            "target_review_minutes": None,
            "wait_breached": False,
            "wait_overdue_minutes": 0.0,
        }

    target = target_minutes_map.get(eff_lvl)
    if target is None:
        return {
            "target_review_minutes": None,
            "wait_breached": False,
            "wait_overdue_minutes": 0.0,
        }

    # For P1 (0 min target), trigger breach once waiting >= 1 min so brand-new arrivals aren't instantly red at 0.0m
    breached = waiting_minutes >= 1.0 if target == 0 else waiting_minutes > float(target)
    overdue = round(max(0.0, waiting_minutes - float(target)), 1) if breached else 0.0
    return {
        "target_review_minutes": target,
        "wait_breached": breached,
        "wait_overdue_minutes": overdue,
    }


def _validated_temp_c(temp: Optional[float], unit: Optional[str]) -> Tuple[Optional[float], Optional[str]]:
    if temp is None:
        return None, None
    u = (unit or "").strip().upper()
    if u in ("C", "°C", "CELSIUS"):
        if 25.0 <= temp <= 45.0:
            return float(temp), f"{temp:.1f}°C"
        return None, f"{temp}°C (Mismatch)"
    if u in ("F", "°F", "FAHRENHEIT"):
        if 77.0 <= temp <= 113.0:
            return round((float(temp) - 32.0) * 5.0 / 9.0, 2), f"{temp:.1f}°F"
        return None, f"{temp}°F (Mismatch)"
    return None, f"{temp} (Unit?)"


def build_patient_condition_summary(
    *,
    age: Optional[int],
    age_months: Optional[int] = None,
    pregnant: str = "",
    intake: Any = None,
    assessment: Any = None,
) -> Dict[str, Any]:
    """
    Extract at-a-glance physiological condition & stress badges (temperature stress, hypoxia,
    hemodynamic/BP stress, cardiac/pulse stress, detected red flags, and comorbidities) + vitals summary.
    """
    badges: List[Dict[str, str]] = []
    seen_labels: set[str] = set()

    def add_badge(label: str, category: str, severity: str, detail: str) -> None:
        key = label.lower()
        if key in seen_labels:
            return
        seen_labels.add(key)
        badges.append({"label": label, "category": category, "severity": severity, "detail": detail})

    age_exact = compute_effective_age_years(age, age_months)
    preg_y = str(pregnant or "").strip().upper() == "Y"

    temp_display: Optional[str] = None
    bp_display: Optional[str] = None
    spo2_val: Optional[int] = None
    pulse_val: Optional[int] = None

    if intake is not None:
        raw_temp = getattr(intake, "temperature", None)
        temp_unit = getattr(intake, "temperature_unit", None)
        temp_c, temp_display = _validated_temp_c(raw_temp, temp_unit)

        if raw_temp is not None and temp_c is None:
            add_badge("Temp Unit Mismatch", "temperature", "warning", f"Recorded temperature {temp_display} requires verification")
        elif temp_c is not None:
            if age_exact < 0.25 and temp_c >= 38.0:
                add_badge("Infant Fever Stress", "temperature", "critical", f"Infant <3m temperature {temp_display}")
            elif age_exact < 0.25 and temp_c < 36.0:
                add_badge("Infant Cold Stress", "temperature", "critical", f"Infant <3m low temperature {temp_display}")
            elif temp_c >= 40.0:
                add_badge("Severe Temp / Heat Stress", "temperature", "critical", f"Hyperpyrexia {temp_display} ({temp_c:.1f}°C)")
            elif temp_c >= 39.1:
                add_badge("High Fever / Temp Stress", "temperature", "high", f"High fever {temp_display} ({temp_c:.1f}°C)")
            elif temp_c >= 37.6:
                add_badge("Temp Stress (Fever)", "temperature", "moderate", f"Elevated temperature {temp_display} ({temp_c:.1f}°C)")
            elif temp_c <= 35.0:
                add_badge("Hypothermia / Cold Stress", "temperature", "critical", f"Low core temperature {temp_display} ({temp_c:.1f}°C)")

        spo2 = getattr(intake, "spo2", None)
        if spo2 is not None:
            spo2_val = int(round(spo2))
            if not (30 <= spo2 <= 100):
                add_badge("Invalid SpO2 Reading", "oxygen", "warning", f"Recorded SpO2 {spo2}% out of bounds")
            elif spo2 < 85:
                add_badge(f"Critical Hypoxia ({spo2_val}%)", "oxygen", "critical", f"Critically low SpO2 {spo2_val}%")
            elif spo2 < 92:
                add_badge(f"Hypoxic Stress ({spo2_val}%)", "oxygen", "high", f"Low oxygen saturation {spo2_val}%")
            elif spo2 <= 93:
                add_badge(f"Borderline SpO2 ({spo2_val}%)", "oxygen", "moderate", f"Borderline oxygen {spo2_val}%")

        sbp = getattr(intake, "systolic_bp", None)
        dbp = getattr(intake, "diastolic_bp", None)
        if sbp is not None and dbp is not None:
            bp_display = f"{int(round(sbp))}/{int(round(dbp))}"
            if sbp <= dbp or not (40 <= sbp <= 300) or not (20 <= dbp <= 200):
                add_badge("BP Measurement Conflict", "bp", "warning", f"Contradictory or out-of-range BP {bp_display} mmHg")
            else:
                shock = (
                    (age_exact >= 10.0 and sbp < 80.0)
                    or (age_exact < (1.0 / 12.0) and sbp < 60.0)
                    or ((1.0 / 12.0) <= age_exact < 1.0 and sbp < 70.0)
                    or (1.0 <= age_exact < 10.0 and sbp < (70.0 + 2.0 * age_exact))
                )
                if shock:
                    add_badge("Shock / Critical Low BP", "bp", "critical", f"Shock-range BP {bp_display} mmHg")
                elif age_exact >= 10.0 and sbp <= 90.0:
                    add_badge("Hypotension Stress", "bp", "high", f"Low systolic BP {bp_display} mmHg")
                elif preg_y and (sbp >= 160.0 or dbp >= 110.0):
                    add_badge("Severe Pregnancy HTN", "bp", "critical", f"Severe pregnancy hypertension {bp_display} mmHg")
                elif preg_y and (sbp >= 140.0 or dbp >= 90.0):
                    add_badge("Pregnancy BP Stress", "bp", "high", f"Elevated pregnancy BP {bp_display} mmHg")
                elif age_exact >= 16.0 and sbp >= 220.0:
                    add_badge("Hypertensive Crisis", "bp", "critical", f"Severely elevated BP {bp_display} mmHg")
                elif sbp >= 160.0 or dbp >= 100.0:
                    add_badge("Hypertensive Stress", "bp", "high", f"High blood pressure {bp_display} mmHg")

        hr = getattr(intake, "pulse_rate", None)
        if hr is not None:
            pulse_val = int(round(hr))
            if not (20 <= hr <= 250):
                add_badge("Invalid Pulse Reading", "pulse", "warning", f"Pulse {hr} bpm out of bounds")
            elif age_exact < 8.0 and hr < 60.0:
                add_badge("Pediatric Bradycardia", "pulse", "critical", f"Pediatric pulse {pulse_val} bpm")
            elif (
                (age_exact < 0.25 and hr > 180.0)
                or (0.25 <= age_exact < 3.0 and hr > 160.0)
                or (3.0 <= age_exact < 8.0 and hr > 140.0)
                or (8.0 <= age_exact < 16.0 and (hr > 120.0 or hr <= 40.0))
                or (age_exact >= 16.0 and hr >= 131.0)
            ):
                add_badge(f"Severe Tachycardia ({pulse_val} bpm)", "pulse", "high", f"Danger-zone heart rate {pulse_val} bpm")
            elif age_exact >= 16.0 and hr <= 40.0:
                add_badge(f"Severe Bradycardia ({pulse_val} bpm)", "pulse", "critical", f"Severely low heart rate {pulse_val} bpm")
            elif age_exact >= 16.0 and 111.0 <= hr <= 130.0:
                add_badge(f"Tachycardia ({pulse_val} bpm)", "pulse", "moderate", f"Elevated pulse {pulse_val} bpm")

    if assessment is not None:
        for rf in list(getattr(assessment, "detected_red_flags", None) or []):
            clean = RF_LABELS.get(rf)
            if not clean:
                # Preserve descriptive text rules cleanly while avoiding duplicate thermal labels
                clean = re.sub(r"\s*\(matched:.*\)$", "", str(rf)).strip()
            if clean:
                add_badge(clean[:34], "red_flag", "high", str(rf))

    if intake is not None:
        known = getattr(intake, "known_conditions", "") or ""
        for part in re.split(r"[;,/]+", known):
            cleaned = part.strip()
            if cleaned and len(cleaned) >= 2 and cleaned.lower() not in ("none", "nil", "no", "na", "n/a"):
                add_badge(cleaned[:26], "history", "info", f"Known condition: {cleaned}")

    badges.sort(key=lambda b: SEVERITY_ORDER.get(b["severity"], 9))
    return {
        "condition_badges": badges,
        "vitals_summary": {
            "temp_display": temp_display,
            "bp_display": bp_display,
            "spo2": spo2_val,
            "pulse_rate": pulse_val,
        },
    }
