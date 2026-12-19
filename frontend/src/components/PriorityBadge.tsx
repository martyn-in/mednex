import React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Clock, ShieldAlert } from "lucide-react";

export const PriorityBadge: React.FC<{
  level: number | null | undefined;
  isPreliminary?: boolean;
  abstained?: boolean;
}> = ({ level, isPreliminary = false, abstained = false }) => {
  if (abstained || level === null || level === undefined) {
    return (
      <span
        title="Abstained — Review Required"
        aria-label="Abstained — Review Required"
        className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 border border-amber-300 px-2.5 py-1 text-[11px] font-semibold text-amber-950 leading-tight max-w-full"
      >
        <AlertTriangle className="h-3.5 w-3.5 text-amber-700 shrink-0" aria-hidden="true" />
        <span className="flex flex-col">
          <span>Abstained</span>
          <span className="text-[10px] font-medium opacity-80">Review Required</span>
        </span>
      </span>
    );
  }

  const styles: Record<number, { label: string; cls: string; icon: React.ReactNode }> = {
    1: {
      label: "P1 · Critical",
      cls: "bg-red-50 text-red-950 border-red-300",
      icon: <ShieldAlert className="h-3.5 w-3.5 text-red-700 shrink-0" aria-hidden="true" />,
    },
    2: {
      label: "P2 · Emergency",
      cls: "bg-amber-50 text-amber-950 border-amber-300",
      icon: <AlertTriangle className="h-3.5 w-3.5 text-amber-700 shrink-0" aria-hidden="true" />,
    },
    3: {
      label: "P3 · Urgent",
      cls: "bg-amber-50/75 text-[#091C26] border-amber-200",
      icon: <AlertCircle className="h-3.5 w-3.5 text-amber-700 shrink-0" aria-hidden="true" />,
    },
    4: {
      label: "P4 · Standard",
      cls: "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5]",
      icon: <Clock className="h-3.5 w-3.5 text-[#075E63] shrink-0" aria-hidden="true" />,
    },
    5: {
      label: "P5 · Routine",
      cls: "bg-[#F8FAFC] text-[#091C26] border-[#D5DFE5]",
      icon: <CheckCircle2 className="h-3.5 w-3.5 text-[#075E63] shrink-0" aria-hidden="true" />,
    },
  };

  const cfg = styles[level] ?? styles[4];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold leading-tight max-w-full ${cfg.cls}`}>
      {cfg.icon}
      <span className="flex flex-col">
        <span className="whitespace-nowrap">{cfg.label}</span>
        {isPreliminary && <span className="text-[10px] font-medium opacity-80">(Preliminary)</span>}
      </span>
    </span>
  );
};

export const QueueStatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const map: Record<string, { label: string; cls: string; icon: React.ReactNode }> = {
    referred_emergency: {
      label: "Immediate Referral",
      cls: "bg-red-50 text-red-950 border-red-300 font-semibold",
      icon: <ShieldAlert className="h-3.5 w-3.5 text-red-700" aria-hidden="true" />,
    },
    awaiting_review: {
      label: "Awaiting Review",
      cls: "bg-amber-50 text-amber-950 border-amber-300 font-medium",
      icon: <Clock className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />,
    },
    waiting: {
      label: "Waiting OPD",
      cls: "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5] font-medium",
      icon: <Clock className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />,
    },
    under_consultation: {
      label: "In Consultation",
      cls: "bg-[#091C26] text-[#F8FAFC] border-[#091C26] font-medium",
      icon: <CheckCircle2 className="h-3.5 w-3.5 text-[#80DDD5]" aria-hidden="true" />,
    },
    completed: {
      label: "Completed",
      cls: "bg-[#F8FAFC] text-[#425864] border-[#D5DFE5]",
      icon: <CheckCircle2 className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />,
    },
  };
  const cfg = map[status] ?? {
    label: status,
    cls: "bg-white text-[#091C26] border-[#D5DFE5]",
    icon: null,
  };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] leading-tight max-w-full ${cfg.cls}`}>
      {cfg.icon && <span className="shrink-0">{cfg.icon}</span>}
      <span className="whitespace-normal">{cfg.label}</span>
    </span>
  );
};
