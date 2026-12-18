import { httpRouter } from "convex/server";
import { httpAction } from "./_generated/server";
import { internal } from "./_generated/api";

const http = httpRouter();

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
  if (token !== expected) {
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
    const body = await req.json();
    const res = await ctx.runMutation(internal.mednex.applySyncSnapshot, {
      snapshot: body.snapshot || body,
      source: body.source || "mednex-api",
    });
    return new Response(JSON.stringify(res), {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }),
});

export default http;

