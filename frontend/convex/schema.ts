import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  sync_meta: defineTable({
    key: v.string(),
    revision: v.number(),
    updated_at: v.string(),
    source: v.string(),
  }).index("by_key", ["key"]),

  departments: defineTable({
    ext_id: v.number(),
    name: v.string(),
    code: v.string(),
    active_doctors: v.number(),
    avg_consult_minutes: v.number(),
    description: v.string(),
    is_active: v.boolean(),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_code", ["code"]),

  patients: defineTable({
    ext_id: v.number(),
    patient_code: v.string(),
    display_name: v.string(),
    age: v.union(v.number(), v.null()),
    sex: v.string(),
    is_synthetic: v.boolean(),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_code", ["patient_code"]),

  patient_intake_records: defineTable({
    ext_id: v.number(),
    patient_id: v.number(),
    chief_complaint: v.string(),
    detected_languages: v.array(v.string()),
    symptom_duration_hours: v.union(v.number(), v.null()),
    systolic_bp: v.union(v.number(), v.null()),
    diastolic_bp: v.union(v.number(), v.null()),
    pulse_rate: v.union(v.number(), v.null()),
    temperature: v.union(v.number(), v.null()),
    temperature_unit: v.union(v.string(), v.null()),
    spo2: v.union(v.number(), v.null()),
    known_conditions: v.string(),
    current_medications: v.string(),
    additional_observations: v.string(),
    is_demo_scenario: v.boolean(),
    demo_scenario_key: v.union(v.string(), v.null()),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_patient", ["patient_id"]),

  triage_assessments: defineTable({
    ext_id: v.number(),
    patient_id: v.number(),
    intake_record_id: v.number(),
    preliminary_triage_level: v.union(v.number(), v.null()),
    recommended_department: v.union(v.string(), v.null()),
    ml_triage_level: v.union(v.number(), v.null()),
    ml_recommended_department: v.union(v.string(), v.null()),
    calibrated_confidence: v.union(v.number(), v.null()),
    probability_distribution: v.any(),
    detected_red_flags: v.array(v.string()),
    reasons: v.array(v.string()),
    missing_fields: v.array(v.string()),
    invalid_fields: v.any(),
    escalation_triggered: v.boolean(),
    triggered_rule_id: v.union(v.string(), v.null()),
    triggered_rule_name: v.union(v.string(), v.null()),
    abstained: v.boolean(),
    abstention_reason: v.union(v.string(), v.null()),
    requires_immediate_review: v.boolean(),
    processing_time_ms: v.number(),
    model_version: v.string(),
    model_mode: v.string(),
    rule_version: v.string(),
    rule_source: v.string(),
    is_preliminary: v.boolean(),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_patient", ["patient_id"]),

  clinical_reviews: defineTable({
    ext_id: v.number(),
    assessment_id: v.number(),
    patient_id: v.number(),
    reviewer_username: v.string(),
    reviewer_role: v.string(),
    action: v.string(),
    confirmed_triage_level: v.number(),
    confirmed_department: v.string(),
    override_reason: v.union(v.string(), v.null()),
    notes: v.union(v.string(), v.null()),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_patient", ["patient_id"]),

  queue_entries: defineTable({
    ext_id: v.number(),
    patient_id: v.number(),
    assessment_id: v.number(),
    token_number: v.string(),
    preliminary_priority: v.union(v.number(), v.null()),
    confirmed_priority: v.union(v.number(), v.null()),
    recommended_department: v.string(),
    confirmed_department: v.union(v.string(), v.null()),
    status: v.string(),
    arrival_time: v.string(),
    review_confirmed_at: v.union(v.string(), v.null()),
    consultation_started_at: v.union(v.string(), v.null()),
    completed_at: v.union(v.string(), v.null()),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_patient", ["patient_id"])
    .index("by_status", ["status"]),

  escalation_alerts: defineTable({
    ext_id: v.number(),
    patient_id: v.number(),
    assessment_id: v.number(),
    rule_id: v.union(v.string(), v.null()),
    alert_type: v.string(),
    severity: v.string(),
    message: v.string(),
    acknowledged: v.boolean(),
    acknowledged_by: v.union(v.string(), v.null()),
    acknowledged_at: v.union(v.string(), v.null()),
    created_at: v.string(),
  })
    .index("by_ext_id", ["ext_id"])
    .index("by_ack", ["acknowledged"]),

  model_evaluation_results: defineTable({
    ext_id: v.number(),
    evaluation_scope: v.string(),
    is_official: v.boolean(),
    model_version: v.string(),
    dataset_source: v.string(),
    triage_accuracy: v.union(v.number(), v.null()),
    emergency_recall: v.union(v.number(), v.null()),
    emergency_false_negatives: v.union(v.number(), v.null()),
    department_accuracy: v.union(v.number(), v.null()),
    precision_macro: v.union(v.number(), v.null()),
    recall_macro: v.union(v.number(), v.null()),
    f1_macro: v.union(v.number(), v.null()),
    weighted_undertriage_error: v.union(v.number(), v.null()),
    abstention_rate: v.union(v.number(), v.null()),
    mean_latency_ms: v.union(v.number(), v.null()),
    full_report: v.any(),
    evaluated_at: v.string(),
  }).index("by_ext_id", ["ext_id"]),

  audit_logs: defineTable({
    ext_id: v.number(),
    actor_username: v.string(),
    actor_role: v.string(),
    action: v.string(),
    entity_type: v.string(),
    entity_id: v.union(v.string(), v.null()),
    before_state: v.any(),
    after_state: v.any(),
    details: v.string(),
    created_at: v.string(),
  }).index("by_ext_id", ["ext_id"]),
});
