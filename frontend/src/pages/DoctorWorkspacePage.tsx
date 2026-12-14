import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Clock,
  Edit3,
  History,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Siren,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatWaitDuration } from "../lib/priority";
import { PriorityBadge, QueueStatusBadge } from "../components/PriorityBadge";
import { TableSkeleton } from "../components/Skeletons";
import { useAuth } from "../components/AuthContext";
import { useToast } from "../components/ToastProvider";
import type { DepartmentItem, QueueItem, TriageAssessment } from "../types/mednex";

interface DoctorPatientDetail {
  patient: { id: number; patient_code: string; display_name: string; age: number | null; sex: string };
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
    notes: string | null;
    created_at: string;
  }>;
  history: Array<{
    id: number;
    actor_username: string;
    action: string;
    details: string;
    created_at: string;
  }>;
}

export const DoctorWorkspacePage: React.FC = () => {
  const { session } = useAuth();
  const { notify } = useToast();

  const assignedDepts = useMemo(() => session?.assigned_departments || [], [session]);
  const [selectedDept, setSelectedDept] = useState<string>("All");
  const [queueItems, setQueueItems] = useState<QueueItem[]>([]);
  const [allDepartments, setAllDepartments] = useState<DepartmentItem[]>([]);
  const [selectedQueue, setSelectedQueue] = useState<QueueItem | null>(null);
  const [patientDetail, setPatientDetail] = useState<DoctorPatientDetail | null>(null);

  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [busyAction, setBusyAction] = useState(false);

  const [reassessOpen, setReassessOpen] = useState(false);
  const [reassessLevel, setReassessLevel] = useState(2);
  const [reassessDept, setReassessDept] = useState("General Medicine");
  const [reassessReason, setReassessReason] = useState("");
  const [consultNotes, setConsultNotes] = useState("");

  const loadQueueAndDepts = useCallback(async () => {
    try {
      const [qRes, dRes] = await Promise.all([
        api.get<{ items: QueueItem[] }>("/api/queue"),
        api.get<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      const items = qRes.items || [];
      setQueueItems(items);
      setAllDepartments(dRes.items || []);

      setSelectedQueue((prev) => {
        if (prev) {
          const updated = items.find((i) => i.id === prev.id);
          if (updated) return updated;
        }
        return items.find((i) => i.status !== "completed") || items[0] || null;
      });
    } catch (err) {
      notify("error", "Unable to load physician queue", err instanceof ApiError ? err.message : undefined);
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadQueueAndDepts();
  }, [loadQueueAndDepts]);

  useEffect(() => {
    if (!selectedQueue) {
      setPatientDetail(null);
      return;
    }
    setDetailLoading(true);
    api
      .get<DoctorPatientDetail>(`/api/patients/${selectedQueue.patient_id}`)
      .then((res) => {
        setPatientDetail(res);
        setReassessLevel(selectedQueue.confirmed_priority || selectedQueue.preliminary_priority || 3);
        setReassessDept(selectedQueue.effective_department || "General Medicine");
      })
      .catch((err) => {
        setPatientDetail(null);
        notify("error", "Patient detail restricted", err instanceof ApiError ? err.message : undefined);
      })
      .finally(() => setDetailLoading(false));
  }, [selectedQueue?.patient_id, selectedQueue?.id, notify]);

  const filteredQueue = useMemo(() => {
    if (selectedDept === "All") return queueItems;
    return queueItems.filter((q) => q.effective_department === selectedDept);
  }, [queueItems, selectedDept]);

  const handleStatusChange = async (queueId: number, status: "under_consultation" | "completed") => {
    setBusyAction(true);
    try {
      await api.patch(`/api/queue/${queueId}/status`, {
        status,
        notes: consultNotes.trim() || `Physician updated status to ${status.replace("_", " ")}`,
      });
      notify(
        "success",
        status === "under_consultation" ? "Consultation started" : "Consultation completed"
      );
      setConsultNotes("");
      await loadQueueAndDepts();
    } catch (err) {
      notify("error", "Unable to update status", err instanceof ApiError ? err.message : undefined);
    } finally {
      setBusyAction(false);
    }
  };

  const handleReassess = async (action: "corrected" | "referred_immediate") => {
    const latestA = patientDetail?.assessments?.[0];
    if (!latestA) {
      notify("warning", "Initial triage assessment required first");
      return;
    }
    if (action === "corrected" && !reassessReason.trim()) {
      notify("warning", "Clinical reassessment reason is required");
      return;
    }
    setBusyAction(true);
    try {
      await api.post(`/api/triage/${latestA.id}/review`, {
        action,
        confirmed_triage_level: action === "referred_immediate" ? Math.min(reassessLevel, 2) : reassessLevel,
        confirmed_department: reassessDept,
        override_reason: reassessReason.trim() || "Doctor priority reassessment during consultation",
        notes: consultNotes.trim() || undefined,
      });
      notify(
        "success",
        action === "referred_immediate" ? "Immediate emergency referral issued" : "Priority reassessed & updated"
      );
      setReassessOpen(false);
      setReassessReason("");
      await loadQueueAndDepts();
    } catch (err) {
      notify("error", "Reassessment failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setBusyAction(false);
    }
  };

  const latestIntake = patientDetail?.intake_records?.[0];
  const latestAssessment = patientDetail?.assessments?.[0];
  const latestReview = patientDetail?.reviews?.[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold text-[#075E63] uppercase tracking-wider">Department Consultation Console</p>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Doctor Workspace</h1>
          <p className="text-xs sm:text-sm text-[#425864] mt-0.5">
            Scoped strictly to your assigned departments. Conduct consultations, review triage history, and reassess patient priority.
          </p>
        </div>

        <button
          type="button"
          onClick={loadQueueAndDepts}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px] self-start"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Sync Queue</span>
        </button>
      </div>

      {/* Assigned Departments Bar */}
      <section className="liquid-glass-solid rounded-3xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-[#091C26] inline-flex items-center gap-1.5 mr-1">
            <ShieldCheck className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
            <span>Authorized Departments:</span>
          </span>
          <button
            type="button"
            onClick={() => setSelectedDept("All")}
            className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
              selectedDept === "All"
                ? "bg-[#091C26] text-white"
                : "bg-white border border-[#D5DFE5] text-[#425864] hover:border-[#075E63]"
            }`}
          >
            All Assigned ({queueItems.length})
          </button>
          {assignedDepts.map((dept) => {
            const count = queueItems.filter((q) => q.effective_department === dept).length;
            return (
              <button
                key={dept}
                type="button"
                onClick={() => setSelectedDept(dept)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                  selectedDept === dept
                    ? "bg-[#075E63] text-white"
                    : "bg-[#EAF6FA] border border-[#80DDD5] text-[#075E63] hover:bg-white"
                }`}
              >
                {dept} ({count})
              </button>
            );
          })}
        </div>

        <span className="text-[11px] text-[#425864]">
          Other departments remain access-restricted by backend RBAC.
        </span>
      </section>

      {loading ? (
        <TableSkeleton rows={5} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Prioritized Assigned Patient Queue */}
          <section className="lg:col-span-5 liquid-glass-solid rounded-3xl p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-[#D5DFE5] pb-3">
              <h2 className="font-display text-sm font-bold text-[#091C26]">
                Prioritized Patient Queue ({filteredQueue.length})
              </h2>
              <span className="text-[11px] text-[#425864]">Confirmed priority order</span>
            </div>

            {filteredQueue.length === 0 ? (
              <p className="text-xs text-[#425864] py-4">No patients in your assigned departments match this filter.</p>
            ) : (
              <div className="space-y-2.5 max-h-[620px] overflow-y-auto pr-1">
                {filteredQueue.map((item) => {
                  const active = selectedQueue?.id === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedQueue(item)}
                      className={`w-full text-left rounded-2xl p-3.5 border transition-colors space-y-2 ${
                        active
                          ? "bg-[#091C26] text-white border-[#091C26] shadow-sm"
                          : "bg-white/85 text-[#091C26] border-white hover:border-[#075E63]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`font-mono text-xs font-bold ${active ? "text-[#80DDD5]" : "text-[#075E63]"}`}>
                          {item.token_number} · {item.effective_department}
                        </span>
                        <QueueStatusBadge status={item.status} />
                      </div>
                      <p className="text-sm font-bold truncate">{item.display_name}</p>
                      <p className={`text-xs line-clamp-1 ${active ? "text-[#D5DFE5]" : "text-[#425864]"}`}>
                        {item.chief_complaint}
                      </p>
                      <div className="flex items-center justify-between gap-2 pt-1">
                        <PriorityBadge
                          level={item.confirmed_priority ?? item.preliminary_priority}
                          isPreliminary={item.confirmed_priority === null}
                          abstained={item.abstained && item.confirmed_priority === null}
                        />
                        <span className={`text-[11px] inline-flex items-center gap-1 ${active ? "text-[#D5DFE5]" : "text-[#425864]"}`}>
                          <Clock className="h-3 w-3" aria-hidden="true" />
                          {formatWaitDuration(item.waiting_minutes)}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </section>

          {/* Selected Patient Clinical & Consultation Panel */}
          <section className="lg:col-span-7 liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-5">
            {!selectedQueue ? (
              <p className="text-sm text-[#425864]">Select a patient from your department queue to begin consultation.</p>
            ) : detailLoading || !patientDetail ? (
              <TableSkeleton rows={4} />
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#D5DFE5] pb-4">
                  <div>
                    <p className="font-mono text-xs font-semibold text-[#075E63]">
                      {selectedQueue.token_number} · {patientDetail.patient.patient_code} · {selectedQueue.effective_department}
                    </p>
                    <h2 className="font-display text-xl font-bold text-[#091C26] mt-0.5">
                      {patientDetail.patient.display_name}
                      <span className="text-sm font-normal text-[#425864] ml-2">
                        ({patientDetail.patient.age ?? "—"} yrs · {patientDetail.patient.sex})
                      </span>
                    </h2>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <PriorityBadge
                      level={selectedQueue.confirmed_priority ?? selectedQueue.preliminary_priority}
                      isPreliminary={selectedQueue.confirmed_priority === null}
                      abstained={selectedQueue.abstained && selectedQueue.confirmed_priority === null}
                    />
                    <QueueStatusBadge status={selectedQueue.status} />
                  </div>
                </div>

                {/* Vitals & Intake */}
                {latestIntake && (
                  <div className="space-y-3">
                    <div className="rounded-2xl bg-[#F8FAFC] border border-[#D5DFE5] p-3.5">
                      <p className="text-[11px] font-semibold text-[#425864] uppercase">Chief Complaint &amp; History</p>
                      <p className="text-sm font-medium text-[#091C26] mt-1">{latestIntake.chief_complaint}</p>
                      {(latestIntake.known_conditions || latestIntake.current_medications) && (
                        <p className="text-xs text-[#425864] mt-2">
                          <strong>Conditions:</strong> {latestIntake.known_conditions || "None"} ·{" "}
                          <strong>Medications:</strong> {latestIntake.current_medications || "None"}
                        </p>
                      )}
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                      <div className="rounded-xl bg-white/85 border border-[#D5DFE5] p-2.5 text-xs">
                        <p className="text-[#425864]">Blood Pressure</p>
                        <p className="font-bold text-[#091C26] mt-0.5 tabular-nums">
                          {latestIntake.systolic_bp != null && latestIntake.diastolic_bp != null
                            ? `${latestIntake.systolic_bp}/${latestIntake.diastolic_bp} mmHg`
                            : "Missing"}
                        </p>
                      </div>
                      <div className="rounded-xl bg-white/85 border border-[#D5DFE5] p-2.5 text-xs">
                        <p className="text-[#425864]">Pulse Rate</p>
                        <p className="font-bold text-[#091C26] mt-0.5 tabular-nums">
                          {latestIntake.pulse_rate != null ? `${latestIntake.pulse_rate} bpm` : "Missing"}
                        </p>
                      </div>
                      <div className="rounded-xl bg-white/85 border border-[#D5DFE5] p-2.5 text-xs">
                        <p className="text-[#425864]">Temperature</p>
                        <p className="font-bold text-[#091C26] mt-0.5 tabular-nums">
                          {latestIntake.temperature != null
                            ? `${latestIntake.temperature} ${latestIntake.temperature_unit || "unit missing"}`
                            : "Missing"}
                        </p>
                      </div>
                      <div className="rounded-xl bg-white/85 border border-[#D5DFE5] p-2.5 text-xs">
                        <p className="text-[#425864]">SpO2</p>
                        <p className="font-bold text-[#091C26] mt-0.5 tabular-nums">
                          {latestIntake.spo2 != null ? `${latestIntake.spo2}%` : "Missing"}
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                {/* Previous Triage & Clinician Confirmation */}
                {latestAssessment && (
                  <div className="rounded-2xl bg-[#EAF6FA]/75 border border-[#80DDD5] p-4 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[#075E63] inline-flex items-center gap-1.5">
                        <Activity className="h-4 w-4" aria-hidden="true" />
                        Prior Triage Assessment &amp; Confirmation
                      </span>
                      {latestAssessment.escalation_triggered && (
                        <span className="inline-flex items-center gap-1 text-red-900 font-semibold">
                          <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                          Rule: {latestAssessment.triggered_rule_id}
                        </span>
                      )}
                    </div>
                    {latestAssessment.detected_red_flags.length > 0 && (
                      <p className="text-red-900 font-medium">
                        Red Flags: {latestAssessment.detected_red_flags.join(", ")}
                      </p>
                    )}
                    {latestReview ? (
                      <p className="text-[#091C26]">
                        Confirmed <strong>P{latestReview.confirmed_triage_level}</strong> ({latestReview.confirmed_department}) by{" "}
                        <strong>{latestReview.reviewer_username}</strong> ({latestReview.reviewer_role})
                        {latestReview.override_reason ? ` — Reason: ${latestReview.override_reason}` : ""}
                      </p>
                    ) : (
                      <p className="text-amber-900 font-semibold">
                        Awaiting clinician confirmation before consultation.
                      </p>
                    )}
                  </div>
                )}

                {/* Consultation Actions */}
                <div className="rounded-2xl bg-white/85 border border-white p-4 space-y-3">
                  <div>
                    <label htmlFor="doc-consult-notes" className="block text-xs font-semibold text-[#091C26] mb-1">
                      Consultation Status Note (optional)
                    </label>
                    <input
                      id="doc-consult-notes"
                      type="text"
                      value={consultNotes}
                      onChange={(e) => setConsultNotes(e.target.value)}
                      placeholder="Document consultation observations or handoff notes"
                      className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[40px]"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5">
                    {selectedQueue.status === "waiting" && (
                      <button
                        type="button"
                        disabled={busyAction}
                        onClick={() => handleStatusChange(selectedQueue.id, "under_consultation")}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-4 py-2.5 text-xs font-semibold hover:bg-[#091C26] min-h-[40px]"
                      >
                        <Play className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Start Consultation</span>
                      </button>
                    )}

                    {(selectedQueue.status === "waiting" || selectedQueue.status === "under_consultation") && (
                      <button
                        type="button"
                        disabled={busyAction}
                        onClick={() => handleStatusChange(selectedQueue.id, "completed")}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-4 py-2.5 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Complete Consultation</span>
                      </button>
                    )}

                    {latestAssessment && (
                      <button
                        type="button"
                        onClick={() => setReassessOpen((v) => !v)}
                        className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2.5 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
                      >
                        <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Reassess Priority / Dept</span>
                      </button>
                    )}
                  </div>

                  {reassessOpen && latestAssessment && (
                    <div className="pt-3 border-t border-[#D5DFE5] space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label htmlFor="doc-re-lvl" className="block text-xs font-semibold text-[#091C26] mb-1">
                            Updated Priority Level
                          </label>
                          <select
                            id="doc-re-lvl"
                            value={reassessLevel}
                            onChange={(e) => setReassessLevel(Number(e.target.value))}
                            className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3 py-2 text-xs min-h-[40px]"
                          >
                            <option value={1}>P1 · Critical</option>
                            <option value={2}>P2 · Emergent</option>
                            <option value={3}>P3 · Urgent</option>
                            <option value={4}>P4 · Standard</option>
                            <option value={5}>P5 · Routine</option>
                          </select>
                        </div>

                        <div>
                          <label htmlFor="doc-re-dept" className="block text-xs font-semibold text-[#091C26] mb-1">
                            Reassign / Refer Department
                          </label>
                          <select
                            id="doc-re-dept"
                            value={reassessDept}
                            onChange={(e) => setReassessDept(e.target.value)}
                            className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3 py-2 text-xs min-h-[40px]"
                          >
                            {allDepartments.map((d) => (
                              <option key={d.id} value={d.name}>
                                {d.name}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>

                      <div>
                        <label htmlFor="doc-re-reason" className="block text-xs font-semibold text-[#091C26] mb-1">
                          Clinical Reassessment Reason *
                        </label>
                        <input
                          id="doc-re-reason"
                          type="text"
                          value={reassessReason}
                          onChange={(e) => setReassessReason(e.target.value)}
                          placeholder="e.g., ECG changes noted — upgrade to P1 Emergency"
                          className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3 py-2 text-xs min-h-[40px]"
                        />
                      </div>

                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={busyAction}
                          onClick={() => handleReassess("corrected")}
                          className="rounded-full bg-[#075E63] text-white px-4 py-2 text-xs font-semibold hover:bg-[#091C26]"
                        >
                          Save Reassessment
                        </button>
                        <button
                          type="button"
                          disabled={busyAction}
                          onClick={() => handleReassess("referred_immediate")}
                          className="inline-flex items-center gap-1 rounded-full bg-red-700 text-white px-4 py-2 text-xs font-semibold hover:bg-red-800"
                        >
                          <Siren className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Escalate Immediate Referral</span>
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Patient Timeline / History */}
                <div className="space-y-2">
                  <p className="text-xs font-bold text-[#091C26] inline-flex items-center gap-1.5">
                    <History className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                    Patient Activity History ({patientDetail.history.length})
                  </p>
                  <div className="max-h-40 overflow-y-auto space-y-1.5 pr-1">
                    {patientDetail.history.map((h) => (
                      <div key={h.id} className="rounded-xl bg-white/75 border border-white px-3 py-2 text-xs">
                        <span className="font-semibold text-[#091C26]">{h.action}</span>
                        <span className="text-[#425864]"> — {h.details}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
};
