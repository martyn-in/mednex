import React, { useEffect, useState } from "react";
import { AlertTriangle, Send, Ticket } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";

interface FormState {
  patient_code: string;
  display_name: string;
  age: string;
  sex: "male" | "female" | "other" | "unknown";
  chief_complaint: string;
  symptom_duration_hours: string;
  systolic_bp: string;
  diastolic_bp: string;
  pulse_rate: string;
  temperature: string;
  temperature_unit: string;
  spo2: string;
  known_conditions: string;
  current_medications: string;
  additional_observations: string;
}

const EMPTY_FORM: FormState = {
  patient_code: "",
  display_name: "",
  age: "",
  sex: "unknown",
  chief_complaint: "",
  symptom_duration_hours: "",
  systolic_bp: "",
  diastolic_bp: "",
  pulse_rate: "",
  temperature: "",
  temperature_unit: "C",
  spo2: "",
  known_conditions: "",
  current_medications: "",
  additional_observations: "",
};

export const RegistrationPanel: React.FC<{
  existingPatientId?: number | null;
  onRegistered: (patientId: number) => void;
}> = ({ existingPatientId = null, onRegistered }) => {
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [inlineWarnings, setInlineWarnings] = useState<string[]>([]);
  const [issuedTokenInfo, setIssuedTokenInfo] = useState<{
    patientCode: string;
    tokenNumber: string;
    displayName: string;
  } | null>(null);

  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();
  const isReception = session?.role === "reception";

  useEffect(() => {
    if (!existingPatientId || !session || isReception) return;
    api
      .get<{
        patient: { id: number; patient_code: string; display_name: string; age: number | null; sex: FormState["sex"] };
        intake_records: Array<{
          chief_complaint: string;
          symptom_duration_hours: number | null;
          systolic_bp: number | null;
          diastolic_bp: number | null;
          pulse_rate: number | null;
          temperature: number | null;
          temperature_unit: string | null;
          spo2: number | null;
          known_conditions: string;
          current_medications: string;
          additional_observations: string;
        }>;
      }>(`/api/patients/${existingPatientId}`)
      .then((res) => {
        const latest = res.intake_records?.[0];
        setForm({
          patient_code: res.patient.patient_code,
          display_name: res.patient.display_name,
          age: res.patient.age != null ? String(res.patient.age) : "",
          sex: res.patient.sex || "unknown",
          chief_complaint: latest?.chief_complaint || "",
          symptom_duration_hours: latest?.symptom_duration_hours != null ? String(latest.symptom_duration_hours) : "",
          systolic_bp: latest?.systolic_bp != null ? String(latest.systolic_bp) : "",
          diastolic_bp: latest?.diastolic_bp != null ? String(latest.diastolic_bp) : "",
          pulse_rate: latest?.pulse_rate != null ? String(latest.pulse_rate) : "",
          temperature: latest?.temperature != null ? String(latest.temperature) : "",
          temperature_unit: latest?.temperature_unit || "C",
          spo2: latest?.spo2 != null ? String(latest.spo2) : "",
          known_conditions: latest?.known_conditions || "",
          current_medications: latest?.current_medications || "",
          additional_observations: latest?.additional_observations || "",
        });
      })
      .catch(() => {
        notify("error", "Unable to load patient for clinical triage intake");
      });
  }, [existingPatientId, session, isReception, notify]);

  useEffect(() => {
    const warns: string[] = [];
    const temp = parseFloat(form.temperature);
    if (!Number.isNaN(temp) && form.temperature.trim() !== "") {
      if (form.temperature_unit === "C" && temp > 50) {
        warns.push(
          `Temperature ${temp} °C exceeds normal Celsius bounds. It will be flagged for verification without automatic conversion.`
        );
      } else if (form.temperature_unit === "F" && temp < 50) {
        warns.push(
          `Temperature ${temp} °F is below normal Fahrenheit bounds. It will be flagged without automatic conversion.`
        );
      } else if (!form.temperature_unit) {
        warns.push(`Temperature ${temp} has no explicit unit selected.`);
      }
    }
    const sbp = parseFloat(form.systolic_bp);
    const dbp = parseFloat(form.diastolic_bp);
    if (!Number.isNaN(sbp) && !Number.isNaN(dbp) && sbp <= dbp) {
      warns.push(`Systolic BP (${sbp}) must exceed Diastolic BP (${dbp}); flagged without altering input.`);
    }
    setInlineWarnings(warns);
  }, [form.temperature, form.temperature_unit, form.systolic_bp, form.diastolic_bp]);

  const toOptNum = (s: string): number | null => {
    const t = s.trim();
    if (!t) return null;
    const n = Number(t);
    return Number.isNaN(n) ? null : n;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) {
      notify("warning", "Sign in required", "Sign in to register a patient.");
      setAuthModalOpen(true);
      return;
    }

    setSubmitting(true);
    try {
      if (existingPatientId && !isReception) {
        const res = await api.post<{
          patient: { id: number; patient_code: string };
          queue_entry?: { token_number: string };
        }>(`/api/patients/${existingPatientId}/intake`, {
          chief_complaint: form.chief_complaint.trim(),
          symptom_duration_hours: toOptNum(form.symptom_duration_hours),
          systolic_bp: toOptNum(form.systolic_bp),
          diastolic_bp: toOptNum(form.diastolic_bp),
          pulse_rate: toOptNum(form.pulse_rate),
          temperature: toOptNum(form.temperature),
          temperature_unit: form.temperature_unit,
          spo2: toOptNum(form.spo2),
          known_conditions: form.known_conditions.trim(),
          current_medications: form.current_medications.trim(),
          additional_observations: form.additional_observations.trim(),
          run_triage_immediately: true,
        });
        notify(
          "success",
          `Triage completed for ${res.patient.patient_code}`,
          res.queue_entry ? `Token ${res.queue_entry.token_number} ready for clinician confirmation.` : undefined
        );
        onRegistered(res.patient.id);
        return;
      }

      const res = await api.post<{
        patient: { id: number; patient_code: string; display_name: string };
        queue_entry?: { token_number: string };
      }>("/api/patients", {
        patient_code: form.patient_code.trim() || null,
        display_name: form.display_name.trim(),
        age: toOptNum(form.age) !== null ? Math.round(Number(form.age)) : null,
        sex: form.sex,
        chief_complaint: form.chief_complaint.trim(),
        symptom_duration_hours: toOptNum(form.symptom_duration_hours),
        systolic_bp: toOptNum(form.systolic_bp),
        diastolic_bp: toOptNum(form.diastolic_bp),
        pulse_rate: toOptNum(form.pulse_rate),
        temperature: toOptNum(form.temperature),
        temperature_unit: form.temperature_unit,
        spo2: toOptNum(form.spo2),
        known_conditions: form.known_conditions.trim(),
        current_medications: form.current_medications.trim(),
        additional_observations: form.additional_observations.trim(),
        is_demo_scenario: false,
        demo_scenario_key: null,
        run_triage_immediately: !isReception,
      });

      if (isReception) {
        setIssuedTokenInfo({
          patientCode: res.patient.patient_code,
          tokenNumber: res.queue_entry?.token_number || "Pending",
          displayName: res.patient.display_name,
        });
        notify(
          "success",
          `Token ${res.queue_entry?.token_number || ""} issued`,
          `${res.patient.display_name} queued for Triage Nurse clinical intake.`
        );
        setForm(EMPTY_FORM);
      } else {
        notify(
          "success",
          `Registered ${res.patient.patient_code}`,
          res.queue_entry ? `Token ${res.queue_entry.token_number} ready for clinician review.` : undefined
        );
        setForm(EMPTY_FORM);
        onRegistered(res.patient.id);
      }
    } catch (err) {
      notify("error", "Registration failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-xl sm:text-2xl font-bold text-[#091C26]">
            {isReception
              ? "Reception Registration & Token Generation"
              : existingPatientId
              ? "Clinical Vitals & AI Triage Intake"
              : "Patient Registration & Clinical Triage"}
          </h3>
          <p className="text-xs sm:text-sm text-[#425864]">
            {isReception
              ? "Front-desk check-in generates a queue token and routes the patient to the Triage Nurse. Required fields marked *."
              : "Required fields are marked *."}
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setForm(EMPTY_FORM);
            setIssuedTokenInfo(null);
          }}
          className="rounded-full border border-[#D5DFE5] bg-white/85 px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] self-start sm:self-auto min-h-[40px]"
        >
          Clear Form
        </button>
      </div>

      {issuedTokenInfo && (
        <div
          role="status"
          className="rounded-2xl border border-[#80DDD5] bg-[#EAF6FA] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-3">
            <span className="h-10 w-10 rounded-xl bg-[#075E63] text-white flex items-center justify-center shrink-0">
              <Ticket className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#075E63]">OPD Queue Token Issued</p>
              <p className="text-base font-bold text-[#091C26]">
                Token {issuedTokenInfo.tokenNumber} — {issuedTokenInfo.displayName} ({issuedTokenInfo.patientCode})
              </p>
              <p className="text-xs text-[#425864]">
                Patient placed in Triage Nurse intake queue (`Awaiting Vitals &amp; Triage`).
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onRegistered(0)}
            className="rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] self-start sm:self-auto"
          >
            View Token Board
          </button>
        </div>
      )}

      {inlineWarnings.length > 0 && (
        <div role="alert" className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 space-y-1">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0" aria-hidden="true" />
            <span>Vital Validation Warning</span>
          </div>
          {inlineWarnings.map((w, i) => (
            <p key={i} className="text-xs">
              {w}
            </p>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5">
        <fieldset className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-4">
          <legend className="px-2 text-xs font-semibold uppercase tracking-wider text-[#075E63]">
            Patient Identification
          </legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label htmlFor="ws-pt-id" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Patient ID (Optional)
              </label>
              <input
                id="ws-pt-id"
                type="text"
                placeholder="Auto-generated"
                value={form.patient_code}
                onChange={(e) => setForm({ ...form, patient_code: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              />
            </div>

            <div className="lg:col-span-2">
              <label htmlFor="ws-pt-name" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Patient Name *
              </label>
              <input
                id="ws-pt-name"
                type="text"
                required
                placeholder="Full name"
                value={form.display_name}
                onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="ws-pt-age" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                  Age
                </label>
                <input
                  id="ws-pt-age"
                  type="number"
                  min={0}
                  max={120}
                  placeholder="Years"
                  value={form.age}
                  onChange={(e) => setForm({ ...form, age: e.target.value })}
                  className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
                />
              </div>
              <div>
                <label htmlFor="ws-pt-sex" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                  Sex
                </label>
                <select
                  id="ws-pt-sex"
                  value={form.sex}
                  onChange={(e) => setForm({ ...form, sex: e.target.value as FormState["sex"] })}
                  className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-2.5 py-2.5 text-sm min-h-[44px]"
                >
                  <option value="unknown">Unspecified</option>
                  <option value="male">Male</option>
                  <option value="female">Female</option>
                  <option value="other">Other</option>
                </select>
              </div>
            </div>
          </div>
        </fieldset>

        <fieldset className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-4">
          <legend className="px-2 text-xs font-semibold uppercase tracking-wider text-[#075E63]">
            Chief Complaint & Medical History
          </legend>

          <div>
            <label htmlFor="ws-pt-complaint" className="block text-xs font-semibold text-[#091C26] mb-1.5">
              Chief Complaint (English, Hindi, Telugu, or transliterated) *
            </label>
            <textarea
              id="ws-pt-complaint"
              rows={2}
              required
              placeholder="Enter presenting symptoms..."
              value={form.chief_complaint}
              onChange={(e) => setForm({ ...form, chief_complaint: e.target.value })}
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label htmlFor="ws-pt-dur" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Duration (Hours)
              </label>
              <input
                id="ws-pt-dur"
                type="number"
                step="0.5"
                min={0}
                placeholder="Hours"
                value={form.symptom_duration_hours}
                onChange={(e) => setForm({ ...form, symptom_duration_hours: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="ws-pt-cond" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Medical History
              </label>
              <input
                id="ws-pt-cond"
                type="text"
                placeholder="Known conditions"
                value={form.known_conditions}
                onChange={(e) => setForm({ ...form, known_conditions: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="ws-pt-meds" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Current Medications
              </label>
              <input
                id="ws-pt-meds"
                type="text"
                placeholder="Active medications"
                value={form.current_medications}
                onChange={(e) => setForm({ ...form, current_medications: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              />
            </div>
          </div>
        </fieldset>

        <fieldset className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-4">
          <legend className="px-2 text-xs font-semibold uppercase tracking-wider text-[#075E63]">
            Vital Signs (Explicit Units)
          </legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div>
              <label htmlFor="ws-pt-sbp" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Systolic BP (mmHg)
              </label>
              <input
                id="ws-pt-sbp"
                type="number"
                step="any"
                placeholder="mmHg"
                value={form.systolic_bp}
                onChange={(e) => setForm({ ...form, systolic_bp: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="ws-pt-dbp" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Diastolic BP (mmHg)
              </label>
              <input
                id="ws-pt-dbp"
                type="number"
                step="any"
                placeholder="mmHg"
                value={form.diastolic_bp}
                onChange={(e) => setForm({ ...form, diastolic_bp: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="ws-pt-pulse" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Pulse (bpm)
              </label>
              <input
                id="ws-pt-pulse"
                type="number"
                step="any"
                placeholder="bpm"
                value={form.pulse_rate}
                onChange={(e) => setForm({ ...form, pulse_rate: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="ws-pt-temp" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Temp + Unit
              </label>
              <div className="flex gap-1.5">
                <input
                  id="ws-pt-temp"
                  type="number"
                  step="0.1"
                  placeholder="Value"
                  value={form.temperature}
                  onChange={(e) => setForm({ ...form, temperature: e.target.value })}
                  className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-2.5 py-2.5 text-sm tabular-nums min-h-[44px]"
                />
                <select
                  aria-label="Temperature unit"
                  value={form.temperature_unit}
                  onChange={(e) => setForm({ ...form, temperature_unit: e.target.value })}
                  className="rounded-xl border border-[#D5DFE5] bg-white/90 px-2 text-xs font-semibold min-h-[44px]"
                >
                  <option value="C">°C</option>
                  <option value="F">°F</option>
                  <option value="">Unit?</option>
                </select>
              </div>
            </div>
            <div>
              <label htmlFor="ws-pt-spo2" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                SpO2 (%)
              </label>
              <input
                id="ws-pt-spo2"
                type="number"
                step="any"
                placeholder="%"
                value={form.spo2}
                onChange={(e) => setForm({ ...form, spo2: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="ws-pt-obs" className="block text-xs font-semibold text-[#091C26] mb-1.5">
              Nurse Observations
            </label>
            <input
              id="ws-pt-obs"
              type="text"
              placeholder="Clinical observations"
              value={form.additional_observations}
              onChange={(e) => setForm({ ...form, additional_observations: e.target.value })}
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
            />
          </div>
        </fieldset>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-full bg-[#091C26] text-white px-7 py-3 text-sm font-semibold hover:bg-[#075E63] transition-colors min-h-[48px] disabled:opacity-60"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            <span>
              {submitting
                ? "Submitting Intake..."
                : isReception
                ? "Register & Issue Token"
                : existingPatientId
                ? "Save Vitals & Run AI Triage"
                : "Register & Run Triage"}
            </span>
          </button>
        </div>
      </form>
    </div>
  );
};
