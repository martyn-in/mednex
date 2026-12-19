import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, RotateCcw, Upload } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { CardSkeleton, TableSkeleton } from "../components/Skeletons";
import { ModelTestsPanel } from "../components/workspace/ModelTestsPanel";
import { useAuth } from "../components/AuthContext";
import { useToast } from "../components/ToastProvider";

interface HealthResponse {
  status: string;
  database_connected: boolean;
  database_persistence?: string;
  ml_models_loaded: boolean;
  model_version: string;
  rule_version: string;
}

interface RulesPayload {
  rule_set_version: string;
  escalation_rules: Array<{
    rule_id: string;
    name: string;
    override_triage_level: number;
    recommended_department: string;
    condition_type: string;
  }>;
}

interface AuditPayload {
  logs: Array<{
    id: number;
    actor_username: string;
    actor_role: string;
    action: string;
    details: string;
    created_at: string;
  }>;
  nurse_corrections: Array<{
    id: number;
    reviewer_username: string;
    action: string;
    confirmed_triage_level: number;
    confirmed_department: string;
    override_reason: string | null;
    created_at: string;
  }>;
}

export const SettingsPage: React.FC = () => {
  const [tab, setTab] = useState<"tests" | "rules" | "audit">("tests");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [rules, setRules] = useState<RulesPayload | null>(null);
  const [audits, setAudits] = useState<AuditPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [rubricText, setRubricText] = useState("");
  const [importText, setImportText] = useState("");

  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();

  const loadAll = useCallback(async () => {
    try {
      const [h, r, a] = await Promise.all([
        api.get<HealthResponse>("/api/health"),
        api.get<RulesPayload>("/api/rules"),
        session ? api.get<AuditPayload>("/api/audit-logs?limit=100") : Promise.resolve(null),
      ]);
      setHealth(h);
      setRules(r);
      setAudits(a);
    } catch {
      notify("error", "Unable to load settings");
    } finally {
      setLoading(false);
    }
  }, [session, notify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleExport = async () => {
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required", "Sign in as Admin to export patient data.");
      setAuthModalOpen(true);
      return;
    }
    try {
      const res = await api.get<Record<string, unknown>>("/api/export/patients");
      const blob = new Blob([JSON.stringify(res, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "mednex_patients_export.json";
      a.click();
      URL.revokeObjectURL(url);
      notify("success", "Exported patient JSON");
    } catch {
      notify("error", "Export failed");
    }
  };

  const handleImportPatients = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required");
      setAuthModalOpen(true);
      return;
    }
    try {
      const parsed = JSON.parse(importText);
      const recs = Array.isArray(parsed) ? parsed : parsed.records;
      const res = await api.post<{ imported_count: number }>("/api/import/patients", recs);
      notify("success", `Imported ${res.imported_count} records`);
      setImportText("");
      loadAll();
    } catch (err) {
      notify("error", "Import failed", err instanceof ApiError ? err.message : "Invalid JSON.");
    }
  };

  const handleResetDemo = async () => {
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required");
      setAuthModalOpen(true);
      return;
    }
    try {
      const res = await api.post<{ seeded_patients: number }>("/api/demo/reset");
      notify("success", "Demo data reset", `Loaded ${res.seeded_patients} synthetic patients.`);
      loadAll();
    } catch (err) {
      notify("error", "Reset failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  const handleImportRubric = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.post("/api/rules/import", JSON.parse(rubricText));
      notify("success", "Clinical rubric updated");
      setRubricText("");
      loadAll();
    } catch (err) {
      notify("error", "Import failed", err instanceof ApiError ? err.message : "Invalid JSON.");
    }
  };

  if (!session || session.role !== "admin") {
    return (
      <div className="liquid-glass-solid rounded-[28px] p-8 text-center space-y-4">
        <p className="text-sm font-semibold text-[#091C26]">Administrator Sign-In Required</p>
        <p className="text-xs text-[#425864] max-w-md mx-auto">
          System configuration, clinical rule imports, patient data exports, and audit trails are restricted to Admin accounts.
        </p>
        <button
          type="button"
          onClick={() => setAuthModalOpen(true)}
          className="rounded-full bg-[#091C26] text-white px-6 py-2.5 text-xs font-semibold hover:bg-[#075E63] min-h-[42px]"
        >
          Sign In as Admin
        </button>
      </div>
    );
  }

  if (loading || !health || !rules) {
    return (
      <div className="space-y-5">
        <CardSkeleton count={3} />
        <TableSkeleton rows={5} />
      </div>
    );
  }

  return (
    <div className="liquid-glass-solid rounded-[28px] p-5 sm:p-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/75 pb-5">
        <h1 className="font-display text-2xl font-bold text-[#091C26]">Settings, Rules & Audit</h1>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleResetDemo}
            className="inline-flex items-center gap-1.5 rounded-full border border-white/85 bg-white/80 px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
            <span>Reset Demo Scenarios</span>
          </button>
          <button
            type="button"
            onClick={handleExport}
            className="inline-flex items-center gap-1.5 rounded-full border border-white/85 bg-white/80 px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
          >
            <Download className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
            <span>Export JSON</span>
          </button>
        </div>
      </div>

      <div role="tablist" className="inline-flex flex-wrap rounded-full bg-[#D5DFE5]/60 p-1 gap-1">
        <button
          role="tab"
          type="button"
          aria-selected={tab === "tests"}
          onClick={() => setTab("tests")}
          className={`rounded-full px-5 py-2 text-xs font-semibold min-h-[38px] ${
            tab === "tests" ? "bg-[#091C26] text-white" : "text-[#425864] hover:text-[#091C26]"
          }`}
        >
          Model Tests &amp; Code
        </button>
        <button
          role="tab"
          type="button"
          aria-selected={tab === "rules"}
          onClick={() => setTab("rules")}
          className={`rounded-full px-5 py-2 text-xs font-semibold min-h-[38px] ${
            tab === "rules" ? "bg-[#091C26] text-white" : "text-[#425864] hover:text-[#091C26]"
          }`}
        >
          Rules &amp; Data
        </button>
        <button
          role="tab"
          type="button"
          aria-selected={tab === "audit"}
          onClick={() => setTab("audit")}
          className={`rounded-full px-5 py-2 text-xs font-semibold min-h-[38px] ${
            tab === "audit" ? "bg-[#091C26] text-white" : "text-[#425864] hover:text-[#091C26]"
          }`}
        >
          Audit Trail
        </button>
      </div>

      {tab === "tests" ? (
        <ModelTestsPanel />
      ) : tab === "rules" ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-4">
              <p className="text-[#425864]">ML Pipeline</p>
              <p className="font-semibold text-[#075E63] mt-1 flex items-center gap-1.5 text-sm">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                {health.ml_models_loaded ? "Models Loaded" : "Unavailable"}
              </p>
            </div>
            <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-4">
              <p className="text-[#425864]">Model Version</p>
              <p className="font-semibold text-[#091C26] mt-1 text-sm">{health.model_version}</p>
            </div>
            <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-4">
              <p className="text-[#425864]">Clinical Rule Set</p>
              <p className="font-semibold text-[#091C26] mt-1 text-sm">{health.rule_version}</p>
            </div>
            <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-4">
              <p className="text-[#425864]">Database Sync</p>
              <p className="font-semibold text-[#075E63] mt-1 text-sm">
                {(health.database_persistence || "sqlite").replace(/_/g, " ")}
              </p>
            </div>
          </div>

          <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 overflow-hidden">
            <div className="px-5 py-3.5 border-b border-white/75 text-xs font-semibold text-[#091C26]">
              Escalation Rules ({rules.escalation_rules.length})
            </div>
            <div className="divide-y divide-[#D5DFE5]/60">
              {rules.escalation_rules.map((r) => (
                <div key={r.rule_id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <span className="font-mono font-semibold text-[#075E63] mr-2">{r.rule_id}</span>
                    <span className="font-semibold text-[#091C26]">{r.name}</span>
                  </div>
                  <span className="font-semibold text-[#091C26]">
                    P{r.override_triage_level} · {r.recommended_department}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <form onSubmit={handleImportRubric} className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-5 space-y-3">
              <label htmlFor="page-rubric-json" className="block text-xs font-semibold text-[#091C26]">
                Import Clinical Rubric JSON (Admin)
              </label>
              <textarea
                id="page-rubric-json"
                rows={4}
                value={rubricText}
                onChange={(e) => setRubricText(e.target.value)}
                placeholder="Paste rubric JSON..."
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 p-3 text-xs font-mono"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold min-h-[40px]"
              >
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Update Rules</span>
              </button>
            </form>

            <form onSubmit={handleImportPatients} className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-5 space-y-3">
              <label htmlFor="page-import-patients" className="block text-xs font-semibold text-[#091C26]">
                Import Outpatient Records JSON (Admin)
              </label>
              <textarea
                id="page-import-patients"
                rows={4}
                value={importText}
                onChange={(e) => setImportText(e.target.value)}
                placeholder="Paste patient JSON array..."
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 p-3 text-xs font-mono"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white/90 text-[#091C26] px-5 py-2 text-xs font-semibold min-h-[40px]"
              >
                <Upload className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                <span>Import Patients</span>
              </button>
            </form>
          </div>
        </div>
      ) : !session || !audits ? (
        <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 p-8 text-center space-y-3">
          <p className="text-sm font-semibold text-[#091C26]">Clinical Staff Sign-In Required</p>
          <p className="text-xs text-[#425864]">Sign in with your clinical credentials to review audit logs and clinician overrides.</p>
          <button
            type="button"
            onClick={() => setAuthModalOpen(true)}
            className="rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
          >
            Sign In
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 overflow-hidden">
              <div className="px-4 py-3 border-b border-white/75 text-xs font-semibold text-[#091C26]">
                Clinician Confirmations ({audits.nurse_corrections.length})
              </div>
              {audits.nurse_corrections.length === 0 ? (
                <p className="p-4 text-xs text-[#425864]">No clinician reviews recorded yet.</p>
              ) : (
                <div className="max-h-96 overflow-y-auto divide-y divide-[#D5DFE5]/60">
                  {audits.nurse_corrections.map((c) => (
                    <div key={c.id} className="px-4 py-3 text-xs space-y-0.5">
                      <div className="flex justify-between font-semibold text-[#091C26]">
                        <span>
                          {c.reviewer_username} · {c.action.replace("_", " ")}
                        </span>
                        <span>
                          P{c.confirmed_triage_level} · {c.confirmed_department}
                        </span>
                      </div>
                      {c.override_reason && <p className="text-[#425864]">Reason: {c.override_reason}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl bg-white/68 backdrop-blur-xl border border-white/85 overflow-hidden">
              <div className="px-4 py-3 border-b border-white/75 text-xs font-semibold text-[#091C26]">
                System Activity Audit Log ({audits.logs.length})
              </div>
              {audits.logs.length === 0 ? (
                <p className="p-4 text-xs text-[#425864]">No audit activity logged yet.</p>
              ) : (
                <div className="max-h-96 overflow-y-auto divide-y divide-[#D5DFE5]/60">
                  {audits.logs.map((l) => (
                    <div key={l.id} className="px-4 py-3 text-xs space-y-0.5">
                      <div className="flex justify-between text-[#091C26]">
                        <span className="font-semibold">
                          {l.actor_username} ({l.actor_role})
                        </span>
                        <span className="font-mono text-[#075E63]">{l.action}</span>
                      </div>
                      <p className="text-[#425864]">{l.details}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
      )}
    </div>
  );
};
