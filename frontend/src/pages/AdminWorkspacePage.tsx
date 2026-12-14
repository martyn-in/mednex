import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BarChart3, Building2, Settings, Users } from "lucide-react";
import { api } from "../lib/api";
import { OverviewPanel, type DashboardResponse } from "../components/workspace/OverviewPanel";
import { useToast } from "../components/ToastProvider";

export const AdminWorkspacePage: React.FC = () => {
  const navigate = useNavigate();
  const { notify } = useToast();

  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const res = await api.get<DashboardResponse>("/api/dashboard");
      setData(res);
    } catch {
      notify("error", "Unable to load hospital overview");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold text-[#075E63] uppercase tracking-wider">Hospital Administration Console</p>
        <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Hospital Operations Overview</h1>
        <p className="text-xs sm:text-sm text-[#425864] mt-0.5">
          Operational visibility across hospital queues, staff permissions, departments, AI evaluation benchmarks, and compliance audits. Clinical triage remains restricted to licensed nurses &amp; doctors.
        </p>
      </div>

      {/* Admin Quick Modules */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <button
          type="button"
          onClick={() => navigate("/workspace/staff")}
          className="text-left liquid-glass rounded-2xl p-4 hover:bg-white/85 transition-colors space-y-1.5"
        >
          <Users className="h-5 w-5 text-[#075E63]" aria-hidden="true" />
          <p className="font-display text-sm font-bold text-[#091C26]">Staff &amp; Roles</p>
          <p className="text-xs text-[#425864]">Manage staff accounts, doctor departments &amp; password resets.</p>
        </button>

        <button
          type="button"
          onClick={() => navigate("/workspace/departments")}
          className="text-left liquid-glass rounded-2xl p-4 hover:bg-white/85 transition-colors space-y-1.5"
        >
          <Building2 className="h-5 w-5 text-[#075E63]" aria-hidden="true" />
          <p className="font-display text-sm font-bold text-[#091C26]">Departments</p>
          <p className="text-xs text-[#425864]">Configure OPD units, doctor rosters &amp; consult throughput.</p>
        </button>

        <button
          type="button"
          onClick={() => navigate("/workspace/analytics")}
          className="text-left liquid-glass rounded-2xl p-4 hover:bg-white/85 transition-colors space-y-1.5"
        >
          <BarChart3 className="h-5 w-5 text-[#075E63]" aria-hidden="true" />
          <p className="font-display text-sm font-bold text-[#091C26]">Analytics &amp; AI Eval</p>
          <p className="text-xs text-[#425864]">Inspect emergency recall, 20x cost matrix &amp; FCFS simulation.</p>
        </button>

        <button
          type="button"
          onClick={() => navigate("/workspace/settings")}
          className="text-left liquid-glass rounded-2xl p-4 hover:bg-white/85 transition-colors space-y-1.5"
        >
          <Settings className="h-5 w-5 text-[#075E63]" aria-hidden="true" />
          <p className="font-display text-sm font-bold text-[#091C26]">Audit &amp; System</p>
          <p className="text-xs text-[#425864]">Review clinical audit logs, escalation records &amp; rubrics.</p>
        </button>
      </div>

      <OverviewPanel
        data={data}
        loading={loading}
        refreshing={refreshing}
        onRefresh={load}
        onInspectPatient={() => navigate("/workspace/settings")}
        onOpenQueue={() => navigate("/workspace/analytics")}
        onNewPatient={() => navigate("/workspace/departments")}
      />
    </div>
  );
};
