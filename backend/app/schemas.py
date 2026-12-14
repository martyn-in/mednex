"""Pydantic validation and response schemas for MedNex API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: Optional[str] = Field(default=None, max_length=120)
    identifier: Optional[str] = Field(default=None, max_length=120)
    password: str = Field(..., min_length=4, max_length=128)
    organization: Optional[str] = Field(default=None, max_length=140)
    portal: Optional[Literal["nurse", "doctor", "staff_admin"]] = None


class DemoLoginRequest(BaseModel):
    portal: Literal["nurse", "doctor", "admin", "reception"]
    organization: Optional[str] = Field(default="MedNex General Hospital (Synthetic Demo)", max_length=140)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)
    organization: Optional[str] = Field(default="MedNex General Hospital", max_length=140)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    full_name: str
    role: str
    staff_id: Optional[str] = None
    email: Optional[str] = None
    organization: str = "MedNex General Hospital"
    assigned_departments: List[str] = Field(default_factory=list)
    is_demo_account: bool = False


class StaffCreateRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    staff_id: Optional[str] = Field(default=None, max_length=40)
    email: Optional[str] = Field(default=None, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: Literal["nurse", "doctor", "admin", "reception"]
    organization: str = Field(default="MedNex General Hospital", max_length=140)
    assigned_departments: List[str] = Field(default_factory=list)
    password: str = Field(..., min_length=8, max_length=128)


class StaffUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[Literal["nurse", "doctor", "admin", "reception"]] = None
    assigned_departments: Optional[List[str]] = None
    is_active: Optional[bool] = None
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class IntakeUpdateRequest(BaseModel):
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
    run_triage_immediately: bool = True


class PatientCreateRequest(BaseModel):
    patient_code: Optional[str] = Field(default=None, max_length=40)
    display_name: str = Field(..., min_length=1, max_length=120)
    age: Optional[int] = Field(default=None)
    sex: Literal["male", "female", "other", "unknown"] = "unknown"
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

    @field_validator("chief_complaint", "display_name")
    @classmethod
    def _strip_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank or whitespace only.")
        return cleaned


class TriageRequest(BaseModel):
    patient_id: Optional[int] = None
    intake_record_id: Optional[int] = None
    # Allow direct stateless triage preview/execution if patient_id not supplied
    display_name: Optional[str] = "Walk-in Outpatient"
    age: Optional[int] = None
    sex: Literal["male", "female", "other", "unknown"] = "unknown"
    chief_complaint: Optional[str] = None
    symptom_duration_hours: Optional[float] = None
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    pulse_rate: Optional[float] = None
    temperature: Optional[float] = None
    temperature_unit: Optional[str] = None
    spo2: Optional[float] = None
    known_conditions: str = ""
    current_medications: str = ""
    additional_observations: str = ""
    persist: bool = True


class ClinicalReviewRequest(BaseModel):
    action: Literal["confirmed", "corrected", "referred_immediate"]
    confirmed_triage_level: int = Field(..., ge=1, le=5)
    confirmed_department: str = Field(..., min_length=2, max_length=100)
    override_reason: Optional[str] = Field(default=None, max_length=1000)
    notes: Optional[str] = Field(default=None, max_length=1000)


class QueueStatusUpdateRequest(BaseModel):
    status: Literal["awaiting_triage", "awaiting_review", "waiting", "under_consultation", "completed", "referred_emergency"]
    notes: Optional[str] = Field(default=None, max_length=500)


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
