"""Feature engineering and strict non-silent vital validation preprocessing for MedNex."""

from __future__ import annotations

from typing import Any, Dict, List
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.text_features import MultilingualComplaintVectorizer


def parse_validated_vitals(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate vitals without silently correcting contradictory units or impossible numbers.
    Invalid values are converted to NaN for ML imputation while preserving explicit invalidity flags.
    """
    age = _to_float(row.get("age"))
    if age is not None and not (0.0 <= age <= 120.0):
        age = np.nan

    duration = _to_float(row.get("symptom_duration_hours"))
    if duration is not None and not (0.0 <= duration <= 87600.0):
        duration = np.nan

    sbp = _to_float(row.get("systolic_bp"))
    dbp = _to_float(row.get("diastolic_bp"))
    bp_invalid = 0.0
    if sbp is not None and not (40.0 <= sbp <= 300.0):
        sbp = np.nan
        bp_invalid = 1.0
    if dbp is not None and not (20.0 <= dbp <= 200.0):
        dbp = np.nan
        bp_invalid = 1.0
    if sbp is not None and dbp is not None and not np.isnan(sbp) and not np.isnan(dbp) and sbp <= dbp:
        sbp = np.nan
        dbp = np.nan
        bp_invalid = 1.0

    pulse = _to_float(row.get("pulse_rate"))
    pulse_invalid = 0.0
    if pulse is not None and not (20.0 <= pulse <= 250.0):
        pulse = np.nan
        pulse_invalid = 1.0

    spo2 = _to_float(row.get("spo2"))
    spo2_invalid = 0.0
    if spo2 is not None and not (30.0 <= spo2 <= 100.0):
        spo2 = np.nan
        spo2_invalid = 1.0

    raw_temp = _to_float(row.get("temperature"))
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

    sex = str(row.get("sex") or "unknown").strip().lower()
    if sex not in ("male", "female", "other"):
        sex = "unknown"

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


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return None if np.isnan(f) else f
    except (TypeError, ValueError):
        return None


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


def build_feature_preprocessor() -> Pipeline:
    """Build full leak-free sklearn preprocessing pipeline for vitals, demographics, and multilingual text."""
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
