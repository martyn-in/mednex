import React from "react";
import { Activity, Baby, Bone, Brain, Building2, Ear, HeartPulse, Stethoscope, Wind } from "lucide-react";

export type DepartmentCategory =
  | "All"
  | "Acute & Critical"
  | "Cardio-Neuro"
  | "Specialty Clinics"
  | "Primary & Pediatric";

export interface DeptVisualProfile {
  category: Exclude<DepartmentCategory, "All">;
  typeLabel: string;
  bayLocation: string;
  triageScope: string;
  accentCardCls: string;
  accentBadgeCls: string;
  renderIcon: (cls?: string) => React.ReactNode;
}

const PROFILES: Record<string, DeptVisualProfile> = {
  EMG: {
    category: "Acute & Critical",
    typeLabel: "Acute Trauma & Resuscitation",
    bayLocation: "East Urgent Portal · Bay E1",
    triageScope: "Airway threats, shock, severe hypoxia, acute stroke & critical escalation",
    accentCardCls: "border-red-200/90 hover:border-red-400 bg-gradient-to-br from-white/75 to-red-50/45",
    accentBadgeCls: "bg-red-50/90 text-red-900 border-red-200",
    renderIcon: (cls = "h-5 w-5 text-red-700") => <Activity className={cls} aria-hidden="true" />,
  },
  CAR: {
    category: "Cardio-Neuro",
    typeLabel: "Cardiovascular Unit",
    bayLocation: "East Clinical Gallery · Bay C2",
    triageScope: "Chest pain syndromes, arrhythmias, hypertensive urgencies, palpitations",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-[#EAF6FA]/60",
    accentBadgeCls: "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5]",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <HeartPulse className={cls} aria-hidden="true" />,
  },
  NEU: {
    category: "Cardio-Neuro",
    typeLabel: "Neuroscience & Stroke",
    bayLocation: "North Vaulted Suite · Bay N3",
    triageScope: "Acute focal deficits, seizures, vertigo, altered sensorium, severe headache",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-sky-50/55",
    accentBadgeCls: "bg-sky-50 text-[#091C26] border-sky-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Brain className={cls} aria-hidden="true" />,
  },
  PUL: {
    category: "Specialty Clinics",
    typeLabel: "Respiratory & Pulmonary",
    bayLocation: "South-East Atrium · Bay L2",
    triageScope: "Hypoxemia, bronchospasm, acute dyspnea, exacerbations, respiratory infection",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-cyan-50/55",
    accentBadgeCls: "bg-cyan-50 text-[#075E63] border-cyan-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Wind className={cls} aria-hidden="true" />,
  },
  ORT: {
    category: "Specialty Clinics",
    typeLabel: "Orthopedics & Trauma",
    bayLocation: "North-West Gallery · Bay O2",
    triageScope: "Fractures, joint injuries, spinal trauma, impaired ambulation",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-slate-100/60",
    accentBadgeCls: "bg-slate-100 text-[#091C26] border-slate-300",
    renderIcon: (cls = "h-5 w-5 text-[#091C26]") => <Bone className={cls} aria-hidden="true" />,
  },
  PED: {
    category: "Primary & Pediatric",
    typeLabel: "Pediatric & Adolescent Care",
    bayLocation: "West Courtyard Suite · Bay P1",
    triageScope: "Infant/child febrile assessment, pediatric dehydration & respiratory care",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-amber-50/45",
    accentBadgeCls: "bg-amber-50/85 text-amber-950 border-amber-200",
    renderIcon: (cls = "h-5 w-5 text-amber-800") => <Baby className={cls} aria-hidden="true" />,
  },
  GEN: {
    category: "Primary & Pediatric",
    typeLabel: "General Outpatient Medicine",
    bayLocation: "West Glazed Gallery · Bay A1",
    triageScope: "General internal medicine, multi-system complaints, infectious & metabolic triage",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-[#EAF6FA]/50",
    accentBadgeCls: "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5]",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Stethoscope className={cls} aria-hidden="true" />,
  },
  ENT: {
    category: "Specialty Clinics",
    typeLabel: "Ear, Nose & Throat",
    bayLocation: "West Clinical Suite · Bay T2",
    triageScope: "Stridor screening, refractory epistaxis, sudden hearing loss, sinus & throat pain",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-teal-50/45",
    accentBadgeCls: "bg-teal-50 text-[#075E63] border-teal-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Ear className={cls} aria-hidden="true" />,
  },
};

export function getDeptVisualProfile(code: string, name: string): DeptVisualProfile {
  const c = code.trim().toUpperCase();
  if (PROFILES[c]) return PROFILES[c];
  const lower = name.toLowerCase();
  if (lower.includes("emerg")) return PROFILES.EMG;
  if (lower.includes("cardio")) return PROFILES.CAR;
  if (lower.includes("neuro")) return PROFILES.NEU;
  if (lower.includes("pulmo")) return PROFILES.PUL;
  if (lower.includes("ortho")) return PROFILES.ORT;
  if (lower.includes("pediat")) return PROFILES.PED;
  if (lower.includes("ent")) return PROFILES.ENT;
  if (lower.includes("general")) return PROFILES.GEN;

  return {
    category: "Specialty Clinics",
    typeLabel: "Specialist Consultation Unit",
    bayLocation: "Concourse Clinical Gallery",
    triageScope: "Specialized outpatient clinical assessment and diagnostic follow-up",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-[#EAF6FA]/45",
    accentBadgeCls: "bg-white/90 text-[#075E63] border-[#D5DFE5]",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Building2 className={cls} aria-hidden="true" />,
  };
}
