import React from "react";
import {
  Activity,
  Baby,
  Bone,
  Brain,
  Building2,
  Ear,
  Eye,
  HeartHandshake,
  HeartPulse,
  Scissors,
  ShieldPlus,
  Sparkles,
  Stethoscope,
  Wind,
} from "lucide-react";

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
    triageScope: "Ear pain/discharge, blocked ear, sore throat/tonsils, nose bleeds, foreign body",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-teal-50/45",
    accentBadgeCls: "bg-teal-50 text-[#075E63] border-teal-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Ear className={cls} aria-hidden="true" />,
  },
  OBG: {
    category: "Primary & Pediatric",
    typeLabel: "Obstetrics & Gynaecology",
    bayLocation: "Maternal Wing · Bay M1",
    triageScope: "Pregnancy check-ups, obstetric complications, BP monitoring, pelvic & period care",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-rose-50/45",
    accentBadgeCls: "bg-rose-50 text-rose-900 border-rose-200",
    renderIcon: (cls = "h-5 w-5 text-rose-700") => <HeartHandshake className={cls} aria-hidden="true" />,
  },
  SUR: {
    category: "Specialty Clinics",
    typeLabel: "General Surgery",
    bayLocation: "Procedural Suite · Bay S1",
    triageScope: "Wounds, boils, diabetic foot, dog bites, appendicitis, renal colic, hernia & piles",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-slate-50/60",
    accentBadgeCls: "bg-slate-100 text-[#091C26] border-slate-300",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Scissors className={cls} aria-hidden="true" />,
  },
  OPH: {
    category: "Specialty Clinics",
    typeLabel: "Ophthalmology",
    bayLocation: "Vision Annex · Bay V1",
    triageScope: "Refractive error/glasses, cataract, red eye, foreign body in eye",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-sky-50/45",
    accentBadgeCls: "bg-sky-50 text-[#091C26] border-sky-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Eye className={cls} aria-hidden="true" />,
  },
  DER: {
    category: "Specialty Clinics",
    typeLabel: "Dermatology",
    bayLocation: "Outpatient Bay D2",
    triageScope: "Itching/scabies, ringworm, eczema, acne, hypopigmentation & urticaria",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-amber-50/35",
    accentBadgeCls: "bg-amber-50 text-amber-900 border-amber-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <Sparkles className={cls} aria-hidden="true" />,
  },
  PSY: {
    category: "Specialty Clinics",
    typeLabel: "Psychiatry & Behavioural Health",
    bayLocation: "Quiet Consultation Suite · Bay B1",
    triageScope: "Anxiety, sleep disorders, low mood, mild alcohol withdrawal & counselling",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-indigo-50/40",
    accentBadgeCls: "bg-indigo-50 text-indigo-900 border-indigo-200",
    renderIcon: (cls = "h-5 w-5 text-indigo-700") => <Brain className={cls} aria-hidden="true" />,
  },
  DEN: {
    category: "Specialty Clinics",
    typeLabel: "Dental Clinic",
    bayLocation: "Outpatient Bay T4",
    triageScope: "Toothache, gum bleeding while brushing, dental swelling & wisdom tooth pain",
    accentCardCls: "border-white/85 hover:border-[#075E63] bg-gradient-to-br from-white/75 to-teal-50/40",
    accentBadgeCls: "bg-teal-50 text-[#075E63] border-teal-200",
    renderIcon: (cls = "h-5 w-5 text-[#075E63]") => <ShieldPlus className={cls} aria-hidden="true" />,
  },
};

export function getDeptVisualProfile(code: string, name: string): DeptVisualProfile {
  const c = code.trim().toUpperCase();
  if (PROFILES[c]) return PROFILES[c];
  const lower = name.toLowerCase();
  if (lower.includes("emerg") || lower.includes("casualty")) return PROFILES.EMG;
  if (lower.includes("cardio")) return PROFILES.CAR;
  if (lower.includes("neuro")) return PROFILES.NEU;
  if (lower.includes("pulmo") || lower.includes("chest")) return PROFILES.PUL;
  if (lower.includes("ortho")) return PROFILES.ORT;
  if (lower.includes("paediat") || lower.includes("pediat")) return PROFILES.PED;
  if (lower.includes("obstet") || lower.includes("gynae")) return PROFILES.OBG;
  if (lower.includes("surgery")) return PROFILES.SUR;
  if (lower.includes("ophthal")) return PROFILES.OPH;
  if (lower.includes("dermat")) return PROFILES.DER;
  if (lower.includes("psych")) return PROFILES.PSY;
  if (lower.includes("dental")) return PROFILES.DEN;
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
