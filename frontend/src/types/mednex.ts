export type UserRole = "nurse" | "doctor" | "admin";

export interface AuthSession {
  access_token: string;
  username: string;
  full_name: string;
  role: UserRole;
}

export interface TriageAssessment {
  id: number;
  patient_id: number;
  intake_record_id: number;
  preliminary_triage_level: number | null;
  recommended_department: string | null;
  ml_triage_level: number | null;
  ml_recommended_department: string | null;
  calibrated_confidence: number | null;
  probability_distribution: Record<string, number>;
  detected_red_flags: string[];
  reasons: string[];
  missing_fields: string[];
  invalid_fields: string[];
  escalation_triggered: boolean;
  triggered_rule_id: string | null;
  triggered_rule_name: string | null;
  abstained: boolean;
  abstention_reason: string | null;
  requires_immediate_review: boolean;
  processing_time_ms: number;
  model_version: string;
  model_mode: string;
  rule_version: string;
  rule_source: string;
  is_preliminary: boolean;
  created_at: string;
}

export interface ConditionBadge {
  label: string;
  category: string;
  severity: "critical" | "high" | "moderate" | "warning" | "info";
  detail: string;
}

export interface VitalsSummary {
  temp_display: string | null;
  bp_display: string | null;
  spo2: number | null;
  pulse_rate: number | null;
}

export interface QueueItem {
  id: number;
  patient_id: number | null;
  patient_code: string;
  display_name: string;
  age: number | null;
  sex: string;
  token_number: string;
  assessment_id: number | null;
  confirmed_priority: number | null;
  preliminary_priority: number | null;
  recommended_department: string;
  confirmed_department: string | null;
  effective_department: string;
  status: "awaiting_review" | "waiting" | "under_consultation" | "completed" | "referred_emergency";
  chief_complaint: string;
  detected_languages: string[];
  symptom_duration_hours?: number | null;
  systolic_bp?: number | null;
  diastolic_bp?: number | null;
  pulse_rate?: number | null;
  temperature?: number | null;
  temperature_unit?: string | null;
  spo2?: number | null;
  known_conditions?: string;
  current_medications?: string;
  additional_observations?: string;
  latest_review?: {
    reviewer_username: string;
    reviewer_role: string;
    action: string;
    confirmed_triage_level: number;
    confirmed_department: string;
    override_reason: string | null;
    notes: string | null;
    created_at: string | null;
  } | null;
  condition_badges?: ConditionBadge[];
  vitals_summary?: VitalsSummary | null;
  arrival_time: string;
  waiting_minutes: number;
  target_review_minutes?: number | null;
  wait_breached?: boolean;
  wait_overdue_minutes?: number;
  escalation_triggered: boolean;
  triggered_rule_id: string | null;
  abstained: boolean;
  abstention_reason: string | null;
  requires_immediate_review: boolean;
  is_preliminary: boolean;
  calibrated_confidence: number | null;
  detected_red_flags: string[];
  missing_fields: string[];
  invalid_fields: string[];
  reasons: string[];
  unacknowledged_alerts: Array<{
    id: number;
    alert_type: string;
    severity: string;
    message: string;
    rule_id: string | null;
  }>;
}

export interface EscalationAlertItem {
  id: number;
  patient_id: number | null;
  assessment_id: number | null;
  rule_id: string | null;
  alert_type: string;
  severity: "critical" | "high" | "warning";
  message: string;
  created_at: string;
}

export interface DepartmentItem {
  id: number;
  name: string;
  code: string;
  active_doctors: number;
  avg_consult_minutes: number;
  description: string;
  is_active: boolean;
  queue_stats: {
    awaiting_review: number;
    waiting: number;
    under_consultation: number;
    completed: number;
    referred_emergency: number;
    active_total: number;
    hourly_capacity: number;
    estimated_clearance_minutes: number;
  };
}

export interface DemoScenario {
  scenario_key: string;
  scenario_title: string;
  scenario_capability: string;
  display_name: string;
  age: number | null;
  sex: "male" | "female" | "other" | "unknown";
  chief_complaint: string;
  symptom_duration_hours: number | null;
  systolic_bp: number | null;
  diastolic_bp: number | null;
  pulse_rate: number | null;
  temperature: number | null;
  temperature_unit: string;
  spo2: number | null;
  known_conditions: string;
  current_medications: string;
  additional_observations: string;
}
