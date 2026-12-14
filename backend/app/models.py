"""Relational SQLAlchemy ORM schema for MedNex OPD Triage System."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from backend.app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserAccount(Base):
    __tablename__ = "user_accounts"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    staff_id = Column(String(40), unique=True, nullable=True, index=True)
    email = Column(String(120), unique=True, nullable=True, index=True)
    full_name = Column(String(120), nullable=False)
    role = Column(String(32), nullable=False)
    organization = Column(String(140), default="MedNex General Hospital", nullable=False)
    assigned_departments = Column(JSON, default=list, nullable=False)
    is_demo_account = Column(Boolean, default=False, nullable=False)
    password_hash = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("role IN ('nurse', 'doctor', 'admin', 'reception')", name="ck_user_role"),
    )


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    code = Column(String(16), unique=True, nullable=False)
    active_doctors = Column(Integer, default=2, nullable=False)
    avg_consult_minutes = Column(Float, default=12.0, nullable=False)
    description = Column(String(255), default="", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("active_doctors >= 0", name="ck_dept_doctors_nonneg"),
        CheckConstraint("avg_consult_minutes > 0", name="ck_dept_consult_pos"),
    )


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    patient_code = Column(String(40), unique=True, nullable=False, index=True)
    display_name = Column(String(120), nullable=False)
    age = Column(Integer, nullable=True)
    sex = Column(String(24), nullable=False, default="unknown")
    is_synthetic = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    intake_records = relationship("PatientIntakeRecord", back_populates="patient", cascade="all, delete-orphan")
    assessments = relationship("TriageAssessment", back_populates="patient", cascade="all, delete-orphan")
    queue_entries = relationship("QueueEntry", back_populates="patient", cascade="all, delete-orphan")


class PatientIntakeRecord(Base):
    __tablename__ = "patient_intake_records"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    chief_complaint = Column(Text, nullable=False)
    detected_languages = Column(JSON, default=list, nullable=False)
    symptom_duration_hours = Column(Float, nullable=True)
    systolic_bp = Column(Float, nullable=True)
    diastolic_bp = Column(Float, nullable=True)
    pulse_rate = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    temperature_unit = Column(String(16), nullable=True)
    spo2 = Column(Float, nullable=True)
    known_conditions = Column(Text, default="", nullable=False)
    current_medications = Column(Text, default="", nullable=False)
    additional_observations = Column(Text, default="", nullable=False)
    is_demo_scenario = Column(Boolean, default=False, nullable=False)
    demo_scenario_key = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    patient = relationship("Patient", back_populates="intake_records")
    assessments = relationship("TriageAssessment", back_populates="intake_record", cascade="all, delete-orphan")


class TriageAssessment(Base):
    __tablename__ = "triage_assessments"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    intake_record_id = Column(Integer, ForeignKey("patient_intake_records.id", ondelete="CASCADE"), nullable=False)
    preliminary_triage_level = Column(Integer, nullable=True)
    recommended_department = Column(String(100), nullable=True)
    ml_triage_level = Column(Integer, nullable=True)
    ml_recommended_department = Column(String(100), nullable=True)
    calibrated_confidence = Column(Float, nullable=True)
    probability_distribution = Column(JSON, default=dict, nullable=False)
    detected_red_flags = Column(JSON, default=list, nullable=False)
    reasons = Column(JSON, default=list, nullable=False)
    missing_fields = Column(JSON, default=list, nullable=False)
    invalid_fields = Column(JSON, default=list, nullable=False)
    escalation_triggered = Column(Boolean, default=False, nullable=False)
    triggered_rule_id = Column(String(64), nullable=True)
    triggered_rule_name = Column(String(160), nullable=True)
    abstained = Column(Boolean, default=False, nullable=False)
    abstention_reason = Column(Text, nullable=True)
    requires_immediate_review = Column(Boolean, default=False, nullable=False)
    processing_time_ms = Column(Float, nullable=False, default=0.0)
    model_version = Column(String(64), nullable=False)
    model_mode = Column(String(64), nullable=False)
    rule_version = Column(String(64), nullable=False)
    rule_source = Column(String(64), nullable=False)
    is_preliminary = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    patient = relationship("Patient", back_populates="assessments")
    intake_record = relationship("PatientIntakeRecord", back_populates="assessments")
    reviews = relationship("ClinicalReview", back_populates="assessment", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint(
            "preliminary_triage_level IS NULL OR (preliminary_triage_level >= 1 AND preliminary_triage_level <= 5)",
            name="ck_prelim_triage_range",
        ),
    )


class ClinicalReview(Base):
    __tablename__ = "clinical_reviews"

    id = Column(Integer, primary_key=True, index=True)
    assessment_id = Column(Integer, ForeignKey("triage_assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_username = Column(String(64), nullable=False)
    reviewer_role = Column(String(32), nullable=False)
    action = Column(String(32), nullable=False)
    confirmed_triage_level = Column(Integer, nullable=False)
    confirmed_department = Column(String(100), nullable=False)
    override_reason = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    assessment = relationship("TriageAssessment", back_populates="reviews")

    __table_args__ = (
        CheckConstraint("action IN ('confirmed', 'corrected', 'referred_immediate')", name="ck_review_action"),
        CheckConstraint("confirmed_triage_level >= 1 AND confirmed_triage_level <= 5", name="ck_confirmed_triage_range"),
    )


class QueueEntry(Base):
    __tablename__ = "queue_entries"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_id = Column(Integer, ForeignKey("triage_assessments.id", ondelete="CASCADE"), nullable=True, unique=True)
    token_number = Column(String(32), unique=True, nullable=False, index=True)
    confirmed_priority = Column(Integer, nullable=True)
    preliminary_priority = Column(Integer, nullable=True)
    recommended_department = Column(String(100), nullable=False)
    confirmed_department = Column(String(100), nullable=True)
    status = Column(String(32), nullable=False, default="awaiting_review", index=True)
    arrival_time = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    review_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    consultation_started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    patient = relationship("Patient", back_populates="queue_entries")

    __table_args__ = (
        CheckConstraint(
            "status IN ('awaiting_triage', 'awaiting_review', 'waiting', 'under_consultation', 'completed', 'referred_emergency')",
            name="ck_queue_status",
        ),
    )


class EscalationAlert(Base):
    __tablename__ = "escalation_alerts"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_id = Column(Integer, ForeignKey("triage_assessments.id", ondelete="CASCADE"), nullable=False)
    rule_id = Column(String(64), nullable=True)
    alert_type = Column(String(40), nullable=False)
    severity = Column(String(24), nullable=False)
    message = Column(Text, nullable=False)
    acknowledged = Column(Boolean, default=False, nullable=False, index=True)
    acknowledged_by = Column(String(64), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_username = Column(String(64), nullable=False)
    actor_role = Column(String(32), nullable=False)
    action = Column(String(64), nullable=False, index=True)
    entity_type = Column(String(48), nullable=False)
    entity_id = Column(String(64), nullable=False)
    before_state = Column(JSON, nullable=True)
    after_state = Column(JSON, nullable=True)
    details = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ModelEvaluationResult(Base):
    __tablename__ = "model_evaluation_results"

    id = Column(Integer, primary_key=True, index=True)
    evaluation_scope = Column(String(64), nullable=False)
    is_official = Column(Boolean, default=False, nullable=False)
    model_version = Column(String(64), nullable=False)
    dataset_source = Column(String(128), nullable=False)
    triage_accuracy = Column(Float, nullable=True)
    emergency_recall = Column(Float, nullable=True)
    emergency_false_negatives = Column(Integer, nullable=True)
    department_accuracy = Column(Float, nullable=True)
    precision_macro = Column(Float, nullable=True)
    recall_macro = Column(Float, nullable=True)
    f1_macro = Column(Float, nullable=True)
    weighted_undertriage_error = Column(Float, nullable=True)
    abstention_rate = Column(Float, nullable=True)
    mean_latency_ms = Column(Float, nullable=True)
    full_report = Column(JSON, nullable=False)
    evaluated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
