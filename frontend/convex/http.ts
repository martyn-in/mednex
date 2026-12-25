import { httpRouter } from "convex/server";
import { httpAction } from "./_generated/server";
import { internal } from "./_generated/api";

const http = httpRouter();

function constantTimeEqual(a: string, b: string): boolean {
  const maxLen = Math.max(a.length, b.length);
  let diff = a.length ^ b.length;
  for (let i = 0; i < maxLen; i++) {
    const codeA = i < a.length ? a.charCodeAt(i) : 0;
    const codeB = i < b.length ? b.charCodeAt(i) : 0;
    diff |= codeA ^ codeB;
  }
  return diff === 0;
}

function isAuthorized(req: Request): Response | null {
  const expected = process.env.CONVEX_SYNC_SECRET;
  if (!expected) {
    return new Response(JSON.stringify({ error: "CONVEX_SYNC_SECRET not configured" }), {
      status: 503,
      headers: { "Content-Type": "application/json" },
    });
  }
  const authHeader = req.headers.get("authorization") || "";
  const token = authHeader.startsWith("Bearer ") ? authHeader.slice(7).trim() : "";
  if (!token || !constantTimeEqual(token, expected)) {
    return new Response(JSON.stringify({ error: "Unauthorized" }), {
      status: 401,
      headers: { "Content-Type": "application/json" },
    });
  }
  return null;
}

http.route({
  path: "/mednex/health",
  method: "GET",
  handler: httpAction(async (ctx) => {
    const meta = await ctx.runQuery(internal.mednex.getSyncMeta, {});
    return new Response(JSON.stringify({ status: "ok", revision: meta.revision, updated_at: meta.updated_at }), {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }),
});

http.route({
  path: "/mednex/version",
  method: "GET",
  handler: httpAction(async (ctx, req) => {
    const authErr = isAuthorized(req);
    if (authErr) return authErr;
    const meta = await ctx.runQuery(internal.mednex.getSyncMeta, {});
    return new Response(JSON.stringify(meta), {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }),
});

http.route({
  path: "/mednex/export",
  method: "GET",
  handler: httpAction(async (ctx, req) => {
    const authErr = isAuthorized(req);
    if (authErr) return authErr;
    const state = await ctx.runQuery(internal.mednex.exportAllState, {});
    return new Response(JSON.stringify(state), {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }),
});

http.route({
  path: "/mednex/sync",
  method: "POST",
  handler: httpAction(async (ctx, req) => {
    const authErr = isAuthorized(req);
    if (authErr) return authErr;

    let body: Record<string, unknown>;
    try {
      const parsed: unknown = await req.json();
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        return new Response(JSON.stringify({ error: "Request body must be a JSON object" }), {
          status: 400,
          headers: { "Content-Type": "application/json" },
        });
      }
      body = parsed as Record<string, unknown>;
    } catch {
      return new Response(JSON.stringify({ error: "Invalid JSON payload" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      });
    }

    const rawSnapshot = body.snapshot ?? body;
    if (!rawSnapshot || typeof rawSnapshot !== "object" || Array.isArray(rawSnapshot)) {
      return new Response(JSON.stringify({ error: "snapshot must be a JSON object" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      });
    }
    const snapObj = rawSnapshot as Record<string, unknown>;
    if (!Array.isArray(snapObj.departments)) {
      return new Response(JSON.stringify({ error: "snapshot.departments must be an array" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      });
    }

    const expectedRevision =
      typeof body.expected_revision === "number" ? body.expected_revision : undefined;
    const source = typeof body.source === "string" ? body.source.slice(0, 128) : "mednex-api";

    const res = await ctx.runMutation(internal.mednex.applySyncSnapshot, {
      snapshot: snapObj,
      source,
      expected_revision: expectedRevision,
    });
    if (res && typeof res === "object" && "conflict" in res && res.conflict) {
      return new Response(JSON.stringify(res), {
        status: 409,
        headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
      });
    }
    return new Response(JSON.stringify(res), {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }),
});

export default http;

