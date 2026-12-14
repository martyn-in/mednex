"""Dataset schema validation and official dataset column normalization for MedNex."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import pandas as pd

DEFAULT_DEPARTMENTS: List[str] = [
    "General Medicine",
    "Emergency Medicine",
    "Cardiology",
    "Orthopedics",
    "Neurology",
    "Pediatrics",
    "Pulmonology",
    "ENT",
]

VALID_TRIAGE_LEVELS: List[int] = [1, 2, 3, 4, 5]

REQUIRED_INPUT_COLUMNS: List[str] = [
    "age",
    "sex",
    "chief_complaint",
    "symptom_duration_hours",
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
    "temp": "temperature",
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

    # Ensure optional text columns exist even if missing from minimal official CSV
    for opt_text in ("known_conditions", "current_medications", "additional_observations"):
        if opt_text not in normalized.columns:
            normalized[opt_text] = ""
            if opt_text in missing_cols:
                missing_cols.remove(opt_text)
                warnings.append(f"Optional column '{opt_text}' not found; initialized as empty string.")

    if "temperature_unit" not in normalized.columns and "temperature" in normalized.columns:
        normalized["temperature_unit"] = ""
        if "temperature_unit" in missing_cols:
            missing_cols.remove("temperature_unit")
            warnings.append("Column 'temperature_unit' missing; kept explicit empty string (never assumed).")

    if missing_cols:
        errors.append(f"Missing required schema columns: {missing_cols}")

    if "chief_complaint" in normalized.columns:
        normalized["chief_complaint"] = normalized["chief_complaint"].fillna("").astype(str)

    for num_col in ("age", "symptom_duration_hours", "systolic_bp", "diastolic_bp", "pulse_rate", "temperature", "spo2"):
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
