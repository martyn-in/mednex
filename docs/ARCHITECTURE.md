# MedNex Architecture & Data Model

## Implementation Evolution: Round 1 Streamlit Proposal -> Round 2 Production Stack

During Round 1, MedNex was proposed as a rapid single-process Streamlit prototype. For ZENITH 2K26 Round 2, the implementation stack was upgraded to a decoupled, production-oriented client-server architecture:

| Capability | Round 1 Proposal | Round 2 Implemented Stack |
|---|---|---|
| Frontend UI | Streamlit single-page script | **React 18 + TypeScript + Vite + Tailwind CSS + Framer Motion + Recharts + Lucide React** |
| Backend API | In-process Python script | **Python FastAPI + Pydantic v2 + RBAC (`nurse`, `doctor`, `admin`)** |
| Persistence | Ephemeral memory / CSV | **SQLite + SQLAlchemy ORM (9 relational tables + audit trail)** |
| Safety Layer | Inline heuristics | **Versioned deterministic JSON rules (`rules/clinical_rules_v1.json`) executing strictly prior to ML** |
| ML Pipeline | Baseline notebook script | **Reproducible Scikit-learn pipeline (Word + Char-WB TF-IDF, multilingual lexicon, Platt calibration, 20x Bayes risk decoding, abstention, Joblib)** |

---

## System Architecture Diagram

```mermaid
flowchart TD
    UI["React + TypeScript + Vite Frontend\n(Dashboard, Intake, Triage, Queue, Depts, Analytics, Simulation, Audit, Settings)"]
    API["FastAPI REST Layer + RBAC Auth\n(/api/patients, /api/triage, /api/queue, /api/evaluation, /api/simulation)"]
    SAFETY["Deterministic Clinical Safety Engine\n(Executes BEFORE ML · Versioned JSON Rules · Non-Silent Vital Validation)"]
    ML["Calibrated ML Pipeline (Joblib)\n(Multilingual TF-IDF + Cost-Sensitive RF/LR + 20x Under-Triage Bayes Decoder + Abstention)"]
    DB[("SQLite Database\n(SQLAlchemy ORM · 9 Relational Tables + Audit Trail)")]

    UI <-->|"REST JSON + Bearer Token"| API
    API --> SAFETY
    SAFETY -->|"Escalation Triggered / Invalid or Missing Data"| API
    SAFETY -->|"Validated Features"| ML
    ML -->|"Preliminary Level, Dept, Calibrated Confidence, Abstention"| API
    API <--> DB
```

---

## Database Entity-Relationship Diagram

```mermaid
erDiagram
    PATIENTS ||--o{ PATIENT_INTAKE_RECORDS : submits
    PATIENTS ||--o{ TRIAGE_ASSESSMENTS : evaluated_by
    PATIENT_INTAKE_RECORDS ||--o{ TRIAGE_ASSESSMENTS : inputs
    TRIAGE_ASSESSMENTS ||--o{ CLINICAL_REVIEWS : verified_by
    TRIAGE_ASSESSMENTS ||--|| QUEUE_ENTRIES : creates
    TRIAGE_ASSESSMENTS ||--o{ ESCALATION_ALERTS : triggers
    PATIENTS ||--o{ QUEUE_ENTRIES : queued_in
    PATIENTS ||--o{ ESCALATION_ALERTS : associated_with
    DEPARTMENTS ||--o{ QUEUE_ENTRIES : serves
    USER_ACCOUNTS ||--o{ AUDIT_LOGS : records

    PATIENTS {
        int id PK
        string patient_code UK
        string display_name
        int age
        string sex
        bool is_synthetic
    }
    PATIENT_INTAKE_RECORDS {
        int id PK
        int patient_id FK
        text chief_complaint
        json detected_languages
        float systolic_bp
        float diastolic_bp
        float pulse_rate
        float temperature
        string temperature_unit
        float spo2
    }
    TRIAGE_ASSESSMENTS {
        int id PK
        int patient_id FK
        int intake_record_id FK
        int preliminary_triage_level
        string recommended_department
        float calibrated_confidence
        bool escalation_triggered
        string triggered_rule_id
        bool abstained
        float processing_time_ms
        bool is_preliminary
    }
    CLINICAL_REVIEWS {
        int id PK
        int assessment_id FK
        string reviewer_username
        string action
        int confirmed_triage_level
        string confirmed_department
        text override_reason
    }
    QUEUE_ENTRIES {
        int id PK
        int patient_id FK
        int assessment_id FK
        string token_number UK
        int confirmed_priority
        int preliminary_priority
        string status
        datetime arrival_time
    }
    ESCALATION_ALERTS {
        int id PK
        int patient_id FK
        int assessment_id FK
        string severity
        bool acknowledged
    }
    AUDIT_LOGS {
        int id PK
        string actor_username
        string actor_role
        string action
        json before_state
        json after_state
    }
    MODEL_EVALUATION_RESULTS {
        int id PK
        string evaluation_scope
        bool is_official
        float emergency_recall
        float weighted_undertriage_error
        json full_report
    }
```
