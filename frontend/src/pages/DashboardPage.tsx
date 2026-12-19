import React, { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../components/AuthContext";
import { OverviewPanel, type DashboardResponse } from "../components/workspace/OverviewPanel";

const HospitalInteriorCanvas = lazy(() =>
  import("../components/webgl/HospitalInteriorCanvas").then((m) => ({
    default: m.HospitalInteriorCanvas,
  }))
);

export const DashboardPage: React.FC = () => {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const navigate = useNavigate();
  const { session } = useAuth();

  const fetchOverview = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true);
    try {
      const res = await api.get<DashboardResponse>("/api/dashboard");
      setData(res);
    } catch {
      // Handled gracefully
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchOverview(false);
    const id = setInterval(() => fetchOverview(false), 18000);
    return () => clearInterval(id);
  }, [fetchOverview]);

  return (
    <div className="space-y-6">
      {/* Live Interactive Inside-Hospital Atrium WebGL Monitor Banner */}
      <section
        aria-label="Live Hospital Interior Overview"
        className="relative h-48 sm:h-56 rounded-[28px] overflow-hidden border border-[#D5DFE5] shadow-sm"
      >
        <div className="w-full h-full glass-atmosphere-bg">
          <Suspense fallback={null}>
            <HospitalInteriorCanvas mode="workspace-overview" />
          </Suspense>
        </div>

        <div className="absolute inset-0 bg-gradient-to-r from-[#F8FAFC]/88 via-[#F8FAFC]/55 to-transparent flex items-center justify-between px-6 sm:px-8">
          <div className="max-w-lg space-y-1">
            <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">
              Hospital Operations
            </h1>
          </div>

          <button
            type="button"
            onClick={() => navigate("/workspace/departments")}
            className="hidden sm:inline-flex items-center gap-2 rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#075E63] transition-colors min-h-[42px]"
          >
            <span>Explore Wing Corridors</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </section>

      <div className="liquid-glass-solid rounded-[28px] p-5 sm:p-7">
        <OverviewPanel
          data={data}
          loading={loading}
          refreshing={refreshing}
          onRefresh={() => fetchOverview(true)}
          onInspectPatient={(pid) => {
            if (session?.role === "admin") {
              navigate("/workspace/queue");
              return;
            }
            navigate(pid !== null && !Number.isNaN(Number(pid)) ? `/workspace/triage/${pid}` : "/workspace/triage");
          }}
          onOpenQueue={(dept) =>
            navigate(dept ? `/workspace/queue?department=${encodeURIComponent(dept)}` : "/workspace/queue")
          }
          onNewPatient={() => navigate("/workspace/register")}
        />
      </div>
    </div>
  );
};
