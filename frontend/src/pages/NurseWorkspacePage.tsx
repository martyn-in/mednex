import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, RefreshCw, ShieldAlert, Stethoscope, UserPlus } from "lucide-react";
import { api } from "../lib/api";
import { formatWaitDuration } from "../lib/priority";
import { PriorityBadge, QueueStatusBadge } from "../components/PriorityBadge";
import { OverviewPanel, type DashboardResponse } from "../components/workspace/OverviewPanel";
import { useToast } from "../components/ToastProvider";
import type { QueueItem } from "../types/mednex";

export const NurseWorkspacePage: React.FC = () => {
  const navigate = useNavigate();
  const { notify } = useToast();

  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [queueItems, setQueueItems] = useState<QueueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadAll = useCallback(async () => {
    setRefreshing(true);
    try {
      const [d, q] = await Promise.all([
        api.get<DashboardResponse>("/api/dashboard"),
        api.get<{ items: QueueItem[] }>("/api/queue"),
      ]);
      setDashboard(d);
      setQueueItems(q.items || []);
    } catch {
      notify("error", "Unable to load Triage Nurse desk");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [notify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const awaitingTriage = queueItems.filter((q) => q.status === "awaiting_triage");
  const awaitingReview = queueItems.filter((q) => q.status === "awaiting_review");

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold text-[#075E63] uppercase tracking-wider">HC-01 Primary Clinical Workspace</p>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Triage Nurse Desk</h1>
          <p className="text-xs sm:text-sm text-[#425864] mt-0.5">
            Capture vitals for newly registered patients, review AI triage suggestions &amp; red flags, confirm priority, and allocate departments.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/workspace/register")}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
          >
            <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Register &amp; Assess</span>
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Handoff from Reception: Patients with Tokens Awaiting Clinical Triage */}
      <section className="liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-base font-bold text-[#091C26]">
              Reception Handoff — Awaiting Vitals &amp; AI Triage ({awaitingTriage.length})
            </h2>
            <p className="text-xs text-[#425864]">
              Patients registered at Front Desk who require clinical vitals entry and preliminary triage assessment.
            </p>
          </div>
        </div>

        {awaitingTriage.length === 0 ? (
          <p className="text-xs text-[#425864] rounded-2xl bg-white/70 border border-white px-4 py-3">
            No pending Reception tokens waiting for initial triage intake.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {awaitingTriage.map((item) => (
              <div
                key={item.id}
                className="rounded-2xl bg-white/85 border border-white p-4 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-[#075E63]">{item.token_number}</span>
                    <QueueStatusBadge status={item.status} />
                  </div>
                  <p className="text-sm font-bold text-[#091C26] mt-1 truncate">{item.display_name}</p>
                  <p className="text-xs text-[#425864] truncate">
                    {item.patient_code} · Waiting {formatWaitDuration(item.waiting_minutes)}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => navigate(`/workspace/register?patientId=${item.patient_id}`)}
                  className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-4 py-2 text-xs font-semibold hover:bg-[#091C26] min-h-[40px]"
                >
                  <Stethoscope className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Capture Vitals</span>
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Assessments Awaiting Nurse Clinical Confirmation */}
      <section className="liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-base font-bold text-[#091C26]">
              Pending Nurse Confirmation ({awaitingReview.length})
            </h2>
            <p className="text-xs text-[#425864]">
              Preliminary AI triage suggestions and Clinical Safety Engine escalations requiring clinician confirmation before entering department queues.
            </p>
          </div>
        </div>

        {awaitingReview.length === 0 ? (
          <p className="text-xs text-[#425864] rounded-2xl bg-white/70 border border-white px-4 py-3">
            All assessed patients have been reviewed and confirmed.
          </p>
        ) : (
          <div className="space-y-2.5">
            {awaitingReview.map((item) => (
              <div
                key={item.id}
                className="rounded-2xl bg-white/85 border border-white p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-[#091C26]">{item.token_number}</span>
                    <PriorityBadge
                      level={item.preliminary_priority}
                      isPreliminary
                      abstained={item.abstained}
                    />
                    {item.escalation_triggered && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-red-50 border border-red-300 px-2.5 py-0.5 text-[11px] font-semibold text-red-900">
                        <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                        <span>Safety Rule Triggered</span>
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-bold text-[#091C26]">{item.display_name}</p>
                  <p className="text-xs text-[#425864] line-clamp-1">{item.chief_complaint}</p>
                  <p className="text-[11px] text-[#075E63] font-medium">
                    Suggested Dept: {item.recommended_department} · Wait {formatWaitDuration(item.waiting_minutes)}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => navigate(`/workspace/triage/${item.patient_id}`)}
                  className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
                >
                  <span>Review &amp; Confirm</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <OverviewPanel
        data={dashboard}
        loading={loading}
        refreshing={refreshing}
        onRefresh={loadAll}
        onInspectPatient={(id) => navigate(`/workspace/triage/${id}`)}
        onOpenQueue={(dept) => navigate(`/workspace/queue${dept ? `?dept=${encodeURIComponent(dept)}` : ""}`)}
        onNewPatient={() => navigate("/workspace/register")}
      />
    </div>
  );
};
