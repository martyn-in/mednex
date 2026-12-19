"""Pydantic validation and response schemas for MedNex API."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]")


def _sanitize_text(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    return CONTROL_CHARS_RE.sub("", v)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    full_name: str
    role: str


class ConfirmedVisualFinding(BaseModel):
    sign: str = Field(..., min_length=2, max_length=64)
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: str = Field(default="", max_length=300)
    confirmed: bool = True

    @field_validator("sign", mode="before")
    @classmethod
    def _clean_sign(cls, v: Any) -> str:
        return (_sanitize_text(str(v or "")) or "").strip().lower()

    @field_validator("evidence", mode="before")
    @classmethod
    def _clean_evidence(cls, v: Any) -> str:
        return (_sanitize_text(str(v or "")) or "").strip()


class PatientCreateRequest(BaseModel):
    patient_code: Optional[str] = Field(default=None, max_length=40)
    display_name: str = Field(..., min_length=1, max_length=120)
    age: Optional[int] = Field(default=None)
    age_months: Optional[int] = Field(default=None, ge=0, le=24)
    sex: Literal["male", "female", "other", "unknown"] = "unknown"
    pregnant: Optional[str] = Field(default="", max_length=16)
    arrival_mode: str = Field(default="walk-in", max_length=32)
    chief_complaint: str = Field(..., min_length=1, max_length=2000)
    symptom_duration_hours: Optional[float] = Field(default=None, ge=0, le=87600)
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    pulse_rate: Optional[float] = None
    temperature: Optional[float] = None
    temperature_unit: Optional[str] = Field(default=None, max_length=16)
    spo2: Optional[float] = None
    known_conditions: str = Field(default="", max_length=1000)
    current_medications: str = Field(default="", max_length=1000)
    additional_observations: str = Field(default="", max_length=2000)
    is_demo_scenario: bool = False
    demo_scenario_key: Optional[str] = None
    run_triage_immediately: bool = True
    confirmed_visual_findings: List[ConfirmedVisualFinding] = Field(default_factory=list, max_length=12)

    @field_validator("chief_complaint", "display_name")
    @classmethod
    def _strip_non_empty(cls, v: str) -> str:
        cleaned = (_sanitize_text(v) or "").strip()
        if not cleaned:
            raise ValueError("Field cannot be blank or whitespace only.")
        return cleaned

    @field_validator("known_conditions", "current_medications", "additional_observations", mode="before")
    @classmethod
    def _sanitize_optional_texts(cls, v: Any) -> str:
        if v is None:
            return ""
        return _sanitize_text(str(v)) or ""


class TriageRequest(BaseModel):
    patient_id: Optional[int] = None
    intake_record_id: Optional[int] = None
    # Allow direct stateless triage preview/execution if patient_id not supplied
    display_name: Optional[str] = Field(default="Walk-in Outpatient", max_length=120)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    age_months: Optional[int] = Field(default=None, ge=0, le=24)
    sex: Literal["male", "female", "other", "unknown"] = "unknown"
    pregnant: Optional[str] = Field(default="", max_length=16)
    arrival_mode: str = Field(default="walk-in", max_length=32)
    chief_complaint: Optional[str] = Field(default=None, max_length=2000)
    symptom_duration_hours: Optional[float] = Field(default=None, ge=0, le=87600)
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    pulse_rate: Optional[float] = None
    temperature: Optional[float] = None
    temperature_unit: Optional[str] = Field(default=None, max_length=16)
    spo2: Optional[float] = None
    known_conditions: str = Field(default="", max_length=1000)
    current_medications: str = Field(default="", max_length=1000)
    additional_observations: str = Field(default="", max_length=2000)
    confirmed_visual_findings: List[ConfirmedVisualFinding] = Field(default_factory=list, max_length=12)
    persist: bool = True

    @field_validator("display_name", "chief_complaint", mode="before")
    @classmethod
    def _sanitize_triage_opt(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _sanitize_text(str(v))

    @field_validator("known_conditions", "current_medications", "additional_observations", mode="before")
    @classmethod
    def _sanitize_triage_str(cls, v: Any) -> str:
        if v is None:
            return ""
        return _sanitize_text(str(v)) or ""


class ClinicalReviewRequest(BaseModel):
    action: Literal["confirmed", "corrected", "referred_immediate"]
    confirmed_triage_level: int = Field(..., ge=1, le=5)
    confirmed_department: str = Field(..., min_length=2, max_length=100)
    override_reason: Optional[str] = Field(default=None, max_length=1000)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("confirmed_department", mode="before")
    @classmethod
    def _clean_dept(cls, v: Any) -> str:
        return (_sanitize_text(str(v or "")) or "").strip()

    @field_validator("override_reason", "notes", mode="before")
    @classmethod
    def _clean_opt_review_text(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        cleaned = (_sanitize_text(str(v)) or "").strip()
        return cleaned or None


class QueueStatusUpdateRequest(BaseModel):
    status: Literal["awaiting_review", "waiting", "under_consultation", "completed", "referred_emergency"]
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("notes", mode="before")
    @classmethod
    def _clean_queue_notes(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        cleaned = (_sanitize_text(str(v)) or "").strip()
        return cleaned or None


class DepartmentUpdateRequest(BaseModel):
    active_doctors: Optional[int] = Field(default=None, ge=0, le=100)
    avg_consult_minutes: Optional[float] = Field(default=None, gt=0.5, le=240)
    is_active: Optional[bool] = None
    description: Optional[str] = Field(default=None, max_length=255)


class DepartmentCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=16)
    active_doctors: int = Field(default=2, ge=0, le=100)
    avg_consult_minutes: float = Field(default=12.0, gt=0.5, le=240)
    description: str = Field(default="", max_length=255)


class SimulationRequest(BaseModel):
    num_patients: int = Field(default=120, ge=20, le=2000)
    arrival_rate_per_hour: float = Field(default=24.0, gt=1.0, le=200.0)
    seed: int = Field(default=42, ge=0, le=999999)
    use_official_arrival_log: bool = False
    doctors_multiplier: float = Field(default=1.0, ge=0.25, le=4.0)


class AlertAcknowledgeRequest(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=500)
