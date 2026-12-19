import React, { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Mic, Send, Square } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";
import { VisualCheckSection, type ConfirmedVisualFinding } from "./VisualCheckSection";

interface FormState {
  patient_code: string;
  display_name: string;
  age: string;
  age_months: string;
  sex: "male" | "female" | "other" | "unknown";
  pregnant: string;
  arrival_mode: "walk-in" | "brought by family" | "ambulance-referred";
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
  age_months: "",
  sex: "unknown",
  pregnant: "",
  arrival_mode: "walk-in",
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

export interface RegisteredPatientResponse {
  patient: {
    id: number;
    patient_code: string;
    display_name: string;
    age: number | null;
    sex: string;
  };
  intake_record_id: number;
  assessment?: Record<string, any> | null;
  queue_entry?: { token_number: string; status?: string; confirmed_priority?: number | null; preliminary_priority?: number | null; recommended_department?: string; confirmed_department?: string | null } | null;
  intakeSnapshot?: {
    chief_complaint: string;
    detected_languages: string[];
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
  };
}

export const RegistrationPanel: React.FC<{
  onRegistered: (patientId: number, payload?: RegisteredPatientResponse) => void;
}> = ({ onRegistered }) => {
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordingSec, setRecordingSec] = useState(0);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceLang, setVoiceLang] = useState<"auto" | "en" | "hi" | "te" | "ta" | "bn" | "mr">("auto");
  const [inlineWarnings, setInlineWarnings] = useState<string[]>([]);
  const [confirmedVisuals, setConfirmedVisuals] = useState<ConfirmedVisualFinding[]>([]);
  const [visualResetSignal, setVisualResetSignal] = useState(0);
  const [photoComplaintFilled, setPhotoComplaintFilled] = useState(false);

  const handleConfirmedVisualsChange = useCallback((findings: ConfirmedVisualFinding[]) => {
    setConfirmedVisuals(findings);
  }, []);

  const handlePhotoComplaintSuggestion = useCallback((suggestion: string) => {
    const cleaned = suggestion.trim();
    if (!cleaned) return;
    setForm((prev) => {
      const existing = prev.chief_complaint.trim();
      if (!existing) {
        return { ...prev, chief_complaint: cleaned };
      }
      if (existing.toLowerCase().includes(cleaned.toLowerCase())) {
        return prev;
      }
      return { ...prev, chief_complaint: `${existing} — ${cleaned}` };
    });
    setPhotoComplaintFilled(true);
  }, []);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        mediaRecorderRef.current.stop();
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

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

  const appendComplaintText = (spokenText: string) => {
    const cleaned = spokenText.trim();
    if (!cleaned) return;
    setForm((prev) => ({
      ...prev,
      chief_complaint: prev.chief_complaint.trim() ? `${prev.chief_complaint.trim()} ${cleaned}` : cleaned,
    }));
  };

  const transcribeAudioBlob = async (blob: Blob, filename: string) => {
    setTranscribing(true);
    try {
      const fd = new FormData();
      fd.append("audio", blob, filename);
      fd.append("language", voiceLang);
      const res = await api.postForm<{
        transcript: string;
        detected_languages?: string[];
        processing_ms?: number;
        correction_applied?: boolean;
      }>("/api/voice/transcribe", fd);
      appendComplaintText(res.transcript);
      const langMeta = res.detected_languages?.length ? ` (${res.detected_languages.join(", ")})` : "";
      const timeMeta = res.processing_ms ? ` · ${Math.round(res.processing_ms)}ms` : "";
      notify("success", "Voice transcribed", `${res.transcript}${langMeta}${timeMeta}`);
    } catch (err) {
      notify(
        "error",
        "Voice transcription failed",
        err instanceof ApiError ? err.message : "Could not transcribe audio."
      );
    } finally {
      setTranscribing(false);
    }
  };

  const handleAudioFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!session) {
      notify("warning", "Clinician session required", "Open Clinician or Admin workspace to use voice intake.");
      setAuthModalOpen(true);
      return;
    }
    await transcribeAudioBlob(file, file.name || "complaint.wav");
  };

  const handleToggleVoice = async () => {
    if (!session) {
      notify("warning", "Clinician session required", "Open Clinician or Admin workspace to use voice intake.");
      setAuthModalOpen(true);
      return;
    }

    if (recording) {
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
      mediaRecorderRef.current?.stop();
      setRecording(false);
      setRecordingSec(0);
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      notify(
        "error",
        "Live mic recording unsupported in this browser",
        "Use the Audio File button beside Speak Complaint to upload a voice note."
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          channelCount: 1,
          sampleRate: 16000,
        },
      });
      streamRef.current = stream;
      chunksRef.current = [];

      const candidates = [
        { mime: "audio/webm;codecs=opus", ext: "webm" },
        { mime: "audio/webm", ext: "webm" },
        { mime: "audio/mp4", ext: "m4a" },
        { mime: "audio/ogg;codecs=opus", ext: "ogg" },
      ];
      const chosen = candidates.find((c) => MediaRecorder.isTypeSupported(c.mime));
      const recorder = chosen
        ? new MediaRecorder(stream, { mimeType: chosen.mime, audioBitsPerSecond: 32000 })
        : new MediaRecorder(stream);
      const ext = chosen?.ext || (recorder.mimeType.includes("mp4") ? "m4a" : "webm");
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          chunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = async () => {
        if (timerRef.current) {
          window.clearInterval(timerRef.current);
          timerRef.current = null;
        }
        setRecordingSec(0);
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size < 256) {
          notify("warning", "Recording too short", "Hold mic a few seconds while speaking.");
          return;
        }
        await transcribeAudioBlob(blob, `complaint.${ext}`);
      };

      recorder.start(250);
      setRecording(true);
      setRecordingSec(0);
      timerRef.current = window.setInterval(() => setRecordingSec((s) => s + 1), 1000);
      notify("info", "Recording patient complaint", "Speak clearly in your chosen language, then click Stop.");
    } catch (err) {
      const e = err as DOMException | undefined;
      if (e?.name === "NotAllowedError" || e?.name === "SecurityError") {
        notify(
          "error",
          "Microphone blocked by browser",
          "Allow microphone permission in browser site settings, or upload an audio clip."
        );
      } else if (e?.name === "NotFoundError") {
        notify("error", "No microphone found", "Connect a microphone or upload an audio clip.");
      } else {
        notify("error", "Could not start microphone", e?.message || "Use audio upload instead.");
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) {
      notify("warning", "Clinician session required", "Open Clinician or Admin workspace to register a patient.");
      setAuthModalOpen(true);
      return;
    }

    if (!form.chief_complaint.trim()) {
      notify("warning", "Chief complaint required", "Speak or enter the patient's main symptom before submitting.");
      document.getElementById("ws-pt-complaint")?.focus();
      return;
    }

    const effectiveName = form.display_name.trim() || "Walk-in Outpatient";
    const intakeSnapshot = {
      chief_complaint: form.chief_complaint.trim(),
      detected_languages: [] as string[],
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
    };

    setSubmitting(true);
    try {
      const res = await api.post<RegisteredPatientResponse>("/api/patients", {
        patient_code: form.patient_code.trim() || null,
        display_name: effectiveName,
        age: toOptNum(form.age) !== null ? Math.round(Number(form.age)) : null,
        age_months: toOptNum(form.age_months) !== null ? Math.round(Number(form.age_months)) : null,
        sex: form.sex,
        pregnant: form.sex === "female" ? form.pregnant : "",
        arrival_mode: form.arrival_mode,
        chief_complaint: intakeSnapshot.chief_complaint,
        symptom_duration_hours: intakeSnapshot.symptom_duration_hours,
        systolic_bp: intakeSnapshot.systolic_bp,
        diastolic_bp: intakeSnapshot.diastolic_bp,
        pulse_rate: intakeSnapshot.pulse_rate,
        temperature: intakeSnapshot.temperature,
        temperature_unit: intakeSnapshot.temperature_unit,
        spo2: intakeSnapshot.spo2,
        known_conditions: intakeSnapshot.known_conditions,
        current_medications: intakeSnapshot.current_medications,
        additional_observations: intakeSnapshot.additional_observations,
        is_demo_scenario: false,
        demo_scenario_key: null,
        run_triage_immediately: true,
        confirmed_visual_findings: confirmedVisuals,
      });

      const fullPayload: RegisteredPatientResponse = {
        ...res,
        intakeSnapshot: {
          ...intakeSnapshot,
          detected_languages: (res.patient as any)?.detected_languages || [],
        },
      };
      try {
        sessionStorage.setItem(`mednex_recent_patient_${res.patient.id}`, JSON.stringify(fullPayload));
      } catch {
        // ignore storage quota errors
      }

      notify(
        "success",
        `Registered ${res.patient.patient_code}`,
        res.queue_entry ? `Token ${res.queue_entry.token_number} ready for clinical assessment.` : undefined
      );
      setForm(EMPTY_FORM);
      setConfirmedVisuals([]);
      setPhotoComplaintFilled(false);
      setVisualResetSignal((n) => n + 1);
      onRegistered(res.patient.id, fullPayload);
    } catch (err) {
      notify("error", "Registration failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setSubmitting(false);
    }
  };

  const ageNum = toOptNum(form.age);
  const showInfantMonths = ageNum !== null && ageNum <= 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-xl sm:text-2xl font-bold text-[#091C26]">Patient Registration</h3>
          <p className="text-xs sm:text-sm text-[#425864]">
            Required fields are marked <span className="font-semibold text-[#091C26]">*</span>. Speak or type symptoms; vital signs are optional.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
          <button
            type="button"
            onClick={() =>
              setForm({
                ...EMPTY_FORM,
                display_name: "Priya Devi (Synthetic)",
                age: "29",
                sex: "female",
                pregnant: "N",
                chief_complaint: "High fever with chills and headache since yesterday",
                symptom_duration_hours: "24",
                temperature: "102.4",
                temperature_unit: "F",
                pulse_rate: "104",
              })
            }
            className="rounded-full border border-[#075E63]/35 bg-[#EAF6FA] px-3.5 py-2 text-xs font-semibold text-[#075E63] hover:bg-[#075E63] hover:text-white min-h-[38px]"
          >
            Fill High Fever Demo
          </button>
          <button
            type="button"
            onClick={() => {
              setForm(EMPTY_FORM);
              setConfirmedVisuals([]);
              setPhotoComplaintFilled(false);
              setVisualResetSignal((n) => n + 1);
            }}
            className="rounded-full border border-[#D5DFE5] bg-white/85 px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[38px]"
          >
            Clear Form
          </button>
        </div>
      </div>

      {!session && (
        <div role="status" className="rounded-2xl border border-amber-300 bg-amber-50 p-4 flex flex-wrap items-center justify-between gap-3 text-sm text-amber-950">
          <span>Open Clinician or Admin access to submit patient registrations and voice triage.</span>
          <button
            type="button"
            onClick={() => setAuthModalOpen(true)}
            className="rounded-full bg-[#091C26] text-white px-4 py-1.5 text-xs font-semibold hover:bg-[#075E63] min-h-[34px]"
          >
            Sign In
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
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-3">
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

            <div className="lg:col-span-4">
              <label htmlFor="ws-pt-name" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Patient Name (Optional)
              </label>
              <input
                id="ws-pt-name"
                type="text"
                placeholder="Full name (auto-named if blank)"
                value={form.display_name}
                onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              />
            </div>

            <div className="lg:col-span-2">
              <label htmlFor="ws-pt-age" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Age (Years)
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

            <div className="lg:col-span-3">
              <label htmlFor="ws-pt-sex" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Sex
              </label>
              <select
                id="ws-pt-sex"
                value={form.sex}
                onChange={(e) => setForm({ ...form, sex: e.target.value as FormState["sex"] })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              >
                <option value="unknown">Unspecified</option>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-1">
            <div>
              <label htmlFor="ws-pt-arrival" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Arrival Mode (Optional)
              </label>
              <select
                id="ws-pt-arrival"
                value={form.arrival_mode}
                onChange={(e) => setForm({ ...form, arrival_mode: e.target.value as FormState["arrival_mode"] })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              >
                <option value="walk-in">Walk-in</option>
                <option value="brought by family">Brought by family</option>
                <option value="ambulance-referred">Ambulance-referred</option>
              </select>
            </div>

            {showInfantMonths && (
              <div>
                <label htmlFor="ws-pt-months" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                  Infant Age (Months, &lt; 2 yrs)
                </label>
                <input
                  id="ws-pt-months"
                  type="number"
                  min={0}
                  max={23}
                  placeholder="0-23 months"
                  value={form.age_months}
                  onChange={(e) => setForm({ ...form, age_months: e.target.value })}
                  className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
                />
              </div>
            )}

            {form.sex === "female" && (
              <div>
                <label htmlFor="ws-pt-preg" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                  Pregnancy Status (Optional)
                </label>
                <select
                  id="ws-pt-preg"
                  value={form.pregnant}
                  onChange={(e) => setForm({ ...form, pregnant: e.target.value })}
                  className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
                >
                  <option value="">Not recorded</option>
                  <option value="N">Not pregnant (N)</option>
                  <option value="Y">Pregnant (Y)</option>
                  <option value="unknown">Unknown</option>
                </select>
              </div>
            )}
          </div>
        </fieldset>

        <fieldset className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-4">
          <legend className="px-2 text-xs font-semibold uppercase tracking-wider text-[#075E63]">
            Chief Complaint &amp; Medical History
          </legend>

          <div>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
              <label htmlFor="ws-pt-complaint" className="block text-xs font-semibold text-[#091C26]">
                Chief Complaint (English, Hindi, Telugu, or transliterated) *
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <label htmlFor="ws-voice-lang" className="sr-only">
                  Spoken language hint
                </label>
                <select
                  id="ws-voice-lang"
                  aria-label="Spoken language hint"
                  value={voiceLang}
                  onChange={(e) => setVoiceLang(e.target.value as "auto" | "en" | "hi" | "te" | "ta" | "bn" | "mr")}
                  disabled={recording || transcribing}
                  className="rounded-full border border-[#D5DFE5] bg-white px-2.5 py-1 text-xs font-medium text-[#425864] focus:border-[#075E63] min-h-[34px]"
                >
                  <option value="auto">Auto (7 Languages)</option>
                  <option value="en">English (IN)</option>
                  <option value="hi">Hindi / Hinglish</option>
                  <option value="te">Telugu (తెలుగు)</option>
                  <option value="ta">Tamil (தமிழ்)</option>
                  <option value="bn">Bengali (বাংলা)</option>
                  <option value="mr">Marathi (मराठी)</option>
                </select>
                <button
                  type="button"
                  disabled={transcribing}
                  onClick={handleToggleVoice}
                  aria-pressed={recording}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors min-h-[34px] ${
                    recording
                      ? "bg-red-700 text-white animate-pulse"
                      : "border border-[#075E63]/35 bg-[#EAF6FA] text-[#075E63] hover:bg-[#075E63] hover:text-white"
                  } disabled:opacity-60`}
                >
                  {recording ? (
                    <>
                      <Square className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        Stop ({Math.floor(recordingSec / 60)}:{String(recordingSec % 60).padStart(2, "0")})
                      </span>
                    </>
                  ) : (
                    <>
                      <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{transcribing ? "Transcribing..." : "Voice Input (Speak Complaint)"}</span>
                    </>
                  )}
                </button>
                <label className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-3 py-1.5 text-xs font-semibold text-[#425864] hover:border-[#075E63] hover:text-[#091C26] cursor-pointer min-h-[34px]">
                  <span>Upload Audio</span>
                  <input
                    type="file"
                    accept="audio/*"
                    onChange={handleAudioFileUpload}
                    disabled={transcribing}
                    className="sr-only"
                  />
                </label>
              </div>
            </div>
            <textarea
              id="ws-pt-complaint"
              rows={3}
              required
              placeholder="Patient can speak using the Voice Input button, take a photo below, or type presenting symptoms..."
              value={form.chief_complaint}
              onChange={(e) => {
                setForm({ ...form, chief_complaint: e.target.value });
                if (!e.target.value.trim()) setPhotoComplaintFilled(false);
              }}
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3.5 py-2.5 text-sm"
            />
            {photoComplaintFilled && (
              <p className="mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-[#EAF6FA] border border-[#80DDD5] px-2.5 py-0.5 text-[11px] font-semibold text-[#075E63]">
                <span>Auto-filled from Visual Check photo — review or edit anytime</span>
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label htmlFor="ws-pt-dur" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Duration (Hours, Optional)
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
                Medical History (Optional)
              </label>
              <input
                id="ws-pt-cond"
                type="text"
                placeholder="e.g. Diabetes, BP, Asthma"
                value={form.known_conditions}
                onChange={(e) => setForm({ ...form, known_conditions: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm min-h-[44px]"
              />
            </div>
            <div>
              <label htmlFor="ws-pt-meds" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Current Medications (Optional)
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
            Vital Signs (Optional · Explicit Units)
          </legend>
          <p className="text-xs text-[#425864]">
            Leave unmeasured vitals blank — triage evaluates spoken/typed symptoms and any entered vitals safely.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div>
              <label htmlFor="ws-pt-sbp" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Systolic BP (mmHg)
              </label>
              <input
                id="ws-pt-sbp"
                type="number"
                step="any"
                placeholder="Optional"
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
                placeholder="Optional"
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
                placeholder="Optional"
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
                  placeholder="Optional"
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
                placeholder="Optional"
                value={form.spo2}
                onChange={(e) => setForm({ ...form, spo2: e.target.value })}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2.5 text-sm tabular-nums min-h-[44px]"
              />
            </div>
          </div>

          <div>
            <label htmlFor="ws-pt-obs" className="block text-xs font-semibold text-[#091C26] mb-1.5">
              Nurse Observations (Optional)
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

        <VisualCheckSection
          resetSignal={visualResetSignal}
          onConfirmedChange={handleConfirmedVisualsChange}
          onComplaintSuggestion={handlePhotoComplaintSuggestion}
        />

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-full bg-[#091C26] text-white px-7 py-3 text-sm font-semibold hover:bg-[#075E63] transition-colors min-h-[48px] disabled:opacity-60"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            <span>{submitting ? "Submitting Intake..." : "Register & Run Triage"}</span>
          </button>
        </div>
      </form>
    </div>
  );
};
