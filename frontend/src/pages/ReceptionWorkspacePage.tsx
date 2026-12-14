import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, Clock, RefreshCw, Search, Ticket, UserPlus } from "lucide-react";
import { api } from "../lib/api";
import { formatWaitDuration } from "../lib/priority";
import { PriorityBadge, QueueStatusBadge } from "../components/PriorityBadge";
import { TableSkeleton } from "../components/Skeletons";
import { useToast } from "../components/ToastProvider";
import type { DepartmentItem, QueueItem } from "../types/mednex";

export const ReceptionWorkspacePage: React.FC = () => {
  const navigate = useNavigate();
  const { notify } = useToast();

  const [queueItems, setQueueItems] = useState<QueueItem[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    try {
      const [qRes, dRes] = await Promise.all([
        api.get<{ items: QueueItem[] }>("/api/queue"),
        api.get<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setQueueItems(qRes.items || []);
      setDepartments(dRes.items || []);
    } catch {
      notify("error", "Unable to load Reception Desk board");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const filtered = useMemo(() => {
    const s = search.trim().toLowerCase();
    if (!s) return queueItems;
    return queueItems.filter(
      (q) =>
        q.token_number.toLowerCase().includes(s) ||
        q.patient_code.toLowerCase().includes(s) ||
        q.display_name.toLowerCase().includes(s) ||
        q.effective_department.toLowerCase().includes(s)
    );
  }, [queueItems, search]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold text-[#075E63] uppercase tracking-wider">Front Desk &amp; Token Operations</p>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Reception Staff Desk</h1>
          <p className="text-xs sm:text-sm text-[#425864] mt-0.5">
            Register walk-in patients, issue OPD queue tokens for triage nurse intake, search patient status, and coordinate department counters.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/workspace/register")}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#075E63] min-h-[42px]"
          >
            <UserPlus className="h-4 w-4" aria-hidden="true" />
            <span>Register Patient &amp; Issue Token</span>
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2.5 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[42px]"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Department Counter Coordination */}
      <section className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {departments.map((d) => (
          <div key={d.id} className="liquid-glass rounded-2xl p-4 space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-bold text-[#075E63]">{d.code}</span>
              <Building2 className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
            </div>
            <p className="font-display text-sm font-bold text-[#091C26] truncate">{d.name}</p>
            <p className="text-xs text-[#425864] tabular-nums">
              Active queue: <strong>{d.queue_stats.active_total}</strong> · Doctors: {d.active_doctors}
            </p>
            <p className="text-[11px] text-[#075E63] font-medium inline-flex items-center gap-1">
              <Clock className="h-3 w-3" aria-hidden="true" />
              Est. clearance ~{d.queue_stats.estimated_clearance_minutes}m
            </p>
          </div>
        ))}
      </section>

      {/* Patient Search & Token Status Board */}
      <section className="liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Ticket className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
            <h2 className="font-display text-base font-bold text-[#091C26]">Live Token &amp; Registration Board</h2>
          </div>

          <div className="relative w-full sm:w-80">
            <Search className="h-4 w-4 text-[#425864] absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search token, patient ID, name, or dept"
              className="w-full rounded-full border border-[#D5DFE5] bg-white pl-10 pr-4 py-2 text-xs min-h-[40px]"
            />
          </div>
        </div>

        {loading ? (
          <TableSkeleton rows={5} />
        ) : filtered.length === 0 ? (
          <p className="text-xs text-[#425864] py-4">No matching patient tokens found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#D5DFE5] text-[11px] uppercase tracking-wider text-[#425864]">
                  <th className="py-3 pr-3">Token</th>
                  <th className="py-3 px-3">Patient</th>
                  <th className="py-3 px-3">Department Desk</th>
                  <th className="py-3 px-3">Confirmed Priority</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 pl-3 text-right">Elapsed Wait</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D5DFE5]/70">
                {filtered.map((q) => (
                  <tr key={q.id} className="hover:bg-white/60">
                    <td className="py-3 pr-3 font-mono font-bold text-[#075E63]">{q.token_number}</td>
                    <td className="py-3 px-3">
                      <p className="font-semibold text-[#091C26]">{q.display_name}</p>
                      <p className="text-[11px] text-[#425864] font-mono">{q.patient_code}</p>
                    </td>
                    <td className="py-3 px-3 font-medium text-[#091C26]">{q.effective_department}</td>
                    <td className="py-3 px-3">
                      {q.confirmed_priority ? (
                        <PriorityBadge level={q.confirmed_priority} />
                      ) : (
                        <span className="text-[11px] text-[#425864]">Pending Clinician Review</span>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      <QueueStatusBadge status={q.status} />
                    </td>
                    <td className="py-3 pl-3 text-right tabular-nums text-[#425864]">
                      {formatWaitDuration(q.waiting_minutes)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
