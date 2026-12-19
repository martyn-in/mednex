export interface PriorityMeta {
  level: number;
  short: string;
  label: string;
  badgeClass: string;
  dotClass: string;
}

export const PRIORITY_META: Record<number, PriorityMeta> = {
  1: {
    level: 1,
    short: "P1",
    label: "P1 · Critical",
    badgeClass: "bg-red-50 text-red-800 border border-red-200",
    dotClass: "bg-red-600",
  },
  2: {
    level: 2,
    short: "P2",
    label: "P2 · Emergency",
    badgeClass: "bg-orange-50 text-orange-800 border border-orange-200",
    dotClass: "bg-orange-600",
  },
  3: {
    level: 3,
    short: "P3",
    label: "P3 · Urgent",
    badgeClass: "bg-amber-50 text-amber-800 border border-amber-200",
    dotClass: "bg-amber-500",
  },
  4: {
    level: 4,
    short: "P4",
    label: "P4 · Less Urgent",
    badgeClass: "bg-sky-50 text-sky-800 border border-sky-200",
    dotClass: "bg-sky-600",
  },
  5: {
    level: 5,
    short: "P5",
    label: "P5 · Routine",
    badgeClass: "bg-[#E4F4F8] text-[#103D46] border border-[#00A896]/30",
    dotClass: "bg-[#00A896]",
  },
};

export const STATUS_META: Record<string, { label: string; badgeClass: string }> = {
  referred_emergency: {
    label: "Referred Immediate",
    badgeClass: "bg-red-100 text-red-900 border border-red-300 font-semibold",
  },
  awaiting_review: {
    label: "Awaiting Review",
    badgeClass: "bg-amber-50 text-amber-800 border border-amber-200 font-medium",
  },
  waiting: {
    label: "Waiting in OPD",
    badgeClass: "bg-sky-50 text-sky-800 border border-sky-200 font-medium",
  },
  under_consultation: {
    label: "In Consultation",
    badgeClass: "bg-[#E4F4F8] text-[#103D46] border border-[#00A896]/30 font-medium",
  },
  completed: {
    label: "Completed",
    badgeClass: "bg-slate-100 text-slate-600 border border-slate-200",
  },
};

export function formatWaitDuration(minutes: number): string {
  if (minutes < 60) return `${Math.round(minutes)}m`;
  const hrs = Math.floor(minutes / 60);
  const rem = Math.round(minutes % 60);
  return `${hrs}h ${rem}m`;
}

/**
 * Shared urgency-first rank matching backend `priority_sort_tuple`:
 * 0 = referred emergency or unconfirmed immediate-review / abstained
 * 1 = P1 Critical, 2 = P2 Emergency, 3 = P3 Urgent, 4 = P4 Less Urgent, 5 = P5 Routine
 */
export function getQueueUrgencyRank(item: {
  status: string;
  confirmed_priority: number | null;
  preliminary_priority: number | null;
  requires_immediate_review?: boolean;
  abstained?: boolean;
}): number {
  if (item.status === "referred_emergency") return 0;
  if (item.confirmed_priority !== null && item.confirmed_priority !== undefined) {
    return item.confirmed_priority;
  }
  if (item.requires_immediate_review || item.abstained) return 0;
  return item.preliminary_priority ?? 3;
}
