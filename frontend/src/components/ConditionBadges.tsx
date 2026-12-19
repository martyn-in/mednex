import React from "react";
import {
  Activity,
  AlertTriangle,
  FileText,
  HeartPulse,
  ShieldAlert,
  Thermometer,
  Wind,
} from "lucide-react";
import type { ConditionBadge, VitalsSummary } from "../types/mednex";

const SEVERITY_STYLE: Record<ConditionBadge["severity"], string> = {
  critical: "bg-red-50 text-red-950 border-red-300",
  high: "bg-amber-50 text-amber-950 border-amber-300",
  moderate: "bg-amber-50/75 text-[#091C26] border-amber-200",
  warning: "bg-orange-50 text-orange-950 border-orange-300",
  info: "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5]/70",
};

function badgeIcon(category: string, severity: ConditionBadge["severity"]) {
  const cls =
    severity === "critical"
      ? "h-3 w-3 text-red-700 shrink-0"
      : severity === "high" || severity === "warning"
      ? "h-3 w-3 text-amber-700 shrink-0"
      : "h-3 w-3 text-[#075E63] shrink-0";

  switch (category) {
    case "temperature":
      return <Thermometer className={cls} aria-hidden="true" />;
    case "oxygen":
      return <Wind className={cls} aria-hidden="true" />;
    case "bp":
      return <Activity className={cls} aria-hidden="true" />;
    case "pulse":
      return <HeartPulse className={cls} aria-hidden="true" />;
    case "red_flag":
      return <ShieldAlert className={cls} aria-hidden="true" />;
    case "history":
      return <FileText className={cls} aria-hidden="true" />;
    default:
      return <AlertTriangle className={cls} aria-hidden="true" />;
  }
}

export const ConditionBadgeList: React.FC<{
  badges?: ConditionBadge[];
  vitals?: VitalsSummary | null;
  maxVisible?: number;
}> = ({ badges = [], vitals, maxVisible = 3 }) => {
  const visible = badges.slice(0, maxVisible);
  const hiddenCount = Math.max(0, badges.length - visible.length);

  const vitalBits: string[] = [];
  if (vitals?.temp_display) vitalBits.push(`Temp ${vitals.temp_display}`);
  if (vitals?.spo2 !== null && vitals?.spo2 !== undefined) vitalBits.push(`SpO2 ${vitals.spo2}%`);
  if (vitals?.bp_display) vitalBits.push(`BP ${vitals.bp_display}`);
  if (vitals?.pulse_rate !== null && vitals?.pulse_rate !== undefined) vitalBits.push(`HR ${vitals.pulse_rate}`);

  if (visible.length === 0 && vitalBits.length === 0) return null;

  return (
    <div className="mt-1.5 space-y-1">
      {visible.length > 0 && (
        <div className="flex flex-wrap items-center gap-1">
          {visible.map((b, idx) => (
            <span
              key={`${b.label}-${idx}`}
              title={b.detail}
              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold leading-tight max-w-full break-words ${
                SEVERITY_STYLE[b.severity] || SEVERITY_STYLE.info
              }`}
            >
              {badgeIcon(b.category, b.severity)}
              <span className="min-w-0 break-words">{b.label}</span>
            </span>
          ))}
          {hiddenCount > 0 && (
            <span className="inline-flex items-center rounded-full border border-[#D5DFE5] bg-[#F8FAFC] px-2 py-0.5 text-[10px] font-semibold text-[#425864]">
              +{hiddenCount} more
            </span>
          )}
        </div>
      )}
      {vitalBits.length > 0 && (
        <p className="text-[11px] text-[#425864] tabular-nums break-words leading-snug">
          {vitalBits.join(" · ")}
        </p>
      )}
    </div>
  );
};
