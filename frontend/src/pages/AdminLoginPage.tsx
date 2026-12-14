import React, { Suspense, lazy, useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowLeft, Building2, Eye, EyeOff, Lock, Sparkles } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../components/AuthContext";
import { MedNexLogo } from "../components/MedNexLogo";
import { useToast } from "../components/ToastProvider";
import { liquidGlassStore } from "../components/webgl/LiquidGlassStore";
import type { UserRole } from "../types/mednex";

const LiquidSculptureCanvas = lazy(() =>
  import("../components/webgl/LiquidSculptureCanvas").then((m) => ({
    default: m.LiquidSculptureCanvas,
  }))
);

export const AdminLoginPage: React.FC = () => {
  const { session, login, demoLogin } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [busy, setBusy] = useState(false);
  const [demoRoleBusy, setDemoRoleBusy] = useState<UserRole | null>(null);
  const [forgotMode, setForgotMode] = useState(false);
  const [forgotMsg, setForgotMsg] = useState<string | null>(null);

  useEffect(() => {
    const rm =
      typeof window !== "undefined" ? window.matchMedia("(prefers-reduced-motion: reduce)").matches : false;
    liquidGlassStore.setReducedMotion(rm);
  }, []);

  if (session && (session.role === "admin" || session.role === "reception")) {
    return <Navigate to="/admin" replace />;
  }

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await login({
        identifier: identifier.trim(),
        password,
        portal: "staff_admin",
      });
      notify("success", `Welcome, ${res.full_name}`, `Signed in as ${res.role}`);
      setPassword("");
      navigate("/admin", { replace: true });
    } catch (err) {
      notify(
        "error",
        "Sign-In Failed",
        err instanceof ApiError ? err.message : "Verify your Staff ID / email and password."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async (role: "admin" | "reception") => {
    setDemoRoleBusy(role);
    try {
      const res = await demoLogin(role);
      notify("info", `Demo session active: ${res.full_name}`, "Isolated synthetic data only.");
      navigate("/admin", { replace: true });
    } catch (err) {
      notify("error", "Demo access unavailable", err instanceof ApiError ? err.message : undefined);
    } finally {
      setDemoRoleBusy(null);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.post<{ message: string }>("/api/auth/forgot-password", {
        identifier: identifier.trim(),
      });
      setForgotMsg(res.message);
    } catch (err) {
      notify("error", "Request failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      onMouseMove={(e) => {
        if (liquidGlassStore.reducedMotion) return;
        liquidGlassStore.setPointer(
          (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1,
          -((e.clientY / Math.max(1, window.innerHeight)) * 2 - 1)
        );
      }}
      className="relative min-h-[100svh] flex flex-col justify-between bg-[#F3F6F8] text-[#091C26] overflow-x-hidden"
    >
      <div className="fixed inset-0 z-0 pointer-events-none" aria-hidden="true">
        <Suspense fallback={null}>
          <LiquidSculptureCanvas theme="admin" />
        </Suspense>
      </div>

      <header className="relative z-20 pt-5 px-5 sm:px-10">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <Link
            to="/"
            className="liquid-glass-nav inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold text-[#091C26] hover:bg-white transition-colors min-h-[40px]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Back to MedNex</span>
          </Link>

          <div className="liquid-glass-nav rounded-full px-3.5 py-1.5">
            <MedNexLogo size="sm" />
          </div>
        </div>
      </header>

      <main className="relative z-10 flex-1 flex items-center justify-center px-5 py-8">
        <motion.section
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.24, ease: "easeOut" }}
          className="w-full max-w-md liquid-glass-solid rounded-[28px] p-7 sm:p-9 space-y-6"
        >
          <div className="flex items-center gap-3.5 border-b border-[#D5DFE5] pb-5">
            <span className="h-11 w-11 rounded-2xl bg-[#091C26] text-white flex items-center justify-center shrink-0">
              <Building2 className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-[11px] font-bold uppercase tracking-[0.15em] text-[#425864]">
                Operations &amp; Front Desk
              </p>
              <h1 className="font-display text-2xl font-bold text-[#091C26]">Administration &amp; Staff</h1>
            </div>
          </div>

          {!forgotMode ? (
            <form onSubmit={handleSignIn} className="space-y-4">
              <div>
                <label htmlFor="adm-ident" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                  Staff ID or email
                </label>
                <input
                  id="adm-ident"
                  type="text"
                  required
                  autoComplete="username"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="MNX-ADM-001 or staff@hospital.org"
                  className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2.5 text-sm text-[#091C26] min-h-[46px]"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label htmlFor="adm-pass" className="block text-xs font-semibold text-[#091C26]">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setForgotMode(true);
                      setForgotMsg(null);
                    }}
                    className="text-xs font-semibold text-[#425864] hover:text-[#091C26] hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <input
                    id="adm-pass"
                    type={showPass ? "text" : "password"}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter staff password"
                    className="w-full rounded-xl border border-[#D5DFE5] bg-white pl-3.5 pr-11 py-2.5 text-sm text-[#091C26] min-h-[46px]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPass((v) => !v)}
                    aria-label={showPass ? "Hide password" : "Show password"}
                    className="absolute right-2 top-1/2 -translate-y-1/2 h-8 w-8 flex items-center justify-center text-[#425864]"
                  >
                    {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <div className="flex items-center gap-2 text-[11px] text-[#425864]">
                <Lock className="h-3.5 w-3.5 text-[#091C26] shrink-0" aria-hidden="true" />
                <span>Administrative and reception permissions are verified separately by the backend.</span>
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full rounded-full bg-[#091C26] text-white py-3 text-sm font-semibold hover:bg-[#172023] transition-colors min-h-[48px]"
              >
                {busy ? "Verifying Credentials..." : "Sign in"}
              </button>
            </form>
          ) : (
            <form onSubmit={handleForgot} className="space-y-4">
              <p className="text-xs text-[#425864]">
                Submit your Staff ID or email to log a verified password reset request.
              </p>
              <input
                type="text"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="MNX-ADM-001 or email"
                className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2.5 text-sm min-h-[44px]"
              />
              {forgotMsg && (
                <p className="rounded-xl border border-[#D5DFE5] bg-[#F8FAFC] p-3 text-xs text-[#091C26]">{forgotMsg}</p>
              )}
              <div className="flex gap-2">
                <button type="submit" disabled={busy} className="flex-1 rounded-full bg-[#091C26] text-white py-2.5 text-xs font-bold">
                  Request Reset
                </button>
                <button
                  type="button"
                  onClick={() => setForgotMode(false)}
                  className="rounded-full border border-[#D5DFE5] bg-white px-4 py-2.5 text-xs font-semibold"
                >
                  Back
                </button>
              </div>
            </form>
          )}

          {/* Synthetic Demo Access */}
          <div className="pt-4 border-t border-[#D5DFE5] space-y-2.5">
            <p className="text-[11px] font-semibold text-[#425864] flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
              <span>Hackathon Judge Demo Access · Synthetic Data Only</span>
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                type="button"
                disabled={demoRoleBusy !== null}
                onClick={() => handleDemo("admin")}
                className="rounded-full border border-[#D5DFE5] bg-white hover:border-[#091C26] py-2.5 text-xs font-semibold text-[#091C26] min-h-[40px]"
              >
                {demoRoleBusy === "admin" ? "Opening..." : "Demo Admin"}
              </button>
              <button
                type="button"
                disabled={demoRoleBusy !== null}
                onClick={() => handleDemo("reception")}
                className="rounded-full border border-[#D5DFE5] bg-white hover:border-[#075E63] py-2.5 text-xs font-semibold text-[#075E63] min-h-[40px]"
              >
                {demoRoleBusy === "reception" ? "Opening..." : "Demo Reception"}
              </button>
            </div>
          </div>
        </motion.section>
      </main>

      <footer className="relative z-10 pb-5 text-center text-[11px] text-[#425864]">
        MedNex Administration &amp; Staff Portal · Synthetic Research Prototype
      </footer>
    </div>
  );
};
