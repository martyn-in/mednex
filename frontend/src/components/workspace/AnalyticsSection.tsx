import React, { useCallback, useEffect, useState } from "react";
import { Play, ShieldAlert, Trash2, Upload } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError } from "../../lib/api";
import { CardSkeleton, TableSkeleton } from "../Skeletons";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";

interface EvalMetrics {
  sample_count?: number;
  triage_accuracy?: number;
  emergency_recall?: number;
  emergency_false_negatives?: number;
  emergency_true_count?: number;
  department_accuracy?: number;
  red_flag_micro_f1?: number;
  normalised_safety_score?: number;
  primary_score?: number;
  weighted_undertriage_error?: number;
  abstention_rate?: number;
  confusion_matrix?: { labels: number[]; matrix: number[][] };
}

interface EvalReport {
  evaluation_status: string;
  evaluation_scope: string;
  is_official_evaluation: boolean;
  evaluated_at: string;
  model_version: string;
  dataset_source: string;
  selected_triage_algorithm?: string;
  mean_assessment_latency_ms?: number;
  p95_assessment_latency_ms?: number;
  candidate_comparison_holdout?: Record<
    string,
    {
      primary_score: number;
      emergency_recall: number;
      normalised_safety_score: number;
      department_accuracy: number;
      red_flag_micro_f1: number;
    }
  >;
  metrics: EvalMetrics;
}

interface AnalyticsResponse {
  operational_metrics: {
    total_assessments: number;
    rule_escalations: number;
    model_abstentions: number;
    avg_assessment_latency_ms: number;
    average_waiting_time_minutes: number;
  };
  priority_queue_distribution: Array<{ priority: string; count: number; avg_wait_min: number }>;
  evaluation: {
    evaluation_status: "not_evaluated" | "evaluated";
    official_evaluation_status: "not_evaluated" | "evaluated";
    benchmark_evaluation_status: "not_evaluated" | "evaluated";
    active_evaluation?: EvalReport;
  };
}

interface SimulationSummary {
  average_wait_min: number;
  median_wait_min: number;
  emergency_avg_wait_min: number;
  critical_p1_avg_wait_min: number;
  by_priority: Record<string, { avg_wait_min: number }>;
}

interface SimulationResponse {
  simulation_notice: string;
  fcfs: SimulationSummary;
  mednex_priority: SimulationSummary;
  estimated_improvement: {
    emergency_wait_reduction_pct: number;
    emergency_minutes_saved_avg: number;
  };
}

export const AnalyticsSection: React.FC = () => {
  const [tab, setTab] = useState<"evaluation" | "simulation">("evaluation");
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningEval, setRunningEval] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [importJson, setImportJson] = useState("");

  const [numPatients, setNumPatients] = useState(140);
  const [arrivalRate, setArrivalRate] = useState(28);
  const [simData, setSimData] = useState<SimulationResponse | null>(null);
  const [runningSim, setRunningSim] = useState(false);

  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();

  const fetchAnalytics = useCallback(async () => {
    try {
      const res = await api.get<AnalyticsResponse>("/api/analytics");
      setData(res);
    } catch {
      notify("error", "Unable to load analytics");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  const runSim = useCallback(async () => {
    setRunningSim(true);
    try {
      const res = await api.post<SimulationResponse>("/api/simulation", {
        num_patients: numPatients,
        arrival_rate_per_hour: arrivalRate,
        use_official_arrival_log: true,
        doctors_multiplier: 1.0,
        seed: 42,
      });
      setSimData(res);
    } catch {
      notify("error", "Simulation failed");
    } finally {
      setRunningSim(false);
    }
  }, [numPatients, arrivalRate, notify]);

  useEffect(() => {
    fetchAnalytics();
  }, [fetchAnalytics]);

  const handleRunEval = async () => {
    if (!session) {
      notify("warning", "Sign in required");
      setAuthModalOpen(true);
      return;
    }
    setRunningEval(true);
    try {
      const res = await api.post<EvalReport>("/api/evaluation/run");
      notify(
        "success",
        "Evaluation complete",
        `Emergency Recall: ${((res.metrics.emergency_recall || 0) * 100).toFixed(1)}%`
      );
      fetchAnalytics();
    } catch (err) {
      notify("error", "Evaluation failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setRunningEval(false);
    }
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) {
      notify("warning", "Sign in required");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.post("/api/evaluation/import", JSON.parse(importJson));
      notify("success", "Official evaluation imported");
      setImportOpen(false);
      setImportJson("");
      fetchAnalytics();
    } catch (err) {
      notify("error", "Import failed", err instanceof ApiError ? err.message : "Invalid JSON.");
    }
  };

  const handleClear = async () => {
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.delete("/api/evaluation");
      notify("info", "Cleared evaluation history");
      fetchAnalytics();
    } catch (err) {
      notify("error", "Clear failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  if (loading || !data) {
    return (
      <div className="liquid-glass-solid rounded-[32px] p-6 sm:p-10 space-y-5">
        <CardSkeleton count={4} />
        <TableSkeleton rows={4} />
      </div>
    );
  }

  const activeEval = data.evaluation.active_evaluation;
  const cm = activeEval?.metrics.confusion_matrix;

  const simComparison = simData
    ? ["P1", "P2", "P3", "P4", "P5"].map((lvl) => ({
        priority: lvl,
        FCFS: simData.fcfs.by_priority[lvl]?.avg_wait_min || 0,
        MedNex: simData.mednex_priority.by_priority[lvl]?.avg_wait_min || 0,
      }))
    : [];

  return (
    <div className="liquid-glass-solid rounded-[32px] p-6 sm:p-10 space-y-7">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-[#D5DFE5]/50 pb-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[#075E63]">
            Performance & Simulation
          </p>
          <h2 className="display-section text-[#091C26] mt-1">
            Clinical Safety Telemetry & Queue Insights
          </h2>
        </div>

        <div role="tablist" className="inline-flex rounded-full bg-[#D5DFE5]/70 p-1 self-start">
          <button
            role="tab"
            type="button"
            aria-selected={tab === "evaluation"}
            onClick={() => setTab("evaluation")}
            className={`rounded-full px-4 py-2 text-xs font-semibold min-h-[40px] ${
              tab === "evaluation" ? "bg-[#091C26] text-white" : "text-[#425864]"
            }`}
          >
            Model Evaluation
          </button>
          <button
            role="tab"
            type="button"
            aria-selected={tab === "simulation"}
            onClick={() => setTab("simulation")}
            className={`rounded-full px-4 py-2 text-xs font-semibold min-h-[40px] ${
              tab === "simulation" ? "bg-[#091C26] text-white" : "text-[#425864]"
            }`}
          >
            Waiting-Time Simulation
          </button>
        </div>
      </div>

      {tab === "evaluation" ? (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={runningEval}
              onClick={handleRunEval}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#091C26] min-h-[42px]"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{runningEval ? "Evaluating..." : "Run Held-Out Evaluation"}</span>
            </button>
            <button
              type="button"
              onClick={() => setImportOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white text-[#091C26] px-4 py-2 text-xs font-semibold hover:border-[#075E63] min-h-[42px]"
            >
              <Upload className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
              <span>Import Official Test Results</span>
            </button>
            {activeEval && (
              <button
                type="button"
                onClick={handleClear}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white text-[#425864] px-4 py-2 text-xs font-semibold hover:text-red-800 min-h-[42px]"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Clear</span>
              </button>
            )}
          </div>

          {importOpen && (
            <form onSubmit={handleImport} className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-3">
              <label htmlFor="ws-official-eval-json" className="block text-xs font-semibold text-[#091C26]">
                Paste Official Evaluation JSON
              </label>
              <textarea
                id="ws-official-eval-json"
                rows={4}
                required
                value={importJson}
                onChange={(e) => setImportJson(e.target.value)}
                placeholder='{"dataset_source": "HC-01 Official Test Set", "metrics": {"emergency_recall": ...}}'
                className="w-full rounded-xl border border-[#D5DFE5] p-3 text-xs font-mono"
              />
              <button
                type="submit"
                className="rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold min-h-[40px]"
              >
                Save Official Evaluation
              </button>
            </form>
          )}

          {!activeEval ? (
            <div className="rounded-2xl border border-amber-300 bg-amber-50/90 p-6 flex items-start gap-3">
              <ShieldAlert className="h-5 w-5 text-amber-800 shrink-0 mt-0.5" aria-hidden="true" />
              <div className="space-y-1">
                <p className="text-sm font-semibold text-amber-950">Awaiting Evaluation</p>
                <p className="text-xs text-amber-900">
                  No held-out or official evaluation report has been recorded yet. Run the synthetic held-out benchmark or
                  import verified official test metrics above — metrics are never fabricated.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">Emergency Recall</p>
                  <p className="font-display text-2xl font-bold text-[#075E63] mt-1 tabular-nums">
                    {activeEval.metrics.emergency_recall !== undefined
                      ? `${(activeEval.metrics.emergency_recall * 100).toFixed(1)}%`
                      : "N/A"}
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">
                    {activeEval.metrics.primary_score !== undefined ? "H1 Primary Score" : "Under-Triage Error (20x)"}
                  </p>
                  <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
                    {activeEval.metrics.primary_score !== undefined
                      ? activeEval.metrics.primary_score.toFixed(4)
                      : activeEval.metrics.weighted_undertriage_error ?? "N/A"}
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">Department Accuracy</p>
                  <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
                    {activeEval.metrics.department_accuracy !== undefined
                      ? `${(activeEval.metrics.department_accuracy * 100).toFixed(1)}%`
                      : "N/A"}
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">Abstention Rate</p>
                  <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
                    {activeEval.metrics.abstention_rate !== undefined
                      ? `${(activeEval.metrics.abstention_rate * 100).toFixed(1)}%`
                      : "N/A"}
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4 col-span-2 lg:col-span-1">
                  <p className="text-xs font-medium text-[#425864]">Red-Flag Micro-F1</p>
                  <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
                    {activeEval.metrics.red_flag_micro_f1 !== undefined
                      ? `${(activeEval.metrics.red_flag_micro_f1 * 100).toFixed(1)}%`
                      : `${activeEval.mean_assessment_latency_ms ?? data.operational_metrics.avg_assessment_latency_ms} ms`}
                  </p>
                </div>
              </div>

              {activeEval.candidate_comparison_holdout && (
                <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-[#091C26]">
                      Held-Out Official Model Benchmark ({activeEval.model_version})
                    </h3>
                    <span className="text-xs text-[#425864]">
                      {activeEval.dataset_source}
                      {activeEval.metrics.normalised_safety_score !== undefined &&
                        ` · Safety Score ${activeEval.metrics.normalised_safety_score.toFixed(4)}`}
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs border-collapse tabular-nums">
                      <thead>
                        <tr className="text-[#425864] border-b border-[#D5DFE5]">
                          <th className="py-2 pr-3 font-semibold">Architecture</th>
                          <th className="py-2 px-3 font-semibold">Primary Score</th>
                          <th className="py-2 px-3 font-semibold">Emergency Recall</th>
                          <th className="py-2 px-3 font-semibold">Safety Score</th>
                          <th className="py-2 px-3 font-semibold">Dept Accuracy</th>
                          <th className="py-2 pl-3 font-semibold">Red-Flag F1</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(activeEval.candidate_comparison_holdout).map(([name, sc]) => {
                          const isSelected = name.includes("ensemble");
                          return (
                            <tr
                              key={name}
                              className={`border-b border-[#D5DFE5]/60 last:border-0 ${
                                isSelected ? "bg-[#EAF6FA]/80 font-semibold text-[#091C26]" : "text-[#425864]"
                              }`}
                            >
                              <td className="py-2 pr-3">{name.replace(/_/g, " ")}</td>
                              <td className="py-2 px-3 text-[#075E63]">{sc.primary_score.toFixed(4)}</td>
                              <td className="py-2 px-3">{(sc.emergency_recall * 100).toFixed(1)}%</td>
                              <td className="py-2 px-3">{sc.normalised_safety_score.toFixed(4)}</td>
                              <td className="py-2 px-3">{(sc.department_accuracy * 100).toFixed(1)}%</td>
                              <td className="py-2 pl-3">{(sc.red_flag_micro_f1 * 100).toFixed(1)}%</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {cm && Array.isArray(cm.labels) && Array.isArray(cm.matrix) && (
                  <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-3">
                    <h3 className="text-sm font-semibold text-[#091C26]">Triage Confusion Matrix</h3>
                    <div className="overflow-x-auto">
                      <table className="w-full text-center text-xs border-collapse tabular-nums">
                        <thead>
                          <tr>
                            <th className="p-2 text-left text-[#425864] border-b border-[#D5DFE5]">True \ Pred</th>
                            {cm.labels.map((l) => (
                              <th key={l} className="p-2 text-[#425864] border-b border-[#D5DFE5]">
                                P{l}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {cm.matrix.map((row, i) => (
                            <tr key={i} className="border-b border-[#D5DFE5] last:border-0">
                              <th className="p-2 text-left font-semibold text-[#091C26]">P{cm.labels[i]}</th>
                              {row.map((cell, j) => (
                                <td
                                  key={j}
                                  className={`p-2 font-medium ${
                                    i === j ? "bg-[#EAF6FA] text-[#075E63] font-semibold" : "text-[#425864]"
                                  }`}
                                >
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-3">
                  <h3 className="text-sm font-semibold text-[#091C26]">Live OPD Queue Priority Mix</h3>
                  <div className="h-56 w-full" aria-hidden="true">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.priority_queue_distribution}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#D5DFE5" />
                        <XAxis dataKey="priority" fontSize={12} stroke="#425864" />
                        <YAxis fontSize={12} stroke="#425864" />
                        <Tooltip />
                        <Bar dataKey="count" name="Patients" fill="#075E63" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <p className="text-xs text-[#425864]">
                    Distribution:{" "}
                    {data.priority_queue_distribution.map((p) => `${p.priority}: ${p.count}`).join(" · ")}.
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
            <div>
              <label htmlFor="ws-sim-patients" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Patient Arrivals ({numPatients})
              </label>
              <input
                id="ws-sim-patients"
                type="range"
                min={50}
                max={350}
                step={10}
                value={numPatients}
                onChange={(e) => setNumPatients(Number(e.target.value))}
                className="w-full accent-[#075E63]"
              />
            </div>
            <div>
              <label htmlFor="ws-sim-rate" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                Arrivals / Hour ({arrivalRate})
              </label>
              <input
                id="ws-sim-rate"
                type="range"
                min={10}
                max={60}
                step={2}
                value={arrivalRate}
                onChange={(e) => setArrivalRate(Number(e.target.value))}
                className="w-full accent-[#075E63]"
              />
            </div>
            <button
              type="button"
              disabled={runningSim}
              onClick={runSim}
              className="rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#075E63] min-h-[44px]"
            >
              {runningSim ? "Simulating..." : "Run Queue Simulation"}
            </button>
          </div>

          {simData && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">FCFS Emergency Wait</p>
                  <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
                    {simData.fcfs.emergency_avg_wait_min}m
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">MedNex Emergency Wait</p>
                  <p className="font-display text-2xl font-bold text-[#075E63] mt-1 tabular-nums">
                    {simData.mednex_priority.emergency_avg_wait_min}m
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">Emergency Wait Drop</p>
                  <p className="font-display text-2xl font-bold text-[#075E63] mt-1 tabular-nums">
                    {simData.estimated_improvement.emergency_wait_reduction_pct}%
                  </p>
                </div>
                <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 shadow-xs p-4">
                  <p className="text-xs font-medium text-[#425864]">Critical Minutes Saved</p>
                  <p className="font-display text-2xl font-bold text-[#091C26] mt-1 tabular-nums">
                    {simData.estimated_improvement.emergency_minutes_saved_avg}m
                  </p>
                </div>
              </div>

              <div className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-3">
                <h3 className="text-sm font-semibold text-[#091C26]">
                  Simulated Wait Time by Priority: First-Come First-Served vs MedNex
                </h3>
                <div className="h-64 w-full" aria-hidden="true">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={simComparison}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#D5DFE5" />
                      <XAxis dataKey="priority" fontSize={12} stroke="#425864" />
                      <YAxis fontSize={12} stroke="#425864" unit="m" />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="FCFS" name="Unprioritized FCFS" fill="#D5DFE5" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="MedNex" name="MedNex Priority Queue" fill="#075E63" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-xs text-[#425864]">{simData.simulation_notice}</p>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};
