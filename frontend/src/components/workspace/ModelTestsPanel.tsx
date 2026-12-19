import React, { useCallback, useEffect, useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Code2,
  Copy,
  RefreshCw,
  ShieldCheck,
  Terminal,
  XCircle,
} from "lucide-react";
import { api } from "../../lib/api";
import { useToast } from "../ToastProvider";

interface TestCaseItem {
  name: string;
  status: "PASSED" | "FAILED" | "SKIPPED" | "ERROR";
  duration_ms: number;
  line_number?: number | null;
  code: string;
  message?: string;
}

interface TestSuiteItem {
  file: string;
  title: string;
  description: string;
  total: number;
  passed: number;
  failed: number;
  skipped: number;
  duration_seconds: number;
  cases: TestCaseItem[];
}

interface ModelTestReport {
  available: boolean;
  message?: string;
  model_version?: string;
  dataset_source?: string;
  generated_at?: string;
  command: string;
  python_version?: string;
  pytest_version?: string;
  summary: {
    total: number;
    passed: number;
    failed: number;
    skipped: number;
    errors: number;
    duration_seconds: number;
    pass_rate_pct: number;
  } | null;
  suites: TestSuiteItem[];
}

export const ModelTestsPanel: React.FC = () => {
  const [report, setReport] = useState<ModelTestReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedSuite, setSelectedSuite] = useState<string>("All");
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const { notify } = useToast();

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<ModelTestReport>("/api/admin/model-tests");
      setReport(res);
      if (res.suites?.length && !expandedKey) {
        const firstCase = res.suites[0].cases[0];
        if (firstCase) setExpandedKey(`${res.suites[0].file}:${firstCase.name}`);
      }
    } catch {
      notify("error", "Unable to load model test report");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void loadReport();
  }, [loadReport]);

  const copyText = async (text: string, id: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      notify("success", `Copied ${label}`);
      window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800);
    } catch {
      notify("warning", "Clipboard unavailable");
    }
  };

  if (loading) {
    return (
      <div className="rounded-2xl bg-white/75 border border-[#D5DFE5] p-6 text-xs text-[#425864]">
        Loading verified model test suite report…
      </div>
    );
  }

  if (!report || !report.available || !report.summary) {
    return (
      <div className="rounded-2xl border border-amber-300 bg-amber-50 p-6 space-y-2 text-sm text-amber-950">
        <p className="font-semibold">No verified test report recorded yet</p>
        <p className="text-xs">{report?.message || "Run: python3 -m ml.generate_test_report"}</p>
      </div>
    );
  }

  const { summary } = report;
  const visibleSuites =
    selectedSuite === "All" ? report.suites : report.suites.filter((s) => s.file === selectedSuite);

  return (
    <div className="space-y-5">
      {/* Verified Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 text-xs">
        <div className="rounded-2xl bg-emerald-50/90 border border-emerald-200 p-4">
          <p className="text-emerald-900 font-medium">Test Cases Passed</p>
          <p className="font-display text-2xl sm:text-3xl font-bold text-emerald-800 mt-1 tabular-nums">
            {summary.passed} / {summary.total}
          </p>
          <p className="text-[11px] text-emerald-900/80 mt-0.5 tabular-nums">
            {summary.pass_rate_pct}% pass rate
          </p>
        </div>

        <div className="rounded-2xl bg-white/80 border border-[#D5DFE5] p-4">
          <p className="text-[#425864] font-medium">Failed / Errors</p>
          <p
            className={`font-display text-2xl sm:text-3xl font-bold mt-1 tabular-nums ${
              summary.failed + summary.errors > 0 ? "text-red-700" : "text-[#091C26]"
            }`}
          >
            {summary.failed + summary.errors}
          </p>
          <p className="text-[11px] text-[#425864] mt-0.5 tabular-nums">{summary.skipped} skipped</p>
        </div>

        <div className="rounded-2xl bg-white/80 border border-[#D5DFE5] p-4">
          <p className="text-[#425864] font-medium">Suite Runtime</p>
          <p className="font-display text-2xl sm:text-3xl font-bold text-[#091C26] mt-1 tabular-nums">
            {summary.duration_seconds}s
          </p>
          <p className="text-[11px] text-[#425864] mt-0.5">
            Py {report.python_version || "?"} · pytest {report.pytest_version || "?"}
          </p>
        </div>

        <div className="rounded-2xl bg-white/80 border border-[#D5DFE5] p-4">
          <p className="text-[#425864] font-medium">Active Model</p>
          <p className="font-display text-base sm:text-lg font-bold text-[#075E63] mt-1 break-words">
            {report.model_version || "mednex-h1"}
          </p>
          <p className="text-[11px] text-[#425864] mt-0.5 inline-flex items-center gap-1">
            <ShieldCheck className="h-3 w-3 text-[#075E63]" aria-hidden="true" />
            <span>Verified run</span>
          </p>
        </div>
      </div>

      {/* Copyable Command Bar */}
      <div className="rounded-2xl bg-[#091C26] text-white p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <Terminal className="h-4 w-4 text-[#80DDD5] shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-[10px] uppercase tracking-wider text-white/65 font-semibold">
              Run Full Model Test Suite
            </p>
            <code className="text-xs sm:text-sm font-mono text-[#80DDD5] break-all">
              {report.command}
            </code>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => copyText(report.command, "cmd", "test command")}
            className="inline-flex items-center gap-1.5 rounded-full bg-white/15 hover:bg-white/25 border border-white/20 px-3.5 py-1.5 text-xs font-semibold min-h-[34px]"
          >
            {copiedId === "cmd" ? <Check className="h-3.5 w-3.5 text-[#80DDD5]" /> : <Copy className="h-3.5 w-3.5" />}
            <span>{copiedId === "cmd" ? "Copied" : "Copy Command"}</span>
          </button>
          <button
            type="button"
            onClick={loadReport}
            className="inline-flex items-center gap-1.5 rounded-full bg-white/10 hover:bg-white/20 border border-white/20 px-3 py-1.5 text-xs font-semibold min-h-[34px]"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Suite Filter Pills */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setSelectedSuite("All")}
          className={`rounded-full px-3.5 py-1.5 text-xs font-semibold border transition-colors min-h-[34px] ${
            selectedSuite === "All"
              ? "bg-[#091C26] text-white border-[#091C26]"
              : "bg-white text-[#425864] border-[#D5DFE5] hover:border-[#075E63]"
          }`}
        >
          All Suites ({summary.passed}/{summary.total})
        </button>
        {report.suites.map((suite) => (
          <button
            key={suite.file}
            type="button"
            onClick={() => setSelectedSuite(suite.file)}
            className={`rounded-full px-3.5 py-1.5 text-xs font-semibold border transition-colors min-h-[34px] ${
              selectedSuite === suite.file
                ? "bg-[#075E63] text-white border-[#075E63]"
                : "bg-white text-[#425864] border-[#D5DFE5] hover:border-[#075E63]"
            }`}
          >
            {suite.title} ({suite.passed}/{suite.total})
          </button>
        ))}
      </div>

      {/* Test Suites & Real Extracted Test Code */}
      <div className="space-y-4">
        {visibleSuites.map((suite) => (
          <section
            key={suite.file}
            className="rounded-2xl bg-white/85 border border-[#D5DFE5] overflow-hidden"
          >
            <div className="px-5 py-3.5 bg-[#F8FAFC] border-b border-[#D5DFE5] flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-display text-sm font-bold text-[#091C26]">{suite.title}</h3>
                  <code className="text-[11px] font-mono text-[#075E63] bg-[#EAF6FA] border border-[#80DDD5]/70 px-2 py-0.5 rounded-full">
                    {suite.file}
                  </code>
                </div>
                <p className="text-xs text-[#425864] mt-0.5">{suite.description}</p>
              </div>
              <div className="flex items-center gap-2 text-xs font-semibold tabular-nums shrink-0">
                <span className="rounded-full bg-emerald-100 text-emerald-900 border border-emerald-200 px-2.5 py-0.5">
                  {suite.passed}/{suite.total} passed
                </span>
                <span className="text-[#425864]">{suite.duration_seconds}s</span>
              </div>
            </div>

            <div className="divide-y divide-[#D5DFE5]/70">
              {suite.cases.map((tc) => {
                const key = `${suite.file}:${tc.name}`;
                const isOpen = expandedKey === key;
                const isPassed = tc.status === "PASSED";
                return (
                  <div key={key} className="text-xs">
                    <button
                      type="button"
                      onClick={() => setExpandedKey(isOpen ? null : key)}
                      aria-expanded={isOpen}
                      className="w-full px-5 py-3 flex flex-wrap items-center justify-between gap-2 text-left hover:bg-[#EAF6FA]/45 transition-colors"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        {isPassed ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" aria-hidden="true" />
                        ) : (
                          <XCircle className="h-4 w-4 text-red-700 shrink-0" aria-hidden="true" />
                        )}
                        <span className="font-mono font-semibold text-[#091C26] break-all">
                          {tc.name}
                        </span>
                        {tc.line_number && (
                          <span className="text-[10px] text-[#425864] shrink-0">L{tc.line_number}</span>
                        )}
                      </div>

                      <div className="flex items-center gap-2.5 shrink-0">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold border ${
                            isPassed
                              ? "bg-emerald-50 text-emerald-900 border-emerald-200"
                              : "bg-red-50 text-red-900 border-red-200"
                          }`}
                        >
                          {tc.status}
                        </span>
                        <span className="text-[#425864] tabular-nums w-16 text-right">
                          {tc.duration_ms} ms
                        </span>
                        <span className="inline-flex items-center gap-1 text-[#075E63] font-semibold">
                          <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span className="hidden sm:inline">{isOpen ? "Hide" : "Code"}</span>
                          {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                        </span>
                      </div>
                    </button>

                    {isOpen && tc.code && (
                      <div className="px-5 pb-4 pt-1 bg-[#091C26]/[0.02]">
                        <div className="rounded-xl bg-[#091C26] text-[#F8FAFC] overflow-hidden border border-[#091C26]">
                          <div className="px-3.5 py-2 border-b border-white/10 flex items-center justify-between gap-2 text-[11px]">
                            <span className="font-mono text-[#80DDD5]">
                              {suite.file}
                              {tc.line_number ? `:${tc.line_number}` : ""}
                            </span>
                            <button
                              type="button"
                              onClick={() => copyText(tc.code, key, tc.name)}
                              className="inline-flex items-center gap-1 rounded-full bg-white/10 hover:bg-white/20 px-2.5 py-1 text-[10px] font-semibold"
                            >
                              {copiedId === key ? (
                                <Check className="h-3 w-3 text-[#80DDD5]" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                              <span>{copiedId === key ? "Copied" : "Copy Code"}</span>
                            </button>
                          </div>
                          <pre className="p-3.5 overflow-x-auto text-[11px] leading-relaxed font-mono text-[#EAF6FA]">
                            <code>{tc.code}</code>
                          </pre>
                        </div>
                        {tc.message && (
                          <p className="mt-2 rounded-lg bg-red-50 border border-red-200 p-2.5 text-[11px] text-red-900">
                            {tc.message}
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        ))}
      </div>

      {report.generated_at && (
        <p className="text-[11px] text-[#425864] text-right">
          Last verified test run: {new Date(report.generated_at).toLocaleString()} · Rebuild with{" "}
          <code className="font-mono text-[#075E63]">python3 -m ml.generate_test_report</code>
        </p>
      )}
    </div>
  );
};
