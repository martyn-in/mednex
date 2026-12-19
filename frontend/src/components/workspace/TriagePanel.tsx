import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Edit3,
  FileWarning,
  ShieldAlert,
  ShieldCheck,
  Siren,
} from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { ConditionBadgeList } from "../ConditionBadges";
import { PriorityBadge } from "../PriorityBadge";
import { CardSkeleton, TableSkeleton } from "../Skeletons";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";
import type { RegisteredPatientResponse } from "./RegistrationPanel";
import type { ConditionBadge, DepartmentItem, TriageAssessment, VitalsSummary } from "../../types/mednex";

interface PatientSummary {
  id: number;
  patient_code: string;
  display_name: string;
  effective_priority?: number | null;
}

interface PatientDetailPayload {
  patient: { id: number; patient_code: string; display_name: string; age: number | null; sex: string };
  condition_badges?: ConditionBadge[];
  vitals_summary?: VitalsSummary | null;
  queue_entries?: Array<{
    id: number;
    token_number: string;
    confirmed_priority: number | null;
    preliminary_priority: number | null;
    recommended_department: string;
    confirmed_department: string | null;
    status: string;
  }>;
  intake_records: Array<{
    id: number;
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
  }>;
  assessments: TriageAssessment[];
  reviews: Array<{
    id: number;
    reviewer_username: string;
    reviewer_role: string;
    action: string;
    confirmed_triage_level: number;
    confirmed_department: string;
    override_reason: string | null;
    created_at: string;
  }>;
}

const VitalBox: React.FC<{ label: string; value: string; missing?: boolean }> = ({ label, value, missing }) => (
  <div
    className={`rounded-xl border p-3 ${
      missing ? "bg-amber-50/75 border-amber-300 text-amber-950" : "bg-[#F8FAFC] border-[#D5DFE5] text-[#091C26]"
    }`}
  >
    <p className="text-[11px] font-medium text-[#425864]">{label}</p>
    <p className="text-sm font-semibold mt-0.5 tabular-nums">{value}</p>
  </div>
);

function buildFallbackDetail(reg: RegisteredPatientResponse): PatientDetailPayload {
  const snap = reg.intakeSnapshot;
  const a = (reg.assessment || {}) as TriageAssessment;
  return {
    patient: {
      id: reg.patient.id,
      patient_code: reg.patient.patient_code,
      display_name: reg.patient.display_name,
      age: reg.patient.age,
      sex: reg.patient.sex,
    },
    intake_records: [
      {
        id: reg.intake_record_id || 1,
        chief_complaint: snap?.chief_complaint || "",
        detected_languages: snap?.detected_languages || [],
        symptom_duration_hours: snap?.symptom_duration_hours ?? null,
        systolic_bp: snap?.systolic_bp ?? null,
        diastolic_bp: snap?.diastolic_bp ?? null,
        pulse_rate: snap?.pulse_rate ?? null,
        temperature: snap?.temperature ?? null,
        temperature_unit: snap?.temperature_unit ?? null,
        spo2: snap?.spo2 ?? null,
        known_conditions: snap?.known_conditions || "",
        current_medications: snap?.current_medications || "",
        additional_observations: snap?.additional_observations || "",
      },
    ],
    assessments: reg.assessment ? [a] : [],
    reviews: [],
  };
}

export const TriagePanel: React.FC<{
  selectedPatientId: number | null;
  initialRegisteredPayload?: RegisteredPatientResponse | null;
  onSelectPatientId: (id: number) => void;
  onReviewCompleted: () => void;
}> = ({ selectedPatientId, initialRegisteredPayload = null, onSelectPatientId, onReviewCompleted }) => {
  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();

  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [detail, setDetail] = useState<PatientDetailPayload | null>(null);
  const [loading, setLoading] = useState(true);

  const [reviewLevel, setReviewLevel] = useState<number>(3);
  const [reviewDept, setReviewDept] = useState<string>("General Medicine");
  const [overrideReason, setOverrideReason] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadBase = useCallback(async () => {
    if (!session) {
      setPatients([]);
      setDetail(null);
      setLoading(false);
      return;
    }
    try {
      const [pRes, dRes] = await Promise.all([
        api.get<{ items: PatientSummary[] }>("/api/patients?limit=100"),
        api.get<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setDepartments(dRes.items);

      let fallbackReg: RegisteredPatientResponse | null = initialRegisteredPayload;
      if (!fallbackReg && selectedPatientId) {
        try {
          const cached = sessionStorage.getItem(`mednex_recent_patient_${selectedPatientId}`);
          if (cached) fallbackReg = JSON.parse(cached) as RegisteredPatientResponse;
        } catch {
          fallbackReg = null;
        }
      }

      const items = [...pRes.items];
      if (fallbackReg && !items.some((p) => p.id === fallbackReg?.patient.id)) {
        items.unshift({
          id: fallbackReg.patient.id,
          patient_code: fallbackReg.patient.patient_code,
          display_name: fallbackReg.patient.display_name,
        });
      }
      setPatients(items);

      const targetId = selectedPatientId ?? items[0]?.id ?? null;
      if (targetId) {
        if (targetId !== selectedPatientId) {
          onSelectPatientId(targetId);
        }
        try {
          const det = await api.get<PatientDetailPayload>(`/api/patients/${targetId}`);
          setDetail(det);
          const latestA = det.assessments[0];
          const latestR = det.reviews[0];
          if (latestA) {
            setReviewLevel(latestR?.confirmed_triage_level ?? latestA.preliminary_triage_level ?? 3);
            setReviewDept(latestR?.confirmed_department || latestA.recommended_department || "General Medicine");
          }
        } catch (err) {
          if (fallbackReg && fallbackReg.patient.id === targetId && fallbackReg.assessment) {
            const det = buildFallbackDetail(fallbackReg);
            setDetail(det);
            const latestA = det.assessments[0];
            const latestR = det.reviews[0];
            if (latestA) {
              setReviewLevel(latestR?.confirmed_triage_level ?? latestA.preliminary_triage_level ?? 3);
              setReviewDept(latestR?.confirmed_department || latestA.recommended_department || "General Medicine");
            }
          } else {
            throw err;
          }
        }
      }
    } catch {
      notify("error", "Unable to load patient assessment");
    } finally {
      setLoading(false);
    }
  }, [session, selectedPatientId, initialRegisteredPayload, onSelectPatientId, notify]);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  const handleReviewAction = async (action: "confirmed" | "corrected" | "referred_immediate") => {
    if (!session) {
      notify("warning", "Clinician session required", "Open Clinician or Admin access to confirm assessments.");
      setAuthModalOpen(true);
      return;
    }
    const assessment = detail?.assessments[0];
    if (!assessment) return;

    const effectiveLevel = action === "referred_immediate" ? Math.min(reviewLevel, 2) : reviewLevel;
    const baselineDeptVal =
      detail?.reviews[0]?.confirmed_department ||
      detail?.queue_entries?.[0]?.confirmed_department ||
      detail?.queue_entries?.[0]?.recommended_department ||
      assessment.recommended_department ||
      "";
    const isExistingQueued = Boolean(detail?.queue_entries?.length);
    const deptChanged = Boolean(isExistingQueued && baselineDeptVal && reviewDept !== baselineDeptVal);
    const trimmedReason = overrideReason.trim();

    if (deptChanged && trimmedReason.length < 3) {
      notify(
        "warning",
        "Department change explanation required",
        `Explain why ${detail?.patient.patient_code} is being moved from ${baselineDeptVal} to ${reviewDept}.`
      );
      document.getElementById("ws-rev-reason")?.focus();
      return;
    }

    const reasonText =
      trimmedReason ||
      (action === "corrected" ? "Clinician adjusted priority during review" : null);

    setSubmitting(true);
    try {
      await api.post(`/api/triage/${assessment.id}/review`, {
        action,
        confirmed_triage_level: effectiveLevel,
        confirmed_department: reviewDept,
        override_reason: reasonText,
        notes: reviewNotes.trim() || null,
      });

      setReviewLevel(effectiveLevel);
      setDetail((prev) => {
        if (!prev) return prev;
        const updatedAssessments = prev.assessments.map((a, idx) =>
          idx === 0 ? { ...a, is_preliminary: false } : a
        );
        const optimisticReview = {
          id: Date.now(),
          reviewer_username: session.username,
          reviewer_role: session.role,
          action,
          confirmed_triage_level: effectiveLevel,
          confirmed_department: reviewDept,
          override_reason: reasonText,
          created_at: new Date().toISOString(),
        };
        return {
          ...prev,
          assessments: updatedAssessments,
          reviews: [optimisticReview, ...prev.reviews],
        };
      });

      notify("success", `Assessment ${action.replace("_", " ")}`, `P${effectiveLevel} · ${reviewDept}`);
      setOverrideReason("");
      setReviewNotes("");
      await loadBase();
      onReviewCompleted();
    } catch (err) {
      notify("error", "Review submission failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setSubmitting(false);
    }
  };

  if (!session) {
    return (
      <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl p-8 text-center space-y-4">
        <p className="text-sm font-semibold text-[#091C26]">Clinical Staff Sign-In Required</p>
        <p className="text-xs text-[#425864] max-w-md mx-auto">
          Sign in with your clinical account to view patient assessment records and submit triage confirmations.
        </p>
        <button
          type="button"
          onClick={() => setAuthModalOpen(true)}
          className="rounded-full bg-[#091C26] text-white px-6 py-2.5 text-xs font-semibold hover:bg-[#075E63] min-h-[42px]"
        >
          Sign In
        </button>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="space-y-5">
        <CardSkeleton count={3} />
        <TableSkeleton rows={5} />
      </div>
    );
  }

  const latestAssessment = detail?.assessments[0];
  const latestIntake = detail?.intake_records[0];
  const latestReview = detail?.reviews[0] || null;
  const latestQueueEntry = detail?.queue_entries?.[0] || null;
  const isReviewLocked =
    latestQueueEntry?.status === "under_consultation" || latestQueueEntry?.status === "completed";
  const baselineDept =
    latestReview?.confirmed_department ||
    latestQueueEntry?.confirmed_department ||
    latestQueueEntry?.recommended_department ||
    latestAssessment?.recommended_department ||
    "";
  const isExistingQueuePatient = Boolean(latestQueueEntry);
  const isDeptChanged = Boolean(isExistingQueuePatient && baselineDept && reviewDept !== baselineDept);
  const isPreliminary = Boolean(latestAssessment && !latestReview && latestAssessment.is_preliminary);
  const displayLevel = latestReview
    ? latestReview.confirmed_triage_level
    : latestAssessment?.preliminary_triage_level ?? null;
  const displayDept = latestReview
    ? latestReview.confirmed_department
    : latestAssessment?.recommended_department ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-xl sm:text-2xl font-bold text-[#091C26]">Clinical Assessment</h3>
          <p className="text-xs sm:text-sm text-[#425864]">
            Review intake vitals, deterministic red flags, validation warnings, and confirm queue placement.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="ws-assess-patient-select" className="text-xs font-semibold text-[#425864]">
            Patient:
          </label>
          <select
            id="ws-assess-patient-select"
            value={detail?.patient.id || ""}
            onChange={(e) => onSelectPatientId(Number(e.target.value))}
            className="rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs sm:text-sm font-semibold text-[#091C26] min-h-[42px] max-w-xs"
          >
            {patients.map((p) => (
              <option key={p.id} value={p.id}>
                {p.effective_priority ? `[P${p.effective_priority}] ` : ""}
                {p.patient_code} · {p.display_name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {!detail || !latestAssessment || !latestIntake ? (
        <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-8 text-center text-sm text-[#425864]">
          No assessment selected. Register a patient first to review clinical triage results.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left: Patient Summary & Recorded Vitals */}
          <section
            aria-label="Patient summary and vital signs"
            className="lg:col-span-5 rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 sm:p-6 space-y-5"
          >
            <div className="border-b border-[#D5DFE5] pb-4">
              <h4 className="font-display text-lg font-bold text-[#091C26]">{detail.patient.display_name}</h4>
              <p className="text-xs sm:text-sm text-[#425864] mt-0.5">
                {detail.patient.patient_code} · Age {detail.patient.age ?? "Not recorded"} · {detail.patient.sex}
                {latestIntake.symptom_duration_hours !== null && ` · Duration ${latestIntake.symptom_duration_hours} hrs`}
              </p>
              <ConditionBadgeList badges={detail.condition_badges} maxVisible={6} />
            </div>

            <div>
              <p className="text-xs font-semibold text-[#425864] mb-1.5">Chief Complaint</p>
              <p className="rounded-xl bg-[#F8FAFC] border border-[#D5DFE5] p-3.5 text-sm text-[#091C26]">
                {latestIntake.chief_complaint}
              </p>
              {latestIntake.detected_languages?.length > 0 && (
                <p className="text-[11px] text-[#425864] mt-1.5">
                  Detected scripts: {latestIntake.detected_languages.join(", ")}
                </p>
              )}
            </div>

            <div>
              <p className="text-xs font-semibold text-[#425864] mb-2">Recorded Vital Signs</p>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <VitalBox
                  label="Blood Pressure"
                  value={
                    latestIntake.systolic_bp !== null && latestIntake.diastolic_bp !== null
                      ? `${latestIntake.systolic_bp}/${latestIntake.diastolic_bp} mmHg`
                      : "Optional · Not recorded"
                  }
                />
                <VitalBox
                  label="Pulse Rate"
                  value={latestIntake.pulse_rate !== null ? `${latestIntake.pulse_rate} bpm` : "Optional · Not recorded"}
                />
                <VitalBox
                  label="Temperature"
                  value={
                    latestIntake.temperature !== null
                      ? `${latestIntake.temperature} ${latestIntake.temperature_unit || "(Unit missing)"}`
                      : "Optional · Not recorded"
                  }
                  missing={latestIntake.temperature !== null && !latestIntake.temperature_unit}
                />
                <VitalBox
                  label="SpO2"
                  value={latestIntake.spo2 !== null ? `${latestIntake.spo2}%` : "Optional · Not recorded"}
                />
              </div>
            </div>

            <div className="space-y-1.5 pt-3 border-t border-[#D5DFE5] text-xs sm:text-sm">
              <p>
                <span className="text-[#425864]">History: </span>
                <span className="text-[#091C26] font-medium">{latestIntake.known_conditions || "None reported"}</span>
              </p>
              <p>
                <span className="text-[#425864]">Medications: </span>
                <span className="text-[#091C26] font-medium">{latestIntake.current_medications || "None reported"}</span>
              </p>
              {latestIntake.additional_observations && (
                <p>
                  <span className="text-[#425864]">Observations: </span>
                  <span className="text-[#091C26] font-medium">{latestIntake.additional_observations}</span>
                </p>
              )}
            </div>
          </section>

          {/* Right: Focused Clinical Assessment & Clinician Review */}
          <section aria-label="Assessment findings and clinician review" className="lg:col-span-7 space-y-5">
            <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 sm:p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D5DFE5] pb-4">
                <div>
                  <h4 className="font-display text-lg font-bold text-[#091C26]">Assessment Findings</h4>
                  <p className="text-xs text-[#425864] mt-0.5 tabular-nums">
                    Safety rules: {latestAssessment.rule_version} · Processed in {latestAssessment.processing_time_ms} ms
                  </p>
                </div>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 text-xs font-semibold border ${
                    isPreliminary
                      ? "bg-amber-50 text-amber-950 border-amber-300"
                      : "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5]"
                  }`}
                >
                  {isPreliminary
                    ? "Preliminary — Clinician review required"
                    : `Confirmed by ${latestReview?.reviewer_username || "Clinician"}`}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="rounded-xl bg-[#F8FAFC] border border-[#D5DFE5] p-4 space-y-2">
                  <p className="text-xs font-medium text-[#425864]">
                    {latestReview ? "Confirmed Triage Priority" : "Suggested Triage Priority"}
                  </p>
                  <PriorityBadge
                    level={displayLevel}
                    isPreliminary={isPreliminary}
                    abstained={isPreliminary && latestAssessment.abstained}
                  />
                  {latestReview &&
                    latestAssessment.preliminary_triage_level !== null &&
                    latestReview.confirmed_triage_level !== latestAssessment.preliminary_triage_level && (
                      <p className="text-[11px] text-[#425864] tabular-nums">
                        AI suggested: P{latestAssessment.preliminary_triage_level}
                      </p>
                    )}
                  {!latestAssessment.abstained && latestAssessment.calibrated_confidence !== null && (
                    <p className="text-[11px] text-[#425864] tabular-nums">
                      Calibrated confidence: {(latestAssessment.calibrated_confidence * 100).toFixed(1)}%
                    </p>
                  )}
                </div>

                <div className="rounded-xl bg-[#F8FAFC] border border-[#D5DFE5] p-4 space-y-1.5">
                  <p className="text-xs font-medium text-[#425864]">
                    {latestReview ? "Confirmed Department" : "Recommended Department"}
                  </p>
                  <p className="font-display text-base font-bold text-[#091C26]">
                    {displayDept || "Requires clinician selection"}
                  </p>
                  {latestReview &&
                    latestAssessment.recommended_department &&
                    latestReview.confirmed_department !== latestAssessment.recommended_department && (
                      <p className="text-[11px] text-[#425864]">
                        AI recommended: {latestAssessment.recommended_department}
                      </p>
                    )}
                </div>
              </div>

              {latestAssessment.detected_red_flags.length > 0 && (
                <div role="alert" className="rounded-xl bg-red-50 border border-red-200 p-4 space-y-1.5">
                  <p className="text-sm font-semibold text-red-950 flex items-center gap-2">
                    <ShieldAlert className="h-4 w-4 text-red-700 shrink-0" aria-hidden="true" />
                    <span>Detected Concerns ({latestAssessment.triggered_rule_id || "ML + Primer Rules"})</span>
                  </p>
                  <ul className="list-disc pl-5 text-xs text-red-900 space-y-1">
                    {latestAssessment.detected_red_flags.map((rf, i) => (
                      <li key={i}>{rf}</li>
                    ))}
                  </ul>
                </div>
              )}

              {latestAssessment.abstained && (
                <div role="status" className="rounded-xl bg-amber-50 border border-amber-300 p-4 space-y-1">
                  <p className="text-sm font-semibold text-amber-950 flex items-center gap-2">
                    <AlertCircle className="h-4 w-4 text-amber-700 shrink-0" aria-hidden="true" />
                    <span>Model Abstained</span>
                  </p>
                  <p className="text-xs text-amber-900">{latestAssessment.abstention_reason}</p>
                </div>
              )}

              {(latestAssessment.missing_fields.length > 0 || latestAssessment.invalid_fields.length > 0) && (
                <div className="rounded-xl bg-[#F8FAFC] border border-[#D5DFE5] p-4 space-y-1 text-xs">
                  <p className="font-semibold text-[#091C26] flex items-center gap-1.5">
                    <FileWarning className="h-4 w-4 text-amber-700 shrink-0" aria-hidden="true" />
                    <span>Input Validation Checks</span>
                  </p>
                  {latestAssessment.missing_fields.length > 0 && (
                    <p className="text-[#425864]">Missing fields: {latestAssessment.missing_fields.join(", ")}</p>
                  )}
                  {latestAssessment.invalid_fields.map((inv, idx) => (
                    <p key={idx} className="text-red-800 font-medium">
                      • {inv}
                    </p>
                  ))}
                </div>
              )}

              <div className="space-y-1.5">
                <p className="text-xs font-semibold text-[#425864]">Supporting Assessment Notes</p>
                <ul className="space-y-1 text-xs text-[#425864]">
                  {latestAssessment.reasons.map((r, i) => (
                    <li key={i}>• {r}</li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Clinician Confirmation Controls */}
            {isReviewLocked ? (
              <div
                role="status"
                className="rounded-2xl border border-[#D5DFE5] bg-[#F8FAFC] p-5 sm:p-6 flex items-start gap-3"
              >
                <ShieldCheck className="h-5 w-5 text-[#075E63] shrink-0 mt-0.5" aria-hidden="true" />
                <div>
                  <h4 className="text-sm font-semibold text-[#091C26]">
                    {latestQueueEntry?.status === "under_consultation"
                      ? "Patient is in consultation — editing locked"
                      : "Consultation completed — editing locked"}
                  </h4>
                  <p className="text-xs text-[#425864] mt-1">
                    Confirmed triage priority and department cannot be changed once consultation has started.
                  </p>
                </div>
              </div>
            ) : (
              <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 sm:p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-[#D5DFE5] pb-3">
                <ShieldCheck className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
                <h4 className="text-sm font-semibold text-[#091C26]">Clinician Review & Confirmation</h4>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="ws-rev-prio" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                    Confirmed Priority Level
                  </label>
                  <select
                    id="ws-rev-prio"
                    value={reviewLevel}
                    onChange={(e) => setReviewLevel(Number(e.target.value))}
                    className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3 py-2.5 text-sm min-h-[44px]"
                  >
                    <option value={1}>P1 · Critical</option>
                    <option value={2}>P2 · Emergency</option>
                    <option value={3}>P3 · Urgent</option>
                    <option value={4}>P4 · Standard</option>
                    <option value={5}>P5 · Routine</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="ws-rev-dept" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                    Confirmed Department
                  </label>
                  <select
                    id="ws-rev-dept"
                    value={reviewDept}
                    onChange={(e) => setReviewDept(e.target.value)}
                    className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3 py-2.5 text-sm min-h-[44px]"
                  >
                    {departments.map((d) => (
                      <option key={d.id} value={d.name}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label
                    htmlFor="ws-rev-reason"
                    className={`block text-xs font-semibold mb-1.5 ${
                      isDeptChanged ? "text-amber-900" : "text-[#091C26]"
                    }`}
                  >
                    {isDeptChanged ? "Department Change Explanation * (Required)" : "Adjustment Reason (Optional)"}
                  </label>
                  <input
                    id="ws-rev-reason"
                    type="text"
                    required={isDeptChanged}
                    placeholder={
                      isDeptChanged
                        ? `Required: explain switch from ${baselineDept} to ${reviewDept}...`
                        : "Reason for overriding AI suggestion..."
                    }
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    className={`w-full rounded-xl border px-3 py-2.5 text-sm min-h-[44px] ${
                      isDeptChanged
                        ? "border-amber-400 bg-amber-50/40 focus:border-[#075E63]"
                        : "border-[#D5DFE5]"
                    }`}
                  />
                  {isDeptChanged && (
                    <p className="text-[11px] text-amber-900 mt-1">
                      Reassigning queued patient department ({baselineDept} → {reviewDept}) requires an explanation.
                    </p>
                  )}
                </div>
                <div>
                  <label htmlFor="ws-rev-notes" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                    Clinical Review Notes (Optional)
                  </label>
                  <input
                    id="ws-rev-notes"
                    type="text"
                    placeholder="Bed allocation or immediate vitals recheck..."
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    className="w-full rounded-xl border border-[#D5DFE5] px-3 py-2.5 text-sm min-h-[44px]"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleReviewAction("confirmed")}
                  className="inline-flex items-center gap-2 rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs sm:text-sm font-semibold hover:bg-[#075E63] min-h-[44px]"
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>Confirm Suggestion</span>
                </button>

                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleReviewAction("corrected")}
                  className="inline-flex items-center gap-2 rounded-full border border-[#D5DFE5] bg-white text-[#091C26] px-5 py-2.5 text-xs sm:text-sm font-semibold hover:border-[#075E63] min-h-[44px]"
                >
                  <Edit3 className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
                  <span>Save Adjustment</span>
                </button>

                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleReviewAction("referred_immediate")}
                  className="inline-flex items-center gap-2 rounded-full bg-red-700 text-white px-5 py-2.5 text-xs sm:text-sm font-semibold hover:bg-red-800 sm:ml-auto min-h-[44px]"
                >
                  <Siren className="h-4 w-4" aria-hidden="true" />
                  <span>Trigger Immediate Review</span>
                </button>
              </div>
            </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
};
