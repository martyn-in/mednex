# MedNex — AI-Assisted OPD Triage & Patient Prioritization System

**Intelligent Triage. Timely Care.**  
**ZENITH 2K26 Round 2 · Track: Healthcare · Problem ID: HC-01**  
*OPD Triage Assistant for an Overloaded Government Hospital*

> **Important Research & Clinical Safety Notice:**  
> MedNex is a research and hackathon prototype built using **synthetic patient data** and **synthetic demonstration clinical rules** (until official organizer clinical rubrics and datasets are imported). It is **not an independently validated medical system**. All AI triage outputs are strictly **preliminary decision support** requiring verification by a qualified clinician. MedNex never issues autonomous diagnoses, prescriptions, or treatment recommendations.

---

## Table of Contents

1. [Problem Statement & Proposed Solution](#problem-statement--proposed-solution)
2. [Key Features](#key-features)
3. [System Architecture & ER Diagram](#system-architecture--er-diagram)
4. [Technology Stack (Round 1 -> Round 2 Upgrade)](#technology-stack)
5. [Project Structure](#project-structure)
6. [Offline Installation & Running Locally](#offline-installation--running-locally)
7. [Dataset Import, Model Training & Evaluation](#dataset-import-model-training--evaluation)
8. [REST API Reference](#rest-api-reference)
9. [Judge Demonstration Scenarios](#judge-demonstration-scenarios)
10. [Known Limitations & Future Enhancements](#known-limitations--future-enhancements)

---

## Problem Statement & Proposed Solution

Overloaded government hospital outpatient departments (OPDs) often manage high daily patient volumes under First-Come-First-Served (FCFS) queues, risking dangerous delays for unstable emergencies while triage nurses struggle with incomplete vitals, multilingual patient complaints, and inconsistent prioritization.

**MedNex** addresses HC-01 through a **safety-first, clinician-in-the-loop** triage workflow:

1. **Deterministic Clinical Safety Engine First**: Executes **before** any machine learning inference using a separate versioned JSON rubric (`rules/clinical_rules_v1.json`, or `rules/official_rubric.json` when supplied). Detects physiological contradictions (e.g., `102.8 °C`, `systolic <= diastolic`) without silently altering inputs, flags missing vitals, and triggers deterministic emergency escalations.
2. **Cost-Sensitive Calibrated Multilingual ML**: Extracts word & character n-gram TF-IDF features plus English, Hindi (Devanagari & Hinglish), and Telugu (script & Tenglish) clinical lexicons; optimizes predictions via Platt-calibrated Bayes minimum expected cost under an asymmetric **20× emergency under-triage penalty**; and abstains automatically when uncertainty is too high or vitals are insufficient.
3. **Human-Confirmed Priority Queue**: Keeps all AI outputs labelled **Preliminary** until confirmed, corrected, or escalated by a nurse or doctor, sorting the active OPD queue by clinician-confirmed priority while preserving arrival order within equal priority tiers.

---

## Key Features

- **Inside-Hospital WebGL Landing Page (`/`)**: Sunlit vaulted hospital atrium & curved glass clinical corridor experience powered by a persistent shared React Three Fiber / Three.js `<Canvas>` (`<View>`), optical floor GLSL conduits, interactive station waypoints, corridor wing selector, and non-WebGL CSS fallback.
- **Dedicated Operations Workspace (`/workspace/*`)**: Collapsible frosted Liquid Glass sidebar (`Overview`, `New Patient`, `Patient Queue`, `Assessments`, `Departments`, `Analytics`, `Settings`), ambient skylight WebGL framing, `"Demo Mode"` disclosure dialog, urgent alerts popover, and role-based sign-in.
- **Interactive 3D Department Corridors (`/workspace/departments`)**: Clicking any clinic smoothly navigates the 3D interior corridor camera right up to that wing's glazed portal alongside real-time waiting counts, doctors on duty, clearance estimates, and staffing editors.
- **Multilingual Registration & Safety Triage (`/workspace/register`, `/workspace/triage`)**: Grouped intake supporting English, Hindi, Telugu, Hinglish, and Tenglish presets, missing-vital tolerance, explicit °C/°F unit checks, deterministic red-flag escalation rules, abstention on insufficient evidence, and mandatory clinician confirmation.
- **Patient Queue (`/workspace/queue`)**: Priority-sorted queue with search, department/priority/status filters, sorting, urgent alerts, mobile cards, and Patient Detail Drawer.
- **Analytics & Audit Settings (`/workspace/analytics`, `/workspace/settings`)**: **Emergency Recall**, 5×5 confusion matrix, weighted under-triage (`20×`), abstention rate, latency, Monte Carlo waiting-time simulation (`"Awaiting evaluation"` until run/imported), clinical rules import, JSON export/import, sample reset, and audit logs.

---

## System Architecture & ER Diagram

```mermaid
flowchart LR
    Intake["Patient Intake\n(EN / HI / TE / Vitals)"] --> Safety["Deterministic Safety Engine\n(Versioned JSON Rules)"]
    Safety -->|"Red Flag Triggered"| Escalate["Immediate Rule Override\n+ Urgent Alert Banner"]
    Safety -->|"Invalid/Insufficient Data"| Abstain["Safety Abstention\n(No Silent Fixing)"]
    Safety -->|"Validated Features"| ML["Calibrated ML Pipeline\n(TF-IDF + Bayes 20x Cost)"]
    ML -->|"Low Certainty"| Abstain
    ML -->|"Calibrated Score"| Prelim["Preliminary Suggestion\n(Level 1-5 + Dept)"]
    Escalate --> Review["Clinician Verification\n(Confirm / Correct / Refer)"]
    Abstain --> Review
    Prelim --> Review
    Review --> Queue["Smart OPD Priority Queue\n+ Immutable Audit Trail"]
```

Detailed architecture and full Mermaid Database ER Diagram are documented in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

Compared with the Round 1 Streamlit concept proposal, Round 2 uses a modular, production-ready stack:

- **Frontend**: React.js 18, TypeScript, Vite, Tailwind CSS, Three.js, React Three Fiber, Drei, GSAP, Framer Motion, Recharts, Lucide React
- **Backend**: Python FastAPI, Pydantic v2, SQLAlchemy ORM, SQLite, scrypt + HMAC RBAC
- **Machine Learning**: Scikit-learn, Pandas, NumPy, SciPy, Joblib, Multilingual Word + Char-WB TF-IDF

---

## Project Structure

```text
mednex/
├── frontend/          # React + TypeScript + Vite dashboard
├── backend/           # FastAPI app, SQLAlchemy models, Safety Engine, RBAC, simulation
├── ml/                # Schema validator, multilingual TF-IDF, 30K synthetic generator, train & evaluate
├── data/              # Synthetic datasets, holdout split, optional official CSVs, mednex.db
├── models/            # Serialized Joblib triage/dept bundles & model_manifest.json
├── rules/             # clinical_rules_v1.json & evaluation_cost_matrix.json
├── tests/             # Pytest unit, ML, clinical safety & API integration tests
├── docs/              # Architecture & ER diagrams
├── requirements.txt
├── .env.example
├── start.sh
└── start.bat
```

---

## Offline Installation & Running Locally

### Prerequisites
- Python 3.10+ (tested on 3.14)
- Node.js 18+ and npm

### 1. Environment & Dependencies

```bash
cd mednex
cp .env.example .env
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

### 2. Train Baseline ML Models (if `models/` is empty)

```bash
python3 -m ml.train
```

### 3. Launch Both Backend & Frontend

On macOS / Linux:
```bash
./start.sh
```

On Windows:
```bat
start.bat
```

Or manually in two terminals:
```bash
# Terminal 1 (Backend on http://127.0.0.1:8000)
python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 (Frontend on http://127.0.0.1:5173)
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173
```

---

## Dataset Import, Model Training & Evaluation

### Using the Official ZENITH 2K26 Dataset (30,000 Records)

1. Place the official dataset at `data/official_opd_records.csv`.
2. Optionally place the official clinical rubric at `rules/official_rubric.json` and arrival log at `data/official_arrival_log.csv`.
3. Train and evaluate on held-out test records:
   ```bash
   python3 -m ml.train --dataset data/official_opd_records.csv --official
   python3 -m ml.evaluate --dataset data/holdout_test_split.csv --official
   ```
4. To import results generated by an organizer `evaluate.py` script, use **Analytics & Evaluation → Import Official evaluate.py JSON** or `POST /api/evaluation/import`.

---

## REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/login` | Authenticate Nurse, Doctor, or Admin (`scrypt` + signed token) |
| `GET` | `/api/auth/me` | Return current authenticated staff session |
| `POST` | `/api/patients` | Register synthetic patient & optionally run immediate triage |
| `GET` | `/api/patients` | Search & list registered patients |
| `GET` | `/api/patients/{id}` | Full intake records, assessments, clinician reviews & history |
| `POST` | `/api/triage` | Execute Safety Engine + calibrated ML assessment |
| `POST` | `/api/triage/{id}/review` | Nurse/Doctor confirmation, priority correction, or immediate referral |
| `GET` | `/api/queue` | Priority-ordered OPD queue with unacknowledged urgent alerts |
| `PATCH` | `/api/queue/{id}/status` | Transition queue status (`waiting`, `under_consultation`, `completed`) |
| `GET` | `/api/departments` | Department staffing, capacity & live caseload (`POST`/`PATCH` for Admin) |
| `GET` | `/api/dashboard` | Live SQLite KPIs, distributions, activity & alerts |
| `GET` | `/api/analytics` | Operational analytics + evaluation state |
| `GET` | `/api/evaluation` | Measured evaluation metrics (or `"not_evaluated"`) |
| `POST` | `/api/evaluation/run` | Execute held-out test set evaluation (`ml.evaluate`) |
| `POST` | `/api/evaluation/import` | Import external official `evaluate.py` JSON output |
| `POST` | `/api/simulation` | Run FCFS vs MedNex priority queueing simulation |
| `GET` | `/api/audit-logs` | Audit events, nurse corrections & escalation alert history |
| `GET` | `/api/health` | Database, ML artifact & active clinical rule health check |

---

## Judge Demonstration Scenarios

Demo accounts available via the header **Staff Sign In** button:
- **Nurse**: `nurse.anita` / `MedNexNurse!26`
- **Doctor**: `dr.ravi` / `MedNexDoctor!26`
- **Admin**: `admin.ops` / `MedNexAdmin!26`

Pre-seeded synthetic demonstration scenarios (also accessible via **Patient Registration → Autofill** and **System Settings → Reset Demo Scenarios**):
1. **Routine Intake**: Stable diabetes/BP medication refill (`P5 · General Medicine`)
2. **Potential Emergency**: Crushing chest pain + hypotension (`SpO2 88%`, `BP 86/54`) triggering deterministic Safety Rule `DEMO-ESC-001` (`P1 · Emergency Medicine`)
3. **Missing Vital Signs**: 4 core vitals missing -> safety gate abstains without inventing defaults
4. **Invalid Temperature Unit**: `102.8 °C` contradiction flagged explicitly without silent °F conversion
5. **Multilingual Hinglish & Telugu Complaint**: Mixed `"saans phoolna"` + `"ఛాతీలో కొంచెం నొప్పి"` parsed by multilingual TF-IDF & lexicons
6. **Low-Confidence Prediction**: Ambiguous nonspecific presentation triggers calibrated uncertainty abstention
7. **Nurse Priority Correction**: Preliminary `P4` pediatric case upgraded by nurse to `P2` with recorded override reason & audit diff

---

## Testing

```bash
python3 -m pytest -v tests/
```

---

## Known Limitations & Future Enhancements

- **Known Limitations**: Built with synthetic patient records and unvalidated synthetic demonstration escalation rules until official clinical rubrics and datasets are supplied; prototype SQLite storage is single-node; does not integrate with hospital HL7/FHIR EMR interfaces yet.
- **Future Enhancements**: HL7 FHIR R4 intake adapters, voice-to-text multilingual nurse intake in regional Indian languages, real-time clinician push notifications via WebSockets, and multi-hospital shadow deployment calibration monitoring.
