"""Feature engineering, official Primer Section 8 vital rules, and strict non-silent vital validation for MedNex."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.text_features import (
    MultilingualComplaintVectorizer,
    OFFICIAL_RF_KEYWORDS,
    is_uninformative_complaint,
    normalize_complaint_text,
)


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return None if np.isnan(f) else f
    except (TypeError, ValueError):
        return None


def compute_effective_age_years(age_years: Any, age_months: Any = None) -> float:
    """Compute exact age in years using age_months when provided for children under 2."""
    am = _to_float(age_months)
    if am is not None and am >= 0.0:
        return am / 12.0
    ay = _to_float(age_years)
    return 0.0 if ay is None else max(0.0, ay)


def clean_h1_vitals(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean mis-entered OPD vital signs per Primer Section 7 & 8 for ML feature & rule processing.
    Handles swapped BP (e.g. 80/130), BP 0/0, Fahrenheit entered in Celsius column (86-113),
    and impossible typos (e.g. SpO2 999), while recording explicit anomaly flags.
    """
    age_exact = compute_effective_age_years(row.get("age", row.get("age_years")), row.get("age_months"))
    sbp_raw = _to_float(row.get("systolic_bp", row.get("bp_systolic")))
    dbp_raw = _to_float(row.get("diastolic_bp", row.get("bp_diastolic")))
    pulse_raw = _to_float(row.get("pulse_rate", row.get("pulse_bpm")))
    temp_raw = _to_float(row.get("temperature", row.get("temp_c")))
    temp_unit = str(row.get("temperature_unit") or "C").strip().upper()
    spo2_raw = _to_float(row.get("spo2", row.get("spo2_pct")))

    bp_swapped_flag = 0.0
    impossible_vital_flag = 0.0
    temp_f_in_c_flag = 0.0

    sbp = np.nan
    dbp = np.nan
    if sbp_raw is not None and dbp_raw is not None and sbp_raw > 0 and dbp_raw > 0:
        if sbp_raw < dbp_raw:
            sbp_raw, dbp_raw = dbp_raw, sbp_raw
            bp_swapped_flag = 1.0
        if 35.0 <= sbp_raw <= 260.0 and 20.0 <= dbp_raw <= 160.0 and sbp_raw > dbp_raw:
            sbp = sbp_raw
            dbp = dbp_raw
        else:
            impossible_vital_flag = 1.0
    elif sbp_raw is not None or dbp_raw is not None:
        if (sbp_raw is not None and sbp_raw != 0.0) or (dbp_raw is not None and dbp_raw != 0.0):
            impossible_vital_flag = 1.0

    hr = np.nan
    if pulse_raw is not None:
        if 25.0 <= pulse_raw <= 250.0:
            hr = pulse_raw
        elif pulse_raw != 0.0:
            impossible_vital_flag = 1.0

    temp_c = np.nan
    if temp_raw is not None:
        if temp_unit in ("F", "°F", "FAHRENHEIT"):
            if 86.0 <= temp_raw <= 113.0:
                temp_c = (temp_raw - 32.0) * 5.0 / 9.0
            else:
                impossible_vital_flag = 1.0
        else:
            if 86.0 <= temp_raw <= 113.0:
                temp_c = (temp_raw - 32.0) * 5.0 / 9.0
                temp_f_in_c_flag = 1.0
            elif 30.0 <= temp_raw <= 45.0:
                temp_c = temp_raw
            elif temp_raw != 0.0:
                impossible_vital_flag = 1.0

    spo2 = np.nan
    if spo2_raw is not None:
        if 50.0 <= spo2_raw <= 100.0:
            spo2 = spo2_raw
        elif spo2_raw != 0.0:
            impossible_vital_flag = 1.0

    usable_vitals_count = float(
        int(not np.isnan(sbp) and not np.isnan(dbp))
        + int(not np.isnan(hr))
        + int(not np.isnan(temp_c))
        + int(not np.isnan(spo2))
    )

    return {
        "age_exact": age_exact,
        "sbp": sbp,
        "dbp": dbp,
        "hr": hr,
        "temp_c": temp_c,
        "spo2": spo2,
        "usable_vitals_count": usable_vitals_count,
        "bp_swapped_flag": bp_swapped_flag,
        "temp_f_in_c_flag": temp_f_in_c_flag,
        "impossible_vital_flag": impossible_vital_flag,
    }


def evaluate_primer_vitals(
    age_exact: float,
    pregnant: str,
    sbp: float,
    dbp: float,
    hr: float,
    temp_c: float,
    spo2: float,
) -> Tuple[Optional[int], List[str], List[str]]:
    """
    Apply exact H1 Primer Section 3 Step A / Step B / Step C vital-sign thresholds.
    Returns (vital_level_or_None, matched_rule_ids, auto_red_flags).
    """
    rules: List[str] = []
    auto_flags: List[str] = []
    preg_y = str(pregnant or "").strip().upper() == "Y"

    # Step A: Level 1 critical vitals
    if not np.isnan(spo2) and spo2 < 85.0:
        rules.append("H1-L1-SPO2")
    if not np.isnan(sbp):
        if age_exact >= 10.0 and sbp < 80.0:
            rules.append("H1-L1-SHOCK-ADULT")
        elif age_exact < (1.0 / 12.0) and sbp < 60.0:
            rules.append("H1-L1-SHOCK-PALS")
        elif (1.0 / 12.0) <= age_exact < 1.0 and sbp < 70.0:
            rules.append("H1-L1-SHOCK-PALS")
        elif 1.0 <= age_exact < 10.0 and sbp < (70.0 + 2.0 * age_exact):
            rules.append("H1-L1-SHOCK-PALS")
    if not np.isnan(hr) and age_exact < 8.0 and hr < 60.0:
        rules.append("H1-L1-BRADY-CHILD")

    if rules:
        return 1, rules, auto_flags

    # Step B: Level 2 danger-zone vitals
    if not np.isnan(spo2) and spo2 < 92.0:
        rules.append("H1-L2-SPO2")
    if not np.isnan(temp_c) and temp_c <= 35.0:
        rules.append("H1-L2-HYPOTHERMIA")
    if not np.isnan(hr):
        if age_exact < 0.25 and hr > 180.0:
            rules.append("H1-L2-HR-INFANT")
        elif 0.25 <= age_exact < 3.0 and hr > 160.0:
            rules.append("H1-L2-HR-TODDLER")
        elif 3.0 <= age_exact < 8.0 and hr > 140.0:
            rules.append("H1-L2-HR-CHILD")
        elif 8.0 <= age_exact < 16.0 and (hr > 120.0 or hr <= 40.0):
            rules.append("H1-L2-HR-SCHOOL")
        elif age_exact >= 16.0 and (hr >= 131.0 or hr <= 40.0):
            rules.append("H1-L2-HR-ADULT")
    if not np.isnan(sbp):
        if age_exact >= 10.0 and sbp <= 90.0:
            rules.append("H1-L2-HYPOTENSION")
        if age_exact >= 16.0 and sbp >= 220.0:
            rules.append("H1-L2-SEVERE-HTN")
    if preg_y and ((not np.isnan(sbp) and sbp >= 160.0) or (not np.isnan(dbp) and dbp >= 110.0)):
        rules.append("H1-L2-PREG-BP")
    if age_exact < 0.25 and not np.isnan(temp_c):
        if temp_c >= 38.0:
            rules.append("H1-L2-INFANT-FEVER")
            auto_flags.append("RF_HIGH_FEVER_INFANT")
        elif temp_c < 36.0:
            rules.append("H1-L2-INFANT-LOW-TEMP")

    if rules:
        return 2, rules, auto_flags

    # Step C: Level 3 amber vitals
    if not np.isnan(spo2) and 92.0 <= spo2 <= 93.0:
        rules.append("H1-L3-SPO2")
    if age_exact >= 0.25 and not np.isnan(temp_c) and temp_c >= 39.1:
        rules.append("H1-L3-HIGH-FEVER")
    if age_exact >= 16.0 and not np.isnan(hr) and 111.0 <= hr <= 130.0:
        rules.append("H1-L3-TACHY")
    if preg_y and (
        (not np.isnan(sbp) and 140.0 <= sbp <= 159.0)
        or (not np.isnan(dbp) and 90.0 <= dbp <= 109.0)
    ):
        rules.append("H1-L3-PREG-AMBER-BP")

    if rules:
        return 3, rules, auto_flags

    return None, [], auto_flags


def parse_validated_vitals(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Strict vital validation without silently converting bad temperature units or contradictory BP.
    Used by the interactive UI Safety Engine and legacy preprocessing tests.
    """
    age = compute_effective_age_years(row.get("age", row.get("age_years")), row.get("age_months"))
    if not (0.0 <= age <= 120.0):
        age = np.nan

    duration = _to_float(row.get("symptom_duration_hours"))
    if duration is not None and not (0.0 <= duration <= 87600.0):
        duration = np.nan

    sbp = _to_float(row.get("systolic_bp", row.get("bp_systolic")))
    dbp = _to_float(row.get("diastolic_bp", row.get("bp_diastolic")))
    bp_invalid = 0.0
    if sbp is not None and not (35.0 <= sbp <= 300.0):
        sbp = np.nan
        bp_invalid = 1.0
    if dbp is not None and not (20.0 <= dbp <= 200.0):
        dbp = np.nan
        bp_invalid = 1.0
    if sbp is not None and dbp is not None and not np.isnan(sbp) and not np.isnan(dbp) and sbp <= dbp:
        sbp = np.nan
        dbp = np.nan
        bp_invalid = 1.0

    pulse = _to_float(row.get("pulse_rate", row.get("pulse_bpm")))
    pulse_invalid = 0.0
    if pulse is not None and not (20.0 <= pulse <= 250.0):
        pulse = np.nan
        pulse_invalid = 1.0

    spo2 = _to_float(row.get("spo2", row.get("spo2_pct")))
    spo2_invalid = 0.0
    if spo2 is not None and not (30.0 <= spo2 <= 100.0):
        spo2 = np.nan
        spo2_invalid = 1.0

    raw_temp = _to_float(row.get("temperature", row.get("temp_c")))
    unit_raw = str(row.get("temperature_unit") or "").strip().upper()
    temp_c = np.nan
    temp_invalid = 0.0
    temp_unit_status = "missing"

    if raw_temp is not None and not np.isnan(raw_temp):
        if unit_raw in ("C", "°C", "CELSIUS"):
            if 25.0 <= raw_temp <= 45.0:
                temp_c = raw_temp
                temp_unit_status = "valid_c"
            else:
                temp_invalid = 1.0
                temp_unit_status = "invalid_c"
        elif unit_raw in ("F", "°F", "FAHRENHEIT"):
            if 77.0 <= raw_temp <= 113.0:
                temp_c = (raw_temp - 32.0) * 5.0 / 9.0
                temp_unit_status = "valid_f"
            else:
                temp_invalid = 1.0
                temp_unit_status = "invalid_f"
        else:
            temp_invalid = 1.0
            temp_unit_status = "missing_unit"
    else:
        temp_unit_status = "not_recorded"

    core_vals = [sbp, dbp, pulse, temp_c, spo2]
    missing_vitals_count = float(sum(1 for v in core_vals if v is None or (isinstance(v, float) and np.isnan(v))))

    pulse_pressure = (sbp - dbp) if (sbp is not None and dbp is not None and not np.isnan(sbp) and not np.isnan(dbp)) else np.nan
    shock_index = (pulse / sbp) if (pulse is not None and sbp is not None and not np.isnan(pulse) and not np.isnan(sbp) and sbp > 0) else np.nan
    map_val = (dbp + (sbp - dbp) / 3.0) if not np.isnan(pulse_pressure) else np.nan

    sex_raw = str(row.get("sex") or "unknown").strip().lower()
    sex_map = {"m": "male", "male": "male", "f": "female", "female": "female", "other": "other"}
    sex = sex_map.get(sex_raw, "unknown")

    complaint = str(row.get("chief_complaint") or "").strip()
    conditions = str(row.get("known_conditions") or "").strip()
    meds = str(row.get("current_medications") or "").strip()
    notes = str(row.get("additional_observations") or "").strip()
    combined_text = " ".join(part for part in (complaint, conditions, meds, notes) if part).strip()

    return {
        "age": np.nan if age is None else age,
        "symptom_duration_hours": np.nan if duration is None else duration,
        "systolic_bp": np.nan if sbp is None else sbp,
        "diastolic_bp": np.nan if dbp is None else dbp,
        "pulse_rate": np.nan if pulse is None else pulse,
        "temperature_c": temp_c,
        "spo2": np.nan if spo2 is None else spo2,
        "pulse_pressure": pulse_pressure,
        "mean_arterial_pressure": map_val,
        "shock_index": shock_index,
        "missing_vitals_count": missing_vitals_count,
        "invalid_vital_flag": float(max(bp_invalid, pulse_invalid, spo2_invalid, temp_invalid)),
        "invalid_temp_unit_flag": temp_invalid,
        "sex": sex,
        "temp_unit_status": temp_unit_status,
        "combined_text": combined_text,
    }


def _age_hr_l2_limit(age_exact: float) -> float:
    if age_exact < 0.25:
        return 180.0
    if age_exact < 3.0:
        return 160.0
    if age_exact < 8.0:
        return 140.0
    if age_exact < 16.0:
        return 120.0
    return 131.0


def _age_sbp_l1_limit(age_exact: float) -> float:
    if age_exact < (1.0 / 12.0):
        return 60.0
    if age_exact < 1.0:
        return 70.0
    if age_exact < 10.0:
        return 70.0 + 2.0 * age_exact
    return 80.0


def extract_h1_row_features(row: Dict[str, Any]) -> Dict[str, Any]:
    """Build rich domain-engineered row dictionary with clinical Primer & interaction features."""
    cleaned = clean_h1_vitals(row)
    age_exact = cleaned["age_exact"]
    sbp, dbp, hr, temp_c, spo2 = cleaned["sbp"], cleaned["dbp"], cleaned["hr"], cleaned["temp_c"], cleaned["spo2"]

    preg_raw = str(row.get("pregnant") or "").strip().upper()
    pregnant_cat = preg_raw if preg_raw in ("Y", "N", "UNKNOWN") else "NA"

    arr_raw = str(row.get("arrival_mode") or "walk-in").strip().lower()
    if "ambulance" in arr_raw:
        arrival_mode = "ambulance-referred"
    elif "family" in arr_raw:
        arrival_mode = "brought by family"
    else:
        arrival_mode = "walk-in"

    sex_raw = str(row.get("sex") or "unknown").strip().lower()
    sex_map = {"m": "male", "male": "male", "f": "female", "female": "female", "other": "other"}
    sex = sex_map.get(sex_raw, "unknown")

    vital_lvl, _, _ = evaluate_primer_vitals(age_exact, pregnant_cat, sbp, dbp, hr, temp_c, spo2)

    pulse_pressure = (sbp - dbp) if (not np.isnan(sbp) and not np.isnan(dbp)) else np.nan
    shock_index = (hr / sbp) if (not np.isnan(hr) and not np.isnan(sbp) and sbp > 0) else np.nan
    map_val = (dbp + (sbp - dbp) / 3.0) if not np.isnan(pulse_pressure) else np.nan

    hr_l2_lim = _age_hr_l2_limit(age_exact)
    sbp_l1_lim = _age_sbp_l1_limit(age_exact)
    hr_l2_ratio = (hr / hr_l2_lim) if not np.isnan(hr) else np.nan
    bp_shock_margin = (sbp - sbp_l1_lim) if not np.isnan(sbp) else np.nan
    bp_hypo_margin = (sbp - 90.0) if (age_exact >= 10.0 and not np.isnan(sbp)) else bp_shock_margin
    temp_fever_excess = (temp_c - (38.0 if age_exact < 0.25 else 39.1)) if not np.isnan(temp_c) else np.nan
    spo2_deficit = max(0.0, 94.0 - spo2) if not np.isnan(spo2) else np.nan

    complaint = normalize_complaint_text(str(row.get("chief_complaint") or ""))
    conditions = normalize_complaint_text(str(row.get("known_conditions") or ""))
    meds = normalize_complaint_text(str(row.get("current_medications") or ""))
    notes = normalize_complaint_text(str(row.get("additional_observations") or ""))

    history_text = f"{conditions} {meds} {notes}".strip()
    history_low = history_text.lower()
    comp_low = complaint.lower()
    all_low = f"{comp_low} {history_low}".strip()

    is_dm = float(any(k in history_low for k in ("dm", "diab", "sugar", "madhumeh", "metformin", "glimep", "glucochand", "insulin")))
    is_eld = float(age_exact >= 60.0)
    is_preg = float(pregnant_cat == "Y")
    is_u5 = float(age_exact < 5.0)
    is_u15 = float(age_exact < 15.0)
    is_chemo = float(any(k in all_low for k in ("chemo", "cancer", "oncol")))

    has_fever_word = float(any(k in comp_low for k in ("fever", "bukhar", "bukhaar", "jwar", "taap", "hararat", "badan garam", "badan gram", "बुखार", "జ్వరం")))
    has_sweat_or_gas = float(any(k in comp_low for k in ("sweat", "pasina", "viyarvi", "chematalu", "ghabrahat", "kangaru", "kadupulo manta", "pet mein gas", "gas ", "aayasam", "neerasam", "sorvaa", "dizzy", "chakkar")))
    has_bleed_word = float(any(k in comp_low for k in ("khoon", "bleed", "bledeing", "raktam", "rokto", "spotting")))
    has_dengue_excl = float(any(k in comp_low for k in ("loose motion", "dast", "virechana", "urine burn", "peshab mein jalan", "safed paani", "jaundice", "peeliya")))
    has_dengue_warn = float(any(k in comp_low for k in OFFICIAL_RF_KEYWORDS["RF_DENGUE_WARNING"]))
    has_sensorium_word = float(any(k in comp_low for k in OFFICIAL_RF_KEYWORDS["RF_ALTERED_SENSORIUM"]))
    has_vomit_all = float(any(k in comp_low for k in ("vomiting everything", "jo bhi khaye ulti", "kuch nahi tik", "not drinking", "paani nahi", "doodh nahi", "sust", "lethargic")))

    return {
        "age_exact": age_exact,
        "is_infant_lt3m": float(age_exact < 0.25),
        "is_under_5": is_u5,
        "is_child_lt12": float(age_exact < 12.0),
        "is_elderly_60": is_eld,
        "is_pregnant": is_preg,
        "is_ambulance": float(arrival_mode == "ambulance-referred"),
        "is_brought_by_family": float(arrival_mode == "brought by family"),
        "systolic_bp": sbp,
        "diastolic_bp": dbp,
        "pulse_rate": hr,
        "temperature_c": temp_c,
        "spo2": spo2,
        "pulse_pressure": pulse_pressure,
        "mean_arterial_pressure": map_val,
        "shock_index": shock_index,
        "hr_l2_ratio": hr_l2_ratio,
        "bp_shock_margin": bp_shock_margin,
        "bp_hypo_margin": bp_hypo_margin,
        "temp_fever_excess": temp_fever_excess,
        "spo2_deficit": spo2_deficit,
        "usable_vitals_count": cleaned["usable_vitals_count"],
        "bp_swapped_flag": cleaned["bp_swapped_flag"],
        "temp_f_in_c_flag": cleaned["temp_f_in_c_flag"],
        "impossible_vital_flag": cleaned["impossible_vital_flag"],
        "primer_l1_vital": float(vital_lvl == 1),
        "primer_l2_vital": float(vital_lvl == 2),
        "primer_l3_vital": float(vital_lvl == 3),
        "primer_vital_tier": float(vital_lvl if vital_lvl is not None else 0),
        "uninformative_complaint": float(is_uninformative_complaint(complaint)),
        "has_diabetes": is_dm,
        "on_insulin": float("insulin" in history_low or "insulin" in comp_low),
        "has_hypertension": float(any(k in history_low for k in ("htn", "bp", "hypertens", "amlodip", "amlochand", "telmis", "losartan"))),
        "on_chemo": is_chemo,
        "has_asthma_copd": float(any(k in history_low for k in ("asthma", "copd", "inhaler", "budesonide", "salbutamol", "dama"))),
        "has_epilepsy": float(any(k in history_low for k in ("epilep", "mirgi", "seizure", "levetir", "phenytoin", "valpro"))),
        "has_tb": float(any(k in all_low for k in ("tb", "tubercul", "dots", "akt", "vajan kami"))),
        "has_heart_disease": float(any(k in history_low for k in ("ihd", "cad", "heart", "angina", "aspirin", "clopidogrel", "atorva", "dil"))),
        "elderly_or_dm": float(is_eld or is_dm),
        "cardiac_equiv_cue": float((is_eld > 0.0 or is_dm > 0.0) and has_sweat_or_gas > 0.0),
        "pregnant_bleed_cue": float(is_preg > 0.0 and has_bleed_word > 0.0),
        "pregnant_eclampsia_cue": float(is_preg > 0.0 and any(k in comp_low for k in ("blurred vision", "dhundhla", "swelling", "sooj", "headache", "sar dard", "fits", "jhatke"))),
        "dengue_warning_cue": float(has_fever_word > 0.0 and has_dengue_warn > 0.0 and has_dengue_excl == 0.0),
        "child_danger_cue": float(is_u5 > 0.0 and has_vomit_all > 0.0),
        "sepsis_interaction_cue": float(has_fever_word > 0.0 and ((not is_u15 and has_sensorium_word > 0.0) or is_chemo > 0.0 or any(k in comp_low for k in OFFICIAL_RF_KEYWORDS["RF_SEPSIS_SIGNS"]))),
        "meningitis_interaction_cue": float(has_fever_word > 0.0 and ((is_u15 and has_sensorium_word > 0.0) or any(k in comp_low for k in OFFICIAL_RF_KEYWORDS["RF_MENINGITIS_SIGNS"]))),
        "tachy_complaint_cue": float(any(k in comp_low for k in ("beating vry fast", "heart beating fast", "heart racing", "dil tez", "gunde dada", "palpitation"))),
        "zero_resource_cue": float(any(k in comp_low for k in ("refill", "prescription", "certificate", "follow up", "dawai likh", "koi badi baat nahi", "small problem", "chhota", "slight", "bas dawai"))),
        "multi_resource_cue": float(any(k in comp_low for k in ("fracture", "x-ray", "scan", "ultrasound", "swollen and bent", "deformed", "stone", "pathri", "appendi", "cataract", "seeti jaisi awaaz", "wheeze"))),
        "sex": sex,
        "pregnant_cat": pregnant_cat,
        "arrival_mode": arrival_mode,
        "complaint_text": f"[age:{'inf' if age_exact < 0.25 else 'u5' if age_exact < 5 else 'u12' if age_exact < 12 else 'eld' if age_exact >= 60 else 'ad'}] [sex:{sex}] [arr:{arrival_mode}] [preg:{pregnant_cat}] [dm:{int(is_dm)}] [vl:{vital_lvl or 0}] {complaint}".strip(),
        "history_text": history_text,
    }


class IntakeFrameBuilder(BaseEstimator, TransformerMixin):
    """Transforms raw intake records DataFrame into sanitized numerical, categorical, and text columns."""

    NUMERIC_COLS: List[str] = [
        "age",
        "symptom_duration_hours",
        "systolic_bp",
        "diastolic_bp",
        "pulse_rate",
        "temperature_c",
        "spo2",
        "pulse_pressure",
        "mean_arterial_pressure",
        "shock_index",
        "missing_vitals_count",
        "invalid_vital_flag",
        "invalid_temp_unit_flag",
    ]
    CATEGORICAL_COLS: List[str] = ["sex", "temp_unit_status"]
    TEXT_COL: str = "combined_text"

    def fit(self, X: pd.DataFrame, y=None):
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        if isinstance(X, dict):
            rows = [parse_validated_vitals(X)]
        else:
            records = X.to_dict(orient="records")
            rows = [parse_validated_vitals(r) for r in records]
        return pd.DataFrame(rows)


class H1FrameBuilder(BaseEstimator, TransformerMixin):
    """Transforms official H1 intake records DataFrame into rich domain-engineered features."""

    NUMERIC_COLS: List[str] = [
        "age_exact",
        "is_infant_lt3m",
        "is_under_5",
        "is_child_lt12",
        "is_elderly_60",
        "is_pregnant",
        "is_ambulance",
        "is_brought_by_family",
        "systolic_bp",
        "diastolic_bp",
        "pulse_rate",
        "temperature_c",
        "spo2",
        "pulse_pressure",
        "mean_arterial_pressure",
        "shock_index",
        "hr_l2_ratio",
        "bp_shock_margin",
        "bp_hypo_margin",
        "temp_fever_excess",
        "spo2_deficit",
        "usable_vitals_count",
        "bp_swapped_flag",
        "temp_f_in_c_flag",
        "impossible_vital_flag",
        "primer_l1_vital",
        "primer_l2_vital",
        "primer_l3_vital",
        "primer_vital_tier",
        "uninformative_complaint",
        "has_diabetes",
        "on_insulin",
        "has_hypertension",
        "on_chemo",
        "has_asthma_copd",
        "has_epilepsy",
        "has_tb",
        "has_heart_disease",
        "elderly_or_dm",
        "cardiac_equiv_cue",
        "pregnant_bleed_cue",
        "pregnant_eclampsia_cue",
        "dengue_warning_cue",
        "child_danger_cue",
        "sepsis_interaction_cue",
        "meningitis_interaction_cue",
        "tachy_complaint_cue",
        "zero_resource_cue",
        "multi_resource_cue",
    ]
    CATEGORICAL_COLS: List[str] = ["sex", "pregnant_cat", "arrival_mode"]
    COMPLAINT_COL: str = "complaint_text"
    HISTORY_COL: str = "history_text"

    def fit(self, X: pd.DataFrame, y=None):
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        if isinstance(X, dict):
            rows = [extract_h1_row_features(X)]
        else:
            rows = [extract_h1_row_features(r) for r in X.to_dict(orient="records")]
        return pd.DataFrame(rows)


def build_feature_preprocessor() -> Pipeline:
    """Build baseline leak-free sklearn preprocessing pipeline."""
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="constant", fill_value="missing")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    col_transformer = ColumnTransformer(
        transformers=[
            ("num", numeric_pipeline, IntakeFrameBuilder.NUMERIC_COLS),
            ("cat", categorical_pipeline, IntakeFrameBuilder.CATEGORICAL_COLS),
            ("txt", MultilingualComplaintVectorizer(), IntakeFrameBuilder.TEXT_COL),
        ],
        sparse_threshold=0.3,
    )
    return Pipeline(
        steps=[
            ("builder", IntakeFrameBuilder()),
            ("features", col_transformer),
        ]
    )


def build_h1_feature_preprocessor() -> Pipeline:
    """Build high-dimensional multilingual + clinical H1 feature pipeline."""
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="constant", fill_value="missing")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    history_tfidf = TfidfVectorizer(
        max_features=2500,
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=2,
    )
    col_transformer = ColumnTransformer(
        transformers=[
            ("num", numeric_pipeline, H1FrameBuilder.NUMERIC_COLS),
            ("cat", categorical_pipeline, H1FrameBuilder.CATEGORICAL_COLS),
            ("complaint", MultilingualComplaintVectorizer(max_word_features=7000, max_char_features=9000), H1FrameBuilder.COMPLAINT_COL),
            ("history", history_tfidf, H1FrameBuilder.HISTORY_COL),
        ],
        sparse_threshold=0.3,
    )
    return Pipeline(
        steps=[
            ("builder", H1FrameBuilder()),
            ("features", col_transformer),
        ]
    )
