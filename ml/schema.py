"""Dataset schema validation and official H1 dataset column normalization for MedNex."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple
import pandas as pd

OFFICIAL_DEPARTMENTS: List[str] = [
    "Emergency/Casualty",
    "General Medicine",
    "Paediatrics",
    "Obstetrics & Gynaecology",
    "General Surgery",
    "Orthopaedics",
    "ENT",
    "Ophthalmology",
    "Dermatology",
    "Psychiatry",
    "Dental",
    "Cardiology",
    "Pulmonology/Chest & TB",
]

DEFAULT_DEPARTMENTS: List[str] = OFFICIAL_DEPARTMENTS

OFFICIAL_RED_FLAG_CODES: List[str] = [
    "RF_CHEST_PAIN_CARDIAC",
    "RF_STROKE_SIGNS",
    "RF_RESP_DISTRESS",
    "RF_ALTERED_SENSORIUM",
    "RF_SEIZURE",
    "RF_SEVERE_BLEEDING",
    "RF_PREGNANCY_BLEEDING",
    "RF_ECLAMPSIA_SIGNS",
    "RF_REDUCED_FETAL_MOVEMENT",
    "RF_POISONING",
    "RF_SNAKEBITE",
    "RF_SCORPION_STING",
    "RF_SEVERE_DEHYDRATION",
    "RF_HIGH_FEVER_INFANT",
    "RF_CHILD_DANGER_SIGNS",
    "RF_SEPSIS_SIGNS",
    "RF_MENINGITIS_SIGNS",
    "RF_DENGUE_WARNING",
    "RF_SUICIDAL",
    "RF_ACUTE_PSYCHOSIS_AGITATION",
    "RF_TRAUMA_MAJOR",
    "RF_ANAPHYLAXIS",
    "RF_DKA_SIGNS",
    "RF_HYPOGLYCAEMIA",
    "RF_HEAT_STROKE",
    "RF_ACUTE_ABDOMEN",
    "RF_THUNDERCLAP_HEADACHE",
    "RF_TESTICULAR_TORSION",
    "RF_EYE_EMERGENCY",
    "RF_BURNS_MAJOR",
]

VALID_TRIAGE_LEVELS: List[int] = [1, 2, 3, 4, 5]

REQUIRED_INPUT_COLUMNS: List[str] = [
    "age",
    "sex",
    "chief_complaint",
    "systolic_bp",
    "diastolic_bp",
    "pulse_rate",
    "temperature",
    "temperature_unit",
    "spo2",
    "known_conditions",
    "current_medications",
]

LABEL_COLUMNS: List[str] = ["triage_level", "department"]

# Guard against accidental leakage of hidden organizer evaluation columns
FORBIDDEN_LEAKAGE_COLUMNS = {
    "hidden_label",
    "hidden_triage_level",
    "hidden_department",
    "eval_target",
    "ground_truth_eval",
    "test_label",
    "organizer_hidden_priority",
}

COLUMN_ALIASES: Dict[str, str] = {
    "patient_age": "age",
    "age_years": "age",
    "gender": "sex",
    "complaint": "chief_complaint",
    "symptoms": "chief_complaint",
    "symptom_text": "chief_complaint",
    "duration_hours": "symptom_duration_hours",
    "symptom_duration": "symptom_duration_hours",
    "sbp": "systolic_bp",
    "bp_systolic": "systolic_bp",
    "dbp": "diastolic_bp",
    "bp_diastolic": "diastolic_bp",
    "heart_rate": "pulse_rate",
    "hr": "pulse_rate",
    "pulse": "pulse_rate",
    "pulse_bpm": "pulse_rate",
    "temp": "temperature",
    "temp_c": "temperature",
    "body_temperature": "temperature",
    "temp_unit": "temperature_unit",
    "oxygen_saturation": "spo2",
    "spo2_pct": "spo2",
    "comorbidities": "known_conditions",
    "medical_history": "known_conditions",
    "medications": "current_medications",
    "observations": "additional_observations",
    "notes": "additional_observations",
    "priority": "triage_level",
    "esi_level": "triage_level",
    "triage_category": "triage_level",
    "assigned_department": "department",
    "dept": "department",
}


@dataclass
class SchemaValidationReport:
    valid: bool
    row_count: int
    columns_present: List[str]
    missing_columns: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    departments_found: List[str] = field(default_factory=list)
    triage_distribution: Dict[str, int] = field(default_factory=dict)


def validate_and_normalize_dataframe(
    df: pd.DataFrame,
    require_labels: bool = True,
) -> Tuple[pd.DataFrame, SchemaValidationReport]:
    """Validate dataset columns, reject hidden evaluation leakage columns, and normalize aliases."""
    normalized = df.copy()
    has_temp_c_col = "temp_c" in {c.strip().lower() for c in normalized.columns}

    rename_map = {
        col: COLUMN_ALIASES[col.strip().lower()]
        for col in normalized.columns
        if col.strip().lower() in COLUMN_ALIASES and COLUMN_ALIASES[col.strip().lower()] not in normalized.columns
    }
    if rename_map:
        normalized = normalized.rename(columns=rename_map)

    normalized.columns = [c.strip() for c in normalized.columns]

    errors: List[str] = []
    warnings: List[str] = []

    leakage_cols = [c for c in normalized.columns if c.lower() in FORBIDDEN_LEAKAGE_COLUMNS]
    if leakage_cols:
        errors.append(
            f"Potential data leakage detected: forbidden evaluation column(s) present: {leakage_cols}"
        )

    expected = list(REQUIRED_INPUT_COLUMNS) + (list(LABEL_COLUMNS) if require_labels else [])
    missing_cols = [c for c in expected if c not in normalized.columns]

    for opt_text in ("known_conditions", "current_medications", "additional_observations", "pregnant", "arrival_mode"):
        if opt_text not in normalized.columns:
            normalized[opt_text] = ""
            if opt_text in missing_cols:
                missing_cols.remove(opt_text)
                warnings.append(f"Optional column '{opt_text}' not found; initialized as empty string.")

    for opt_num in ("symptom_duration_hours", "age_months"):
        if opt_num not in normalized.columns:
            normalized[opt_num] = float("nan")

    if "temperature_unit" not in normalized.columns and "temperature" in normalized.columns:
        normalized["temperature_unit"] = "C" if has_temp_c_col else ""
        if "temperature_unit" in missing_cols:
            missing_cols.remove("temperature_unit")
            if not has_temp_c_col:
                warnings.append("Column 'temperature_unit' missing; kept explicit empty string (never assumed).")

    if missing_cols:
        errors.append(f"Missing required schema columns: {missing_cols}")

    for text_col in ("chief_complaint", "known_conditions", "current_medications", "additional_observations", "pregnant", "arrival_mode"):
        if text_col in normalized.columns:
            normalized[text_col] = normalized[text_col].fillna("").astype(str)

    for num_col in ("age", "age_months", "symptom_duration_hours", "systolic_bp", "diastolic_bp", "pulse_rate", "temperature", "spo2"):
        if num_col in normalized.columns:
            normalized[num_col] = pd.to_numeric(normalized[num_col], errors="coerce")

    triage_dist: Dict[str, int] = {}
    departments_found: List[str] = []

    if require_labels and not errors:
        normalized["triage_level"] = pd.to_numeric(normalized["triage_level"], errors="coerce")
        invalid_triage = normalized["triage_level"].isna() | ~normalized["triage_level"].isin(VALID_TRIAGE_LEVELS)
        if invalid_triage.any():
            count_bad = int(invalid_triage.sum())
            errors.append(f"Found {count_bad} rows with invalid or missing triage_level outside {VALID_TRIAGE_LEVELS}.")
        else:
            normalized["triage_level"] = normalized["triage_level"].astype(int)
            triage_dist = {
                str(k): int(v) for k, v in normalized["triage_level"].value_counts().sort_index().items()
            }

        normalized["department"] = normalized["department"].fillna("").astype(str).str.strip()
        if (normalized["department"] == "").any():
            errors.append("Found rows with empty department label.")
        departments_found = sorted(normalized["department"].unique().tolist())

    report = SchemaValidationReport(
        valid=len(errors) == 0,
        row_count=len(normalized),
        columns_present=list(normalized.columns),
        missing_columns=missing_cols,
        warnings=warnings,
        errors=errors,
        departments_found=departments_found,
        triage_distribution=triage_dist,
    )
    return normalized, report
