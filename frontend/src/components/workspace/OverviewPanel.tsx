import React from "react";
import { AlertTriangle, ArrowRight, Check, RefreshCw, ShieldAlert } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { formatWaitDuration } from "../../lib/priority";
import { ConditionBadgeList } from "../ConditionBadges";
import { PriorityBadge, QueueStatusBadge } from "../PriorityBadge";
import { CardSkeleton, TableSkeleton } from "../Skeletons";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";
import type { ConditionBadge, VitalsSummary } from "../../types/mednex";

export interface DashboardResponse {
  kpis: {
    total_registered_patients: number;
    patients_waiting: number;
    patients_awaiting_urgent_review: number;
    patients_under_consultation: number;
    completed_consultations: number;
    wait_breached_count?: number;
  };
  department_distribution: Array<{ department: string; count: number }>;
  live_queue_preview: Array<{
    queue_id: number;
    patient_id: number | null;
    token_number: string;
    patient_code: string;
    display_name: string;
    confirmed_priority: number | null;
    preliminary_priority: number | null;
    department: string;
    status: string;
    waiting_minutes: number;
    target_review_minutes?: number | null;
    wait_breached?: boolean;
    wait_overdue_minutes?: number;
    abstained: boolean;
    condition_badges?: ConditionBadge[];
    vitals_summary?: VitalsSummary | null;
  }>;
  emergency_notifications: Array<{
    id: number;
    patient_id: number | null;
    message: string;
  }>;
  recent_activity: Array<{
    id: number;
    actor_username: string;
    action: string;
    details: string;
    created_at: string;
  }>;
}

export const OverviewPanel: React.FC<{
  data: DashboardResponse | null;
  loading: boolean;
  refreshing: boolean;
  onRefresh: () => void;
  onInspectPatient: (patientId: number | null) => void;
  onOpenQueue: (dept?: string) => void;
  onNewPatient: () => void;
}> = ({ data, loading, refreshing, onRefresh, onInspectPatient, onOpenQueue, onNewPatient }) => {
  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();
  const isAdmin = session?.role === "admin";

  const handleAck = async (id: number) => {
    if (!session) {
      notify("warning", "Sign in required", "Sign in to acknowledge urgent clinical alerts.");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.post(`/api/alerts/${id}/acknowledge`, { notes: "Acknowledged from Overview" });
      notify("success", "Alert acknowledged");
      onRefresh();
    } catch (err) {
      notify("error", "Acknowledge failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  if (loading || !data) {
    return (
      <div className="space-y-5">
        <CardSkeleton count={4} />
        <TableSkeleton rows={5} />
      </div>
    );
  }

  const { kpis } = data;
  const maxDeptCount = Math.max(1, ...data.department_distribution.map((d) => d.count));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-xl sm:text-2xl font-bold text-[#091C26]">
            Hospital Operations Overview
          </h3>
          <p className="text-xs sm:text-sm text-[#425864]">
            Live outpatient volume, pending reviews, and active departmental workload.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {!isAdmin && (
            <button
              type="button"
              onClick={onNewPatient}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-4 py-2 text-xs font-semibold hover:bg-[#091C26] min-h-[40px]"
            >
              <span>+ New Patient</span>
            </button>
          )}
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {data.emergency_notifications.length > 0 && (
        <div
          role="alert"
          aria-label="Urgent Clinical Reviews Pending"
          className="rounded-2xl border border-red-300 bg-red-50/95 p-4 space-y-2.5"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-red-950">
            <ShieldAlert className="h-4 w-4 text-red-700 shrink-0" aria-hidden="true" />
            <span>Urgent Clinical Reviews Pending ({data.emergency_notifications.length})</span>
          </div>
          <div className="space-y-2">
            {data.emergency_notifications.map((n) => (
              <div
                key={n.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-xl bg-white border border-red-200 px-3.5 py-2.5"
              >
                <p className="text-xs font-medium text-[#091C26] flex items-center gap-2">
                  <AlertTriangle className="h-3.5 w-3.5 text-red-700 shrink-0" aria-hidden="true" />
                  <span>{n.message}</span>
                </p>
                <div className="flex items-center gap-2 shrink-0">
                  {!isAdmin && (
                    <button
                      type="button"
                      onClick={() => onInspectPatient(n.patient_id)}
                      className="rounded-full border border-[#D5DFE5] bg-white px-3 py-1.5 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[34px]"
                    >
                      Inspect
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleAck(n.id)}
                    className="inline-flex items-center gap-1 rounded-full bg-red-700 text-white px-3 py-1.5 text-xs font-semibold hover:bg-red-800 min-h-[34px]"
                  >
                    <Check className="h-3 w-3" aria-hidden="true" />
                    <span>Acknowledge</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 5 Live Clinical KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
          <p className="text-xs font-medium text-[#425864]">Patients Waiting</p>
          <p className="font-display text-2xl font-bold text-[#075E63] mt-1 tabular-nums">{kpis.patients_waiting}</p>
        </div>
        <div
          className={`rounded-2xl border p-4 ${
            kpis.patients_awaiting_urgent_review > 0
              ? "bg-red-50/90 border-red-300"
              : "bg-white border-[#D5DFE5]"
          }`}
        >
          <p className="text-xs font-medium text-[#425864]">Urgent Reviews</p>
          <p
            className={`font-display text-2xl font-bold mt-1 tabular-nums ${
              kpis.patients_awaiting_urgent_review > 0 ? "text-red-900" : "text-[#091C26]"
            }`}
          >
            {kpis.patients_awaiting_urgent_review}
          </p>
        </div>
        <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
          <p className="text-xs font-medium text-[#425864]">Under Consultation</p>
          <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
            {kpis.patients_under_consultation}
          </p>
        </div>
        <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
          <p className="text-xs font-medium text-[#425864]">Completed Today</p>
          <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
            {kpis.completed_consultations}
          </p>
        </div>
        <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4 col-span-2 sm:col-span-1">
          <p className="text-xs font-medium text-[#425864]">Total Registered</p>
          <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
            {kpis.total_registered_patients}
          </p>
        </div>
      </div>

      {/* Live Queue Snapshot + Department Load */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-8 rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#D5DFE5] flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-semibold text-[#091C26]">Priority OPD Queue</h4>
              {(kpis.wait_breached_count || 0) > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 border border-amber-400 px-2 py-0.5 text-[11px] font-semibold text-amber-950 tabular-nums">
                  <AlertTriangle className="h-3 w-3 text-amber-700 shrink-0" aria-hidden="true" />
                  <span>{kpis.wait_breached_count} overdue</span>
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => onOpenQueue()}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#075E63] hover:text-[#091C26]"
            >
              <span>Full Queue</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
          {data.live_queue_preview.length === 0 ? (
            <div className="p-8 text-center space-y-3">
              <p className="text-sm text-[#425864]">No active patients currently in queue.</p>
              {!isAdmin && (
                <button
                  type="button"
                  onClick={onNewPatient}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold hover:bg-[#075E63]"
                >
                  <span>Register First Patient</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-white/60 text-xs font-semibold text-[#425864] border-b border-white/75">
                  <tr>
                    <th className="px-4 py-3">Patient</th>
                    <th className="px-4 py-3">Priority</th>
                    <th className="px-4 py-3">Department</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Wait</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D5DFE5]/60">
                  {data.live_queue_preview.slice(0, 7).map((item) => (
                    <tr
                      key={item.queue_id}
                      onClick={() => onInspectPatient(item.patient_id)}
                      className="hover:bg-white/70 cursor-pointer transition-colors"
                    >
                      <td className="px-4 py-3">
                        <p className="font-semibold text-[#091C26]">{item.display_name}</p>
                        <p className="text-xs text-[#425864] tabular-nums">
                          {item.token_number} · {item.patient_code}
                        </p>
                        <ConditionBadgeList badges={item.condition_badges} vitals={item.vitals_summary} maxVisible={2} />
                      </td>
                      <td className="px-4 py-3">
                        <PriorityBadge
                          level={item.confirmed_priority ?? item.preliminary_priority}
                          isPreliminary={item.confirmed_priority === null}
                          abstained={item.abstained && item.confirmed_priority === null}
                        />
                      </td>
                      <td className="px-4 py-3 text-xs font-medium text-[#091C26]">{item.department}</td>
                      <td className="px-4 py-3">
                        <QueueStatusBadge status={item.status} />
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold tabular-nums text-[#425864]">
                        <div>{formatWaitDuration(item.waiting_minutes)}</div>
                        {item.wait_breached && (
                          <span className="mt-0.5 inline-flex items-center gap-0.5 rounded-full bg-amber-100 border border-amber-400 px-1.5 py-0.5 text-[10px] font-semibold text-amber-950">
                            <AlertTriangle className="h-2.5 w-2.5 text-amber-700 shrink-0" aria-hidden="true" />
                            <span>+{Math.round(item.wait_overdue_minutes || 0)}m</span>
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="lg:col-span-4 rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h4 className="text-sm font-semibold text-[#091C26]">Department Load</h4>
            <span className="text-xs text-[#425864]">Active cases</span>
          </div>
          <div className="space-y-3">
            {data.department_distribution.map((d) => {
              const pct = Math.round((d.count / maxDeptCount) * 100);
              return (
                <button
                  key={d.department}
                  type="button"
                  onClick={() => onOpenQueue(d.department)}
                  className="w-full text-left space-y-1 group"
                >
                  <div className="flex justify-between text-xs">
                    <span className="font-medium text-[#091C26] group-hover:text-[#075E63]">{d.department}</span>
                    <span className="font-semibold tabular-nums text-[#425864]">{d.count}</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-[#D5DFE5]/70 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#075E63] transition-all duration-300"
                      style={{ width: `${Math.max(4, pct)}%` }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
