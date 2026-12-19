# MedNex — H1 OPD Triage Assistant

MedNex helps nurses and doctors at a busy hospital outpatient desk decide how urgently each walk-in patient needs care. It reads the patient's short intake form, vital signs, and free-text complaint (including English, Hindi, Hinglish, Telugu, Tamil, Bengali, and Marathi text) to suggest a triage priority (1–5 or `ABSTAIN`), a hospital department, and possible red-flag symptoms. Critical vital signs are checked first by fixed safety rules before the machine learning model runs. Every suggestion is only for clinical support and must be confirmed by a nurse or doctor.

> **Safety Note:** This tool helps nurses and doctors. It does **not** replace them. It escalates critical vital signs using fixed rules before showing any AI suggestion. All patient records in this project are **synthetic** (fake data made for the hackathon), and this system is not validated for real hospital use.

---

## Folder Layout

When packaged for submission (`<teamID>_H1.zip`), the top folder contains:

- `README.md` — this guide
- `NOTES.md` — details of the time-based train/holdout split
- `score_time_holdout.json` — time-based holdout score (MedNex vs official `baseline/baseline.py`)
- `.gitignore` — excludes `data/`, `models/`, `.env`, `.venv/`, and `node_modules/` (keeps `submission/*.csv`)
- `submission/H1_predictions.csv` — final predictions for all 8,872 test visits
- `FULL_CODE/` — all source code (backend API, frontend web app, ML pipeline, rules, tests)

---

## Setup Steps

1. **Python version:** Python 3.10 or newer (tested on Python 3.14).
2. **Install Python packages:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Where to put the official data:**
   Unzip the organizer pack (`H1_OPD_Triage_Assistant`) into:
   ```text
   data/h1_pack/H1_OPD_Triage_Assistant/
   ```
   The training script also finds the pack if it sits at `H1_OPD_Triage_Assistant/` or at the project root with `data/intake_train.csv` and `evaluate.py`.
   The required files inside `data/h1_pack/H1_OPD_Triage_Assistant/` are:
   - `data/intake_train.csv`
   - `data/train_labels.csv`
   - `data/intake_test.csv`
   - `evaluate.py`
   - `baseline/baseline.py`

---

## How to Run

### 1. Train, run the time-based holdout test, and build the submission

This single command:
1. Splits `intake_train.csv` by date (`arrival_ts`): trains and tunes only on `2026-08-03` to `2026-08-22` (15,922 visits) and tests on `2026-08-23` to `2026-08-29` (5,533 visits).
2. Scores both MedNex (`mednex-h1-v4.0.0`) and the official `baseline/baseline.py` with `evaluate.py` and saves `score_time_holdout.json` (plus `models/score_time_holdout.json`, `models/latest_evaluation.json`, `models/official_holdout_score.json`, and `models/model_manifest.json`).
3. Retrains on all 21,455 labelled visits using the locked settings and saves `models/h1_stack.joblib`.
4. Generates `submission/H1_predictions.csv` for all 8,872 rows of `intake_test.csv`.
5. Runs the official `evaluate.py` format and ID completeness check.

```bash
python3 -m ml.rebuild_submission
```

To check only the existing `submission/H1_predictions.csv` without retraining:

```bash
python3 -m ml.rebuild_submission --check-only
```

You can also run the pipeline directly:

```bash
python3 -m ml.h1_pipeline
```

### 2. Run the official evaluator manually

```bash
python3 -c "from ml.rebuild_submission import validate_submission_file; import json; print(json.dumps(validate_submission_file(), indent=2))"
```

### 3. Run automated tests

```bash
python3 -m pytest -v tests/
```

### 4. Run the demo web app locally (optional)

```bash
# Terminal 1: FastAPI backend (http://127.0.0.1:8000)
cp .env.example .env
python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2: React frontend (http://127.0.0.1:5173)
cd frontend && npm install && npm run dev -- --host 127.0.0.1 --port 5173
```

---

## What Changed in `mednex-h1-v4.0.0`

- Switched evaluation from a random 80/20 split to a strict **time-based holdout** (`2026-08-03..2026-08-22` train, `2026-08-23..2026-08-29` test).
- Fixed `ml/h1_pipeline.py` so it loads the organizer `evaluate.py` safely using `importlib` from `data/h1_pack/H1_OPD_Triage_Assistant/`, `H1_OPD_Triage_Assistant/`, or the project root.
- Kept one model version name (`mednex-h1-v4.0.0`) across code, `models/model_manifest.json`, `models/latest_evaluation.json`, `score_time_holdout.json`, and `backend/app/triage_service.py`.
- Added `ml/rebuild_submission.py` for one-command rebuild and format verification.
- Saved `score_time_holdout.json` with both MedNex and official `baseline/baseline.py` scores from the same run.

---

## Visual check

During patient registration, a clinician (`nurse` or `doctor` role) can run an optional **Visual check** using a photo or up to a 10-second camera clip (captured as 4 evenly spaced JPEG frames inside the browser, downscaled to ~1024 px — raw video is never uploaded). A file-upload fallback (`accept="image/*"`) is included for browsers that block camera access.

- **Consent required:** Capture and upload buttons remain disabled until *"Patient (or guardian, for minors) consents to a photo for triage."* is ticked. Consent is recorded as text in the audit log.
- **No image storage & no identity matching:** Images are processed strictly in memory via `POST /api/vision/assess` and discarded immediately — never written to SQLite, Convex, Vercel Blob, or logs. Patient name and code are never sent to the vision model, and no face recognition is performed.
- **Safety rules:** Uses Gemini multimodal vision (`GEMINI_API_KEY` / `GEMINI_VISION_MODEL`, default `gemini-3.5-flash-lite`) with Groq vision fallback (`GROQ_API_KEY` / `GROQ_VISION_MODEL`). Outputs are limited to a fixed allowlist of visible signs mapped to existing official red-flag codes (`RF_SEVERE_BLEEDING`, `RF_BURNS_MAJOR`, `RF_RESP_DISTRESS`, `RF_ALTERED_SENSORIUM`, `RF_TRAUMA_MAJOR`, `RF_EYE_EMERGENCY`, `RF_ANAPHYLAXIS`). Both the prompt and a server-side filter block diagnosis, disease, medication, and treatment terms.
- **Human confirmation & raise-only priority:** Every finding is shown with **Confirm** / **Dismiss** buttons under the banner *"Visual observations only, not a diagnosis. Confirm before use."* Only clinician-confirmed findings are passed to `safety_engine.py`, and they can only raise urgency (never lower it). Unclear, dark, blurry, or no-person images return *"No reliable observation."*
- **Graceful fallback:** If `GROQ_API_KEY` is missing or Groq is unreachable, `/api/vision/assess` returns `503` and intake continues normally without the visual check.

---

## Known Limits

- **Synthetic data only:** All training, holdout, and test records are synthetic hackathon data, not real hospital patients.
- **Keyword-assisted red flags:** Red-flag detection combines machine learning models with keyword rules (`ml/text_features.py`). Unusual wording or rare misspellings can still be missed.
- **Voice module not validated on real speech:** The optional speech-to-text helper (`ml/voice_normalizer.py`) was tested on synthetic/text prompts and has not been validated on real noisy hospital audio.
- **Simplified rules:** Escalation rules follow the hackathon triage primer (`rules/official_rubric.json` / `rules/clinical_rules_v1.json`) and are not approved medical guidelines.
- **Not a diagnostic tool:** MedNex never diagnoses diseases or prescribes treatment. A nurse or doctor must review and confirm every patient priority.
