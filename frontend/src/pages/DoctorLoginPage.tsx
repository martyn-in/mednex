import React, { Suspense, lazy, useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowLeft, Eye, EyeOff, Lock, Sparkles } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../components/AuthContext";
import { MedNexLogo } from "../components/MedNexLogo";
import { useToast } from "../components/ToastProvider";
import { liquidGlassStore } from "../components/webgl/LiquidGlassStore";

const LiquidSculptureCanvas = lazy(() =>
  import("../components/webgl/LiquidSculptureCanvas").then((m) => ({
    default: m.LiquidSculptureCanvas,
  }))
);

export const DoctorLoginPage: React.FC = () => {
  const { session, login, demoLogin } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [forgotMode, setForgotMode] = useState(false);
  const [forgotMsg, setForgotMsg] = useState<string | null>(null);

  useEffect(() => {
    const rm =
      typeof window !== "undefined" ? window.matchMedia("(prefers-reduced-motion: reduce)").matches : false;
    liquidGlassStore.setReducedMotion(rm);
  }, []);

  if (session?.role === "doctor") {
    return <Navigate to="/doctor" replace />;
  }

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await login({
        identifier: identifier.trim(),
        password,
        portal: "doctor",
      });
      notify("success", `Welcome, ${res.full_name}`);
      setPassword("");
      navigate("/doctor", { replace: true });
    } catch (err) {
      notify(
        "error",
        "Doctor Sign-In Failed",
        err instanceof ApiError ? err.message : "Verify your Doctor ID / email and password."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDemoDoctor = async () => {
    setDemoBusy(true);
    try {
      const res = await demoLogin("doctor");
      notify("info", `Demo session active: ${res.full_name}`, "Isolated synthetic patient data only.");
      navigate("/doctor", { replace: true });
    } catch (err) {
      notify("error", "Demo access unavailable", err instanceof ApiError ? err.message : undefined);
    } finally {
      setDemoBusy(false);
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
      className="relative min-h-[100svh] flex flex-col justify-between bg-gradient-to-br from-[#071827] via-[#0B2239] to-[#103D46] text-[#F8FAFC] overflow-x-hidden"
    >
      {/* Midnight & Silver Liquid-Glass Sculpture WebGL Backdrop */}
      <div className="fixed inset-0 z-0 pointer-events-none" aria-hidden="true">
        <Suspense fallback={null}>
          <LiquidSculptureCanvas theme="doctor" />
        </Suspense>
      </div>

      <header className="relative z-20 pt-5 px-5 sm:px-10">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <Link
            to="/"
            className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 backdrop-blur-xl px-4 py-2 text-xs font-semibold text-[#E2E8F0] hover:bg-white/20 transition-colors min-h-[40px]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Back to MedNex</span>
          </Link>

          <div className="rounded-full bg-white/95 px-3.5 py-1.5 shadow-sm">
            <MedNexLogo size="sm" />
          </div>
        </div>
      </header>

      <main className="relative z-10 flex-1 flex items-center justify-center px-5 py-8">
        <motion.section
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, ease: "easeOut" }}
          className="w-full max-w-md rounded-[32px] border border-white/20 bg-[#0A1F33]/75 backdrop-blur-2xl shadow-[0_28px_70px_-20px_rgba(0,0,0,0.65)] p-7 sm:p-9 space-y-6"
        >
          {/* Stethoscope-Inspired Midnight & Silver Header Visual */}
          <div className="flex items-center gap-4 border-b border-white/15 pb-5">
            <svg viewBox="0 0 56 56" fill="none" aria-hidden="true" className="h-12 w-12 shrink-0">
              <rect x="2" y="2" width="52" height="52" rx="16" fill="rgba(255,255,255,0.1)" stroke="rgba(213,223,229,0.4)" />
              <path
                d="M19 16V26C19 30.971 23.029 35 28 35C32.971 35 37 30.971 37 26V16"
                stroke="#E2E8F0"
                strokeWidth="2.4"
                strokeLinecap="round"
              />
              <path d="M28 35V40C28 42.209 29.791 44 32 44H36C38.209 44 40 42.209 40 40V33" stroke="#80DDD5" strokeWidth="2.2" strokeLinecap="round" />
              <circle cx="40" cy="30" r="3.4" fill="#071827" stroke="#E2E8F0" strokeWidth="2" />
            </svg>
            <div>
              <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#A6C4E0]">
                Physician Workspace Access
              </p>
              <h1 className="font-display text-2xl font-bold text-white mt-0.5">Doctor Sign In</h1>
            </div>
          </div>

          {!forgotMode ? (
            <form onSubmit={handleSignIn} className="space-y-4">
              <div>
                <label htmlFor="doc-ident" className="block text-xs font-semibold text-[#D5DFE5] mb-1.5">
                  Doctor ID or email
                </label>
                <input
                  id="doc-ident"
                  type="text"
                  required
                  autoComplete="username"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="MNX-DOC-201 or doctor@hospital.org"
                  className="w-full rounded-xl border border-white/25 bg-[#071827]/85 px-3.5 py-2.5 text-sm text-white placeholder:text-slate-400 min-h-[46px]"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label htmlFor="doc-pass" className="block text-xs font-semibold text-[#D5DFE5]">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setForgotMode(true);
                      setForgotMsg(null);
                    }}
                    className="text-xs font-medium text-[#A6E3DF] hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <input
                    id="doc-pass"
                    type={showPass ? "text" : "password"}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter physician password"
                    className="w-full rounded-xl border border-white/25 bg-[#071827]/85 pl-3.5 pr-11 py-2.5 text-sm text-white placeholder:text-slate-400 min-h-[46px]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPass((v) => !v)}
                    aria-label={showPass ? "Hide password" : "Show password"}
                    className="absolute right-2 top-1/2 -translate-y-1/2 h-8 w-8 flex items-center justify-center text-slate-300 hover:text-white"
                  >
                    {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <div className="flex items-center gap-2 text-[11px] text-[#C5CDD5]">
                <Lock className="h-3.5 w-3.5 text-[#80DDD5] shrink-0" aria-hidden="true" />
                <span>Department access is strictly scoped to your verified physician assignments.</span>
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full rounded-full bg-[#E2E8F0] text-[#071827] py-3 text-sm font-bold hover:bg-white transition-colors min-h-[48px]"
              >
                {busy ? "Verifying Credentials..." : "Sign in"}
              </button>
            </form>
          ) : (
            <form onSubmit={handleForgot} className="space-y-4">
              <p className="text-xs text-[#D5DFE5]">
                Enter your Doctor ID or email to log a password reset request for Hospital Administration.
              </p>
              <input
                type="text"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="MNX-DOC-201 or email"
                className="w-full rounded-xl border border-white/25 bg-[#071827]/85 px-3.5 py-2.5 text-sm text-white min-h-[44px]"
              />
              {forgotMsg && (
                <p className="rounded-xl border border-[#80DDD5]/40 bg-white/10 p-3 text-xs text-[#E4F4F8]">{forgotMsg}</p>
              )}
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={busy}
                  className="flex-1 rounded-full bg-[#E2E8F0] text-[#071827] py-2.5 text-xs font-bold"
                >
                  Request Reset
                </button>
                <button
                  type="button"
                  onClick={() => setForgotMode(false)}
                  className="rounded-full border border-white/25 px-4 py-2.5 text-xs font-semibold text-white"
                >
                  Back
                </button>
              </div>
            </form>
          )}

          {/* Synthetic Demo Access for Hackathon Judges */}
          <div className="pt-4 border-t border-white/15 space-y-2.5">
            <p className="text-[11px] font-semibold text-[#80DDD5] flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Hackathon Judge Demo Access · Synthetic Data Only</span>
            </p>
            <button
              type="button"
              disabled={demoBusy}
              onClick={handleDemoDoctor}
              className="w-full rounded-full border border-white/30 bg-white/10 hover:bg-white/20 py-2.5 text-xs font-semibold text-white transition-colors min-h-[42px]"
            >
              {demoBusy ? "Opening Demo Workspace..." : "Continue with Demo Doctor Account"}
            </button>
          </div>
        </motion.section>
      </main>

      <footer className="relative z-10 pb-5 text-center text-[11px] text-[#C5CDD5]/80">
        MedNex Physician Portal · Synthetic Research Prototype
      </footer>
    </div>
  );
};
