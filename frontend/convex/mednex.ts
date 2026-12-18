import { internalMutation, internalQuery, query } from "./_generated/server";
import { v } from "convex/values";

const SYNCED_TABLES = [
  "departments",
  "patients",
  "patient_intake_records",
  "triage_assessments",
  "clinical_reviews",
  "queue_entries",
  "escalation_alerts",
  "model_evaluation_results",
  "audit_logs",
] as const;

export const getPublicStats = query({
  args: {},
  handler: async (ctx) => {
    const meta = await ctx.db
      .query("sync_meta")
      .withIndex("by_key", (q) => q.eq("key", "global"))
      .first();
    const departments = await ctx.db.query("departments").collect();
    const patients = await ctx.db.query("patients").collect();
    const queue = await ctx.db.query("queue_entries").collect();
    const alerts = await ctx.db
      .query("escalation_alerts")
      .withIndex("by_ack", (q) => q.eq("acknowledged", false))
      .collect();
    const evaluations = await ctx.db.query("model_evaluation_results").collect();
    return {
      revision: meta?.revision ?? 0,
      updated_at: meta?.updated_at ?? null,
      counts: {
        departments: departments.length,
        patients: patients.length,
        queue_entries: queue.length,
        unacknowledged_alerts: alerts.length,
        evaluations: evaluations.length,
      },
    };
  },
});

export const getSyncMeta = internalQuery({
  args: {},
  handler: async (ctx) => {
    const meta = await ctx.db
      .query("sync_meta")
      .withIndex("by_key", (q) => q.eq("key", "global"))
      .first();
    return meta ?? { key: "global", revision: 0, updated_at: "", source: "init" };
  },
});

export const exportAllState = internalQuery({
  args: {},
  handler: async (ctx) => {
    const meta = await ctx.db
      .query("sync_meta")
      .withIndex("by_key", (q) => q.eq("key", "global"))
      .first();
    const payload: Record<string, any> = {
      revision: meta?.revision ?? 0,
      updated_at: meta?.updated_at ?? null,
    };
    for (const table of SYNCED_TABLES) {
      const rows = await ctx.db.query(table).collect();
      payload[table] = rows
        .map(({ _id, _creationTime, ...rest }) => rest)
        .sort((a: any, b: any) => (a.ext_id ?? 0) - (b.ext_id ?? 0));
    }
    return payload;
  },
});

export const applySyncSnapshot = internalMutation({
  args: {
    snapshot: v.any(),
    source: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const snap = (args.snapshot || {}) as Record<string, any[]>;
    for (const table of SYNCED_TABLES) {
      const existing = await ctx.db.query(table).collect();
      for (const doc of existing) {
        await ctx.db.delete(doc._id);
      }
      const rows = Array.isArray(snap[table]) ? snap[table] : [];
      for (const row of rows) {
        await ctx.db.insert(table, row);
      }
    }

    const nowIso = new Date().toISOString();
    const existingMeta = await ctx.db
      .query("sync_meta")
      .withIndex("by_key", (q) => q.eq("key", "global"))
      .first();
    const nextRevision = (existingMeta?.revision ?? 0) + 1;
    if (existingMeta) {
      await ctx.db.patch(existingMeta._id, {
        revision: nextRevision,
        updated_at: nowIso,
        source: args.source ?? "fastapi",
      });
    } else {
      await ctx.db.insert("sync_meta", {
        key: "global",
        revision: nextRevision,
        updated_at: nowIso,
        source: args.source ?? "fastapi",
      });
    }
    return { revision: nextRevision, updated_at: nowIso };
  },
});

