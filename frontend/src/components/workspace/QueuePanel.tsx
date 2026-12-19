import React, { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  BellRing,
  Check,
  CheckCircle2,
  History,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  Stethoscope,
  Tv,
  X,
} from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { formatWaitDuration, getQueueUrgencyRank } from "../../lib/priority";
import { announceTokenCallout } from "../../lib/tokenAnnouncer";
import { ConditionBadgeList } from "../ConditionBadges";
import { PriorityBadge, QueueStatusBadge } from "../PriorityBadge";
import { TableSkeleton } from "../Skeletons";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";
import { WaitingDisplayView } from "./WaitingDisplayView";
import type { ConditionBadge, DepartmentItem, EscalationAlertItem, QueueItem, VitalsSummary } from "../../types/mednex";

interface QueueResponse {
  items: QueueItem[];
  total: number;
  breached_count?: number;
  unacknowledged_alerts: EscalationAlertItem[];
}

interface PatientDrawerPayload {
  patient: { id: number; patient_code: string; display_name: string; age: number | null; sex: string };
  condition_badges?: ConditionBadge[];
  vitals_summary?: VitalsSummary | null;
  intake_records: Array<{ chief_complaint: string; systolic_bp: number | null; diastolic_bp: number | null; spo2: number | null }>;
  queue_entries: Array<{
    token_number: string;
    status?: string;
    arrival_time: string | null;
    review_confirmed_at: string | null;
    consultation_started_at: string | null;
    completed_at: string | null;
  }>;
  reviews: Array<{
    id: number;
    reviewer_username: string;
    action: string;
    confirmed_triage_level: number;
    confirmed_department: string;
    override_reason: string | null;
    created_at: string;
  }>;
  history: Array<{
    id: number;
    action: string;
    details: string;
    created_at: string;
  }>;
}

export const QueuePanel: React.FC<{
  initialDeptFilter: string;
  initialView?: "queue" | "tv";
  onViewChange?: (view: "queue" | "tv") => void;
  onInspectAssessment: (patientId: number | null) => void;
  onQueueUpdated: () => void;
}> = ({ initialDeptFilter, initialView = "queue", onViewChange, onInspectAssessment, onQueueUpdated }) => {
  const [data, setData] = useState<QueueResponse | null>(null);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeView, setActiveView] = useState<"queue" | "tv">(initialView);

  const [search, setSearch] = useState("");
  const [deptFilter, setDeptFilter] = useState(initialDeptFilter || "All");
  const [prioFilter, setPrioFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");
  const [breachedOnly, setBreachedOnly] = useState(false);
  const [sortBy, setSortBy] = useState<"default" | "wait_desc" | "arrival_desc">("default");

  const [drawerData, setDrawerData] = useState<PatientDrawerPayload | null>(null);
  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();

  useEffect(() => {
    setDeptFilter(initialDeptFilter || "All");
  }, [initialDeptFilter]);

  useEffect(() => {
    setActiveView(initialView);
  }, [initialView]);

  const switchView = (next: "queue" | "tv") => {
    setActiveView(next);
    onViewChange?.(next);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerData(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const fetchQueue = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (deptFilter !== "All") params.set("department", deptFilter);
      if (prioFilter !== "All") params.set("priority", prioFilter);
      if (statusFilter !== "All") params.set("status", statusFilter);
      if (breachedOnly) params.set("breached_only", "true");
      if (search.trim()) params.set("search", search.trim());

      const [qRes, dRes] = await Promise.all([
        api.get<QueueResponse>(`/api/queue?${params.toString()}`),
        api.get<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setData(qRes);
      setDepartments(dRes.items);
    } catch {
      notify("error", "Unable to load patient queue");
    } finally {
      setLoading(false);
    }
  }, [deptFilter, prioFilter, statusFilter, breachedOnly, search, notify]);

  useEffect(() => {
    fetchQueue();
  }, [fetchQueue]);

  const isAdmin = session?.role === "admin";

  const sortedItems = useMemo(() => {
    if (!data) return [];
    const copy = [...data.items];
    // Always keep emergency/critical/immediate-review patients first regardless of selected secondary sort
    copy.sort((a, b) => {
      const rankDiff = getQueueUrgencyRank(a) - getQueueUrgencyRank(b);
      if (rankDiff !== 0) return rankDiff;
      if (sortBy === "wait_desc") {
        return b.waiting_minutes - a.waiting_minutes;
      }
      if (sortBy === "arrival_desc") {
        return new Date(b.arrival_time).getTime() - new Date(a.arrival_time).getTime();
      }
      return new Date(a.arrival_time).getTime() - new Date(b.arrival_time).getTime();
    });
    return copy;
  }, [data, sortBy]);

  const handleStatusChange = async (
    queueId: number,
    status: string,
    item?: Pick<QueueItem, "token_number" | "effective_department" | "status" | "confirmed_priority" | "preliminary_priority">
  ) => {
    if (!session) {
      notify("warning", "Sign in required");
      setAuthModalOpen(true);
      return;
    }

    // Call out loudly & clearly right inside the click gesture when moving to consultation
    if (status === "under_consultation" && item) {
      const isUrgent =
        item.status === "referred_emergency" ||
        (item.confirmed_priority ?? item.preliminary_priority ?? 5) <= 2;
      announceTokenCallout(item.token_number, item.effective_department, {
        lang: "en",
        urgent: isUrgent,
        broadcast: true,
      });
    }

    try {
      await api.patch(`/api/queue/${queueId}/status`, { status });
      notify(
        "success",
        status === "completed"
          ? "Consultation completed — removed from queue"
          : status === "under_consultation" && item
          ? `Calling ${item.token_number} to ${item.effective_department}`
          : "Patient status updated"
      );
      await fetchQueue();
      onQueueUpdated();
    } catch (err) {
      notify("error", "Update blocked", err instanceof ApiError ? err.message : undefined);
    }
  };

  const handleAcknowledge = async (alertId: number) => {
    if (!session) {
      notify("warning", "Sign in required");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.post(`/api/alerts/${alertId}/acknowledge`, { notes: "Acknowledged in Patient Queue" });
      notify("success", "Urgent alert acknowledged");
      await fetchQueue();
      onQueueUpdated();
    } catch (err) {
      notify("error", "Acknowledge failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  const openDrawer = async (patientId: number | null) => {
    if (!session || patientId === null) {
      notify("warning", "Sign in required", "Sign in as clinical staff to inspect patient records.");
      setAuthModalOpen(true);
      return;
    }
    try {
      const res = await api.get<PatientDrawerPayload>(`/api/patients/${patientId}`);
      setDrawerData(res);
    } catch {
      notify("error", "Unable to load patient details");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-xl sm:text-2xl font-bold text-[#091C26]">
            {activeView === "tv" ? "Waiting Room Token Display" : "Live Patient Queue"}
          </h3>
          <p className="text-xs sm:text-sm text-[#425864]">
            {activeView === "tv"
              ? "Live privacy-safe token board with audio callouts inside the same queue workspace."
              : "Ordered by confirmed clinical priority while keeping chronological fairness within each tier."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="tablist"
            aria-label="Queue view mode"
            className="inline-flex items-center rounded-full border border-[#D5DFE5] bg-[#F8FAFC] p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeView === "queue"}
              onClick={() => switchView("queue")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors min-h-[34px] ${
                activeView === "queue"
                  ? "bg-[#091C26] text-white shadow-xs"
                  : "text-[#425864] hover:text-[#091C26]"
              }`}
            >
              <span>Queue List</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeView === "tv"}
              onClick={() => switchView("tv")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors min-h-[34px] ${
                activeView === "tv"
                  ? "bg-[#075E63] text-white shadow-xs"
                  : "text-[#425864] hover:text-[#075E63]"
              }`}
            >
              <Tv className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Waiting TV</span>
            </button>
          </div>

          {activeView === "queue" && (
            <>
              <button
                type="button"
                aria-pressed={breachedOnly}
                onClick={() => setBreachedOnly((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-semibold min-h-[42px] transition-colors ${
                  breachedOnly
                    ? "bg-amber-700 text-white border-amber-700"
                    : (data?.breached_count || 0) > 0
                    ? "bg-amber-50 text-amber-950 border-amber-300 hover:bg-amber-100"
                    : "bg-white text-[#425864] border-[#D5DFE5] hover:border-[#075E63]"
                }`}
              >
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Overdue ({data?.breached_count ?? 0})</span>
              </button>
              <button
                type="button"
                onClick={fetchQueue}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[42px]"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Refresh Queue</span>
              </button>
            </>
          )}
        </div>
      </div>

      {activeView === "tv" ? (
        <WaitingDisplayView embedded />
      ) : (
        <>

      {data && data.unacknowledged_alerts.length > 0 && (
        <div role="alert" className="rounded-2xl border border-red-300 bg-red-50/95 p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-red-950">
            <BellRing className="h-4 w-4 text-red-700 shrink-0" aria-hidden="true" />
            <span>Unacknowledged Urgent Clinical Alerts ({data.unacknowledged_alerts.length})</span>
          </div>
          <div className="space-y-2">
            {data.unacknowledged_alerts.map((al) => (
              <div
                key={al.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-xl bg-white border border-red-200 px-3.5 py-2.5 text-xs"
              >
                <span className="font-medium text-[#091C26]">{al.message}</span>
                <button
                  type="button"
                  onClick={() => handleAcknowledge(al.id)}
                  className="inline-flex items-center gap-1 rounded-full bg-red-700 text-white px-3.5 py-1.5 text-xs font-semibold hover:bg-red-800 shrink-0 min-h-[34px]"
                >
                  <Check className="h-3 w-3" aria-hidden="true" />
                  <span>Acknowledge</span>
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Search & Filters */}
      <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-2.5">
        <div className="relative lg:col-span-3 min-w-0">
          <Search className="h-4 w-4 text-[#425864] absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input
            type="search"
            aria-label="Search patients by ID, name, token, or complaint"
            placeholder="Search patient, token..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full min-w-0 rounded-xl border border-[#D5DFE5] bg-[#F8FAFC] pl-9 pr-3 py-2 text-xs sm:text-sm min-h-[42px]"
          />
        </div>

        <select
          aria-label="Filter by department"
          value={deptFilter}
          onChange={(e) => setDeptFilter(e.target.value)}
          className="lg:col-span-3 min-w-0 w-full rounded-xl border border-[#D5DFE5] bg-white px-2.5 py-2 text-xs sm:text-sm min-h-[42px]"
        >
          <option value="All">All Departments</option>
          {departments.map((d) => (
            <option key={d.id} value={d.name}>
              {d.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by priority"
          value={prioFilter}
          onChange={(e) => setPrioFilter(e.target.value)}
          className="lg:col-span-2 min-w-0 w-full rounded-xl border border-[#D5DFE5] bg-white px-2.5 py-2 text-xs sm:text-sm min-h-[42px]"
        >
          <option value="All">All Priorities</option>
          <option value="1">P1 · Critical</option>
          <option value="2">P2 · Emergency</option>
          <option value="3">P3 · Urgent</option>
          <option value="4">P4 · Standard</option>
          <option value="5">P5 · Routine</option>
        </select>

        <select
          aria-label="Filter by queue status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="lg:col-span-2 min-w-0 w-full rounded-xl border border-[#D5DFE5] bg-white px-2.5 py-2 text-xs sm:text-sm min-h-[42px]"
        >
          <option value="All">Active Statuses</option>
          <option value="awaiting_review">Awaiting Review</option>
          <option value="waiting">Waiting OPD</option>
          <option value="under_consultation">In Consultation</option>
          <option value="referred_emergency">Immediate Referral</option>
        </select>

        <select
          aria-label="Sort queue"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
          className="lg:col-span-2 min-w-0 w-full rounded-xl border border-[#D5DFE5] bg-white px-2.5 py-2 text-xs sm:text-sm min-h-[42px]"
        >
          <option value="default">Priority First</option>
          <option value="wait_desc">Longest Wait (P1+)</option>
          <option value="arrival_desc">Newest Arrival (P1+)</option>
        </select>
      </div>

      {loading ? (
        <TableSkeleton rows={6} />
      ) : sortedItems.length === 0 ? (
        <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-8 text-center text-sm text-[#425864]">
          No patients match the selected filters.
        </div>
      ) : (
        <>
          {/* Desktop Fixed-Layout Glass Table (Zero Horizontal Scroll) */}
          <div className="hidden lg:block rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs overflow-hidden">
            <table className="w-full table-fixed text-left text-sm">
              <thead className="bg-[#F8FAFC] text-xs font-semibold text-[#425864] border-b border-[#D5DFE5]">
                <tr>
                  <th className="w-[29%] px-3.5 py-3">Patient / Token</th>
                  <th className="w-[10%] px-2.5 py-3">Wait</th>
                  <th className="w-[20%] px-2.5 py-3">Priority</th>
                  <th className="w-[15%] px-2.5 py-3">Department</th>
                  <th className="w-[13%] px-2.5 py-3">Status</th>
                  <th className="w-[13%] px-3 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D5DFE5]">
                {sortedItems.map((item) => {
                  const urgent = item.requires_immediate_review || item.escalation_triggered;
                  return (
                    <tr
                      key={item.id}
                      onClick={() => openDrawer(item.patient_id)}
                      className={`cursor-pointer transition-colors hover:bg-[#F8FAFC] ${
                        urgent ? "bg-red-50/40" : ""
                      }`}
                    >
                      <td className="px-3.5 py-3.5 align-top break-words">
                        <div className="flex items-start gap-2 min-w-0">
                          {urgent && <ShieldAlert className="h-4 w-4 text-red-700 shrink-0 mt-0.5" aria-hidden="true" />}
                          <div className="min-w-0">
                            <p className="font-semibold text-[#091C26] truncate" title={item.display_name}>
                              {item.display_name}
                            </p>
                            <p className="text-xs text-[#425864] tabular-nums">
                              {item.token_number} · {item.patient_code}
                            </p>
                            <ConditionBadgeList
                              badges={item.condition_badges}
                              vitals={item.vitals_summary}
                              maxVisible={3}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="px-2.5 py-3.5 align-top text-xs tabular-nums">
                        <p className="font-semibold text-[#091C26]">{formatWaitDuration(item.waiting_minutes)}</p>
                        <p className="text-[#425864]">
                          {new Date(item.arrival_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </p>
                        {item.wait_breached && (
                          <span
                            title={`Target ${item.target_review_minutes ?? 0}m exceeded — re-check vitals`}
                            className="mt-1 inline-flex items-center gap-1 rounded-full bg-amber-100 border border-amber-400 px-1.5 py-0.5 text-[10px] font-semibold text-amber-950 leading-tight"
                          >
                            <AlertTriangle className="h-2.5 w-2.5 text-amber-700 shrink-0" aria-hidden="true" />
                            <span>+{Math.round(item.wait_overdue_minutes || 0)}m</span>
                          </span>
                        )}
                      </td>
                      <td className="px-2.5 py-3.5 align-top">
                        <PriorityBadge
                          level={item.confirmed_priority ?? item.preliminary_priority}
                          isPreliminary={item.confirmed_priority === null}
                          abstained={item.abstained && item.confirmed_priority === null}
                        />
                      </td>
                      <td className="px-2.5 py-3.5 align-top text-xs font-semibold text-[#091C26] break-words">
                        {item.effective_department}
                      </td>
                      <td className="px-2.5 py-3.5 align-top">
                        <QueueStatusBadge status={item.status} />
                      </td>
                      <td className="px-3 py-3.5 align-top" onClick={(e) => e.stopPropagation()}>
                        <div className="flex flex-wrap items-center justify-end gap-1.5">
                          {!isAdmin && item.status !== "under_consultation" && item.status !== "completed" && (
                            <button
                              type="button"
                              onClick={() => onInspectAssessment(item.patient_id)}
                              className="inline-flex items-center gap-1 rounded-full border border-[#D5DFE5] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#091C26] hover:border-[#075E63] whitespace-nowrap"
                            >
                              <Stethoscope className="h-3.5 w-3.5 text-[#075E63] shrink-0" aria-hidden="true" />
                              <span>Assess</span>
                            </button>
                          )}

                          {(item.status === "waiting" || item.status === "referred_emergency") && (
                            <button
                              type="button"
                              onClick={() => handleStatusChange(item.id, "under_consultation", item)}
                              className="inline-flex items-center gap-1 rounded-full bg-[#091C26] text-white px-2.5 py-1.5 text-xs font-semibold hover:bg-[#075E63] whitespace-nowrap"
                            >
                              <Play className="h-3 w-3 shrink-0" aria-hidden="true" />
                              <span>{item.status === "referred_emergency" ? "Urgent Consult" : "Consult"}</span>
                            </button>
                          )}
                          {item.status === "under_consultation" && (
                            <button
                              type="button"
                              onClick={() => handleStatusChange(item.id, "completed")}
                              className="inline-flex items-center gap-1 rounded-full bg-[#075E63] text-white px-2.5 py-1.5 text-xs font-semibold hover:bg-[#091C26] whitespace-nowrap"
                            >
                              <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
                              <span>Complete</span>
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile & Tablet Responsive Cards (No Horizontal Scroll) */}
          <div className="lg:hidden space-y-3">
            {sortedItems.map((item) => (
              <article
                key={item.id}
                className={`rounded-2xl border p-4 space-y-3 bg-white ${
                  item.escalation_triggered || item.requires_immediate_review
                    ? "border-red-300"
                    : "border-[#D5DFE5]"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h4 className="font-semibold text-[#091C26]">{item.display_name}</h4>
                    <p className="text-xs text-[#425864]">
                      {item.token_number} · {item.patient_code}
                    </p>
                  </div>
                  <PriorityBadge
                    level={item.confirmed_priority ?? item.preliminary_priority}
                    isPreliminary={item.confirmed_priority === null}
                    abstained={item.abstained && item.confirmed_priority === null}
                  />
                </div>
                <p className="text-xs text-[#425864]">{item.chief_complaint}</p>
                <ConditionBadgeList badges={item.condition_badges} vitals={item.vitals_summary} maxVisible={3} />
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-[#091C26]">{item.effective_department}</span>
                  <div className="flex items-center gap-1.5">
                    {item.wait_breached && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 border border-amber-400 px-2 py-0.5 text-[10px] font-semibold text-amber-950">
                        <AlertTriangle className="h-3 w-3 text-amber-700" aria-hidden="true" />
                        <span>Overdue +{Math.round(item.wait_overdue_minutes || 0)}m</span>
                      </span>
                    )}
                    <QueueStatusBadge status={item.status} />
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  {!isAdmin && item.status !== "under_consultation" && item.status !== "completed" && (
                    <button
                      type="button"
                      onClick={() => onInspectAssessment(item.patient_id)}
                      className="flex-1 rounded-full border border-[#D5DFE5] bg-white py-2 text-xs font-semibold text-[#091C26] min-h-[42px]"
                    >
                      Assess
                    </button>
                  )}
                  {(item.status === "waiting" || item.status === "referred_emergency") && (
                    <button
                      type="button"
                      onClick={() => handleStatusChange(item.id, "under_consultation", item)}
                      className="flex-1 rounded-full bg-[#075E63] text-white py-2 text-xs font-semibold min-h-[42px]"
                    >
                      Consult
                    </button>
                  )}
                  {item.status === "under_consultation" && (
                    <button
                      type="button"
                      onClick={() => handleStatusChange(item.id, "completed")}
                      className="flex-1 rounded-full bg-[#075E63] text-white py-2 text-xs font-semibold min-h-[42px]"
                    >
                      Complete
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => openDrawer(item.patient_id)}
                    className="flex-1 rounded-full bg-[#091C26] text-white py-2 text-xs font-semibold min-h-[42px]"
                  >
                    Details
                  </button>
                </div>
              </article>
            ))}
          </div>
        </>
      )}
        </>
      )}

      {/* Full-Viewport Portal Drawer (covers entire screen including left sidebar cleanly) */}
      {drawerData &&
        createPortal(
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Patient Clinical Detail Drawer"
            onClick={() => setDrawerData(null)}
            className="fixed inset-0 z-[120] flex justify-end bg-[#091C26]/40 backdrop-blur-sm"
          >
            <div
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-lg h-full overflow-y-auto bg-[#F4F9FB]/98 backdrop-blur-2xl p-6 sm:p-7 space-y-5 border-l border-[#D5DFE5] shadow-2xl"
            >
              <div className="flex items-start justify-between gap-3 border-b border-[#D5DFE5]/70 pb-4">
                <div>
                  <h4 className="font-display text-lg font-bold text-[#091C26]">
                    {drawerData.patient.display_name}
                  </h4>
                  <p className="text-xs text-[#425864]">
                    {drawerData.patient.patient_code} · Age {drawerData.patient.age ?? "N/A"} ·{" "}
                    {drawerData.patient.sex}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerData(null)}
                  aria-label="Close patient drawer"
                  className="rounded-full h-10 w-10 border border-[#D5DFE5] bg-white flex items-center justify-center text-[#091C26] hover:border-[#075E63] shrink-0"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {drawerData.intake_records[0] && (
                <div className="rounded-2xl bg-white border border-[#D5DFE5] shadow-xs p-4 space-y-2 text-xs">
                  <p className="font-semibold text-[#091C26]">Presenting Complaint, Vitals &amp; Conditions</p>
                  <p className="text-[#425864] leading-relaxed">{drawerData.intake_records[0].chief_complaint}</p>
                  <ConditionBadgeList
                    badges={drawerData.condition_badges}
                    vitals={drawerData.vitals_summary}
                    maxVisible={6}
                  />
                </div>
              )}

              <div className="rounded-2xl bg-white border border-[#D5DFE5] shadow-xs p-4 space-y-2 text-xs">
                <p className="font-semibold text-[#091C26]">Clinician Review History</p>
                {drawerData.reviews.length === 0 ? (
                  <p className="text-[#425864]">Awaiting initial clinician review.</p>
                ) : (
                  drawerData.reviews.map((r) => (
                    <div key={r.id} className="border-t border-[#D5DFE5] pt-2 first:border-0 first:pt-0">
                      <p className="font-semibold text-[#091C26]">
                        {r.reviewer_username} · {r.action} → P{r.confirmed_triage_level} ({r.confirmed_department})
                      </p>
                      {r.override_reason && <p className="text-[#425864]">Reason: {r.override_reason}</p>}
                    </div>
                  ))
                )}
              </div>

              <div className="rounded-2xl bg-white border border-[#D5DFE5] shadow-xs p-4 space-y-2 text-xs">
                <p className="font-semibold text-[#091C26] flex items-center gap-1.5">
                  <History className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                  <span>Audit Timeline</span>
                </p>
                {drawerData.history.map((h) => (
                  <div key={h.id} className="border-t border-[#D5DFE5] pt-2 first:border-0 first:pt-0">
                    <p className="font-medium text-[#091C26]">{h.action}</p>
                    <p className="text-[#425864]">{h.details}</p>
                  </div>
                ))}
              </div>

              {!isAdmin &&
                drawerData.queue_entries[0]?.status !== "under_consultation" &&
                drawerData.queue_entries[0]?.status !== "completed" && (
                  <button
                    type="button"
                    onClick={() => {
                      const pid = drawerData.patient.id;
                      setDrawerData(null);
                      onInspectAssessment(pid);
                    }}
                    className="w-full rounded-full bg-[#091C26] text-white py-3 text-sm font-semibold hover:bg-[#075E63] min-h-[44px]"
                  >
                    Open Full Assessment
                  </button>
                )}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
};
