import React, { Suspense, lazy, useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Building2,
  ClipboardList,
  Eye,
  EyeOff,
  HelpCircle,
  Lock,
  Shield,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  UserCheck,
  type LucideIcon,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { getRoleHomePath, useAuth } from "../components/AuthContext";
import { MedNexLogo } from "../components/MedNexLogo";
import { useToast } from "../components/ToastProvider";
import { liquidGlassStore } from "../components/webgl/LiquidGlassStore";
import type { PortalType, UserRole } from "../types/mednex";

const HospitalInteriorCanvas = lazy(() =>
  import("../components/webgl/HospitalInteriorCanvas").then((m) => ({
    default: m.HospitalInteriorCanvas,
  }))
);

interface RoleCardConfig {
  portal: PortalType;
  title: string;
  subtitle: string;
  description: string;
  capabilities: string[];
  icon: LucideIcon;
  accentBadge: string;
  deptFocus: string;
  identifierHint: string;
}

const ROLE_CARDS: RoleCardConfig[] = [
  {
    portal: "nurse",
    title: "Clinician / Triage Nurse Login",
    subtitle: "Primary HC-01 Clinical Triage Workspace",
    description:
      "Patient intake & vitals verification, AI-assisted prioritization, red-flag safety checks, and department allocation.",
    capabilities: [
      "Vital Signs & Multilingual Intake",
      "Clinical Safety Engine & Red Flags",
      "Nurse Confirmation & Priority Queue",
    ],
    icon: Stethoscope,
    accentBadge: "Clinical Triage Gate",
    deptFocus: "OPD",
    identifierHint: "Staff ID or Email (e.g. MNX-NUR-101)",
  },
  {
    portal: "doctor",
    title: "Doctor Login",
    subtitle: "Department Consultation Console",
    description:
      "Review authorized department queues, inspect triage assessments and patient history, complete consultations, and reassess priority.",
    capabilities: [
      "Assigned Department Patient Queue",
      "Triage Assessments & Patient History",
      "Consultation Completion & Reassessment",
    ],
    icon: Activity,
    accentBadge: "Physician Console",
    deptFocus: "CAR",
    identifierHint: "Staff ID or Email (e.g. MNX-DOC-201)",
  },
  {
    portal: "staff_admin",
    title: "Administration & Staff Login",
    subtitle: "Operations, Analytics & Reception Desk",
    description:
      "Role-verified access separating Hospital Administration (analytics, AI evaluation, staff, audits) from Reception Desk token workflows.",
    capabilities: [
      "Hospital Analytics & AI Evaluation (Admin)",
      "Department & Staff Management (Admin)",
      "Registration & OPD Tokens (Reception)",
    ],
    icon: Building2,
    accentBadge: "Operations & Front Desk",
    deptFocus: "GEN",
    identifierHint: "Admin or Reception ID / Email",
  },
];

export const AuthPortalPage: React.FC = () => {
  const { session, login, demoLogin } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [selectedPortal, setSelectedPortal] = useState<PortalType | null>(null);
  const [hoveredDept, setHoveredDept] = useState<string>("OPD");
  const [organization, setOrganization] = useState("MedNex General Hospital");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [demoBusyRole, setDemoBusyRole] = useState<UserRole | null>(null);

  const [forgotMode, setForgotMode] = useState(false);
  const [forgotIdent, setForgotIdent] = useState("");
  const [forgotSentMsg, setForgotSentMsg] = useState<string | null>(null);

  useEffect(() => {
    const rm = typeof window !== "undefined" ? window.matchMedia("(prefers-reduced-motion: reduce)").matches : false;
    liquidGlassStore.setReducedMotion(rm);
  }, []);

  if (session) {
    return <Navigate to={getRoleHomePath(session.role)} replace />;
  }

  const activeCard = ROLE_CARDS.find((c) => c.portal === selectedPortal) ?? null;

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPortal) return;
    setBusy(true);
    try {
      const res = await login({
        identifier: identifier.trim(),
        password,
        organization: organization.trim() || "MedNex General Hospital",
        portal: selectedPortal,
      });
      notify("success", `Welcome, ${res.full_name}`, `Signed into ${res.organization}`);
      setPassword("");
      navigate(getRoleHomePath(res.role), { replace: true });
    } catch (err) {
      notify(
        "error",
        "Authentication Failed",
        err instanceof ApiError ? err.message : "Verify your hospital credentials and assigned role portal."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDemoLogin = async (role: UserRole) => {
    setDemoBusyRole(role);
    try {
      const res = await demoLogin(role, `${organization.trim() || "MedNex General Hospital"} (Synthetic Demo)`);
      notify("info", `Demo session active: ${res.full_name}`, "Isolated synthetic patient environment.");
      navigate(getRoleHomePath(res.role), { replace: true });
    } catch (err) {
      notify("error", "Demo access unavailable", err instanceof ApiError ? err.message : undefined);
    } finally {
      setDemoBusyRole(null);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.post<{ message: string }>("/api/auth/forgot-password", {
        identifier: forgotIdent.trim(),
        organization: organization.trim() || "MedNex General Hospital",
      });
      setForgotSentMsg(res.message);
      notify("info", "Reset request recorded");
    } catch (err) {
      notify("error", "Unable to submit request", err instanceof ApiError ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      onMouseMove={(e) => {
        if (liquidGlassStore.reducedMotion) return;
        const nx = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
        const ny = -((e.clientY / Math.max(1, window.innerHeight)) * 2 - 1);
        liquidGlassStore.setPointer(nx, ny);
      }}
      className="relative min-h-screen flex flex-col glass-atmosphere-bg text-[#091C26]"
    >
      <a href="#role-portal-main" className="skip-link">
        Skip to Role Sign-In
      </a>

      {/* Subtle Animated Liquid-Glass WebGL Background */}
      <div className="fixed inset-0 z-0 pointer-events-none glass-atmosphere-bg" aria-hidden="true">
        <Suspense fallback={null}>
          <HospitalInteriorCanvas mode="landing" selectedDeptCode={hoveredDept} />
        </Suspense>
      </div>

      {/* Minimal Glass Brand Bar */}
      <header className="relative z-20 pt-5 px-4 sm:px-8">
        <div className="max-w-6xl mx-auto flex items-center justify-between gap-4">
          <div className="liquid-glass-nav rounded-full px-4 py-2 inline-flex items-center gap-3">
            <MedNexLogo size="md" />
            <span className="hidden sm:inline text-xs font-medium text-[#425864] border-l border-[#D5DFE5] pl-3">
              Intelligent Triage. Timely Care.
            </span>
          </div>

          <div className="liquid-glass-nav rounded-full px-4 py-2 inline-flex items-center gap-2 text-xs font-semibold text-[#075E63]">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            <span>Role-Verified Clinical Access</span>
          </div>
        </div>
      </header>

      {/* Main Portal Canvas */}
      <main id="role-portal-main" className="relative z-10 flex-1 flex flex-col justify-center px-4 sm:px-8 py-8 sm:py-12">
        <div className="max-w-6xl mx-auto w-full space-y-8">
          <AnimatePresence mode="wait">
            {!activeCard ? (
              <motion.section
                key="role-selection"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ duration: 0.24, ease: "easeOut" }}
                className="space-y-8"
              >
                <div className="max-w-2xl space-y-3 hero-pearl-feather rounded-[32px] p-6 sm:p-8">
                  <h1 className="font-display text-3xl sm:text-5xl font-bold tracking-tight text-[#091C26] leading-[1.06]">
                    OPD Triage &amp; Hospital Coordination.
                  </h1>
                  <p className="text-sm sm:text-base text-[#425864] leading-relaxed">
                    Select your authorized workspace portal to verify your hospital role and access patient queues, AI-assisted triage assessments, consultations, or hospital analytics.
                  </p>
                </div>

                {/* Three Interactive Glass Role Cards */}
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                  {ROLE_CARDS.map((card) => {
                    const Icon = card.icon;
                    return (
                      <button
                        key={card.portal}
                        type="button"
                        onMouseEnter={() => setHoveredDept(card.deptFocus)}
                        onFocus={() => setHoveredDept(card.deptFocus)}
                        onClick={() => {
                          setSelectedPortal(card.portal);
                          setHoveredDept(card.deptFocus);
                          setForgotMode(false);
                          setForgotSentMsg(null);
                        }}
                        className="group text-left liquid-glass rounded-[30px] p-6 sm:p-7 flex flex-col justify-between gap-6 hover:bg-white/80 hover:-translate-y-0.5 transition-all duration-200 focus-visible:ring-2 focus-visible:ring-[#075E63]"
                      >
                        <div className="space-y-4">
                          <div className="flex items-center justify-between gap-3">
                            <span className="h-12 w-12 rounded-2xl bg-[#091C26] text-white flex items-center justify-center shadow-sm group-hover:bg-[#075E63] transition-colors">
                              <Icon className="h-6 w-6" aria-hidden />
                            </span>
                            <span className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] px-3 py-1 text-[11px] font-semibold text-[#075E63]">
                              {card.accentBadge}
                            </span>
                          </div>

                          <div>
                            <h2 className="font-display text-xl font-bold text-[#091C26]">{card.title}</h2>
                            <p className="text-xs font-semibold text-[#075E63] mt-0.5">{card.subtitle}</p>
                            <p className="text-sm text-[#425864] mt-2.5 leading-relaxed">{card.description}</p>
                          </div>

                          <ul className="space-y-1.5 pt-2 border-t border-[#D5DFE5]/70">
                            {card.capabilities.map((cap) => (
                              <li key={cap} className="text-xs text-[#091C26] flex items-center gap-2 font-medium">
                                <span className="h-1.5 w-1.5 rounded-full bg-[#075E63] shrink-0" aria-hidden="true" />
                                <span>{cap}</span>
                              </li>
                            ))}
                          </ul>
                        </div>

                        <div className="flex items-center justify-between pt-2 text-sm font-semibold text-[#091C26] group-hover:text-[#075E63]">
                          <span>Sign in to {card.portal === "nurse" ? "Triage Nurse" : card.portal === "doctor" ? "Doctor" : "Admin & Staff"}</span>
                          <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" aria-hidden="true" />
                        </div>
                      </button>
                    );
                  })}
                </div>

                {/* Isolated Hackathon Judge Demo Access Bar */}
                <section
                  aria-label="Hackathon Judge Demo Access"
                  className="liquid-glass-solid rounded-[28px] p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="inline-flex items-center gap-2 text-xs font-bold text-[#075E63]">
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Hackathon Judge Demo Access · Synthetic Data Only</span>
                    </div>
                    <p className="text-xs text-[#425864]">
                      Fictional evaluation accounts isolated strictly to synthetic patient records. Clinician review &amp; HC-01 safety gates remain enforced.
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={demoBusyRole !== null}
                      onClick={() => handleDemoLogin("nurse")}
                      className="rounded-full bg-[#091C26] text-white px-4 py-2.5 text-xs font-semibold hover:bg-[#075E63] transition-colors min-h-[40px] inline-flex items-center gap-1.5"
                    >
                      <Stethoscope className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{demoBusyRole === "nurse" ? "Opening..." : "Demo Triage Nurse"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={demoBusyRole !== null}
                      onClick={() => handleDemoLogin("doctor")}
                      className="rounded-full bg-white border border-[#D5DFE5] text-[#091C26] px-4 py-2.5 text-xs font-semibold hover:border-[#075E63] min-h-[40px] inline-flex items-center gap-1.5"
                    >
                      <UserCheck className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                      <span>{demoBusyRole === "doctor" ? "Opening..." : "Demo Doctor"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={demoBusyRole !== null}
                      onClick={() => handleDemoLogin("admin")}
                      className="rounded-full bg-white border border-[#D5DFE5] text-[#091C26] px-4 py-2.5 text-xs font-semibold hover:border-[#075E63] min-h-[40px] inline-flex items-center gap-1.5"
                    >
                      <Shield className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                      <span>{demoBusyRole === "admin" ? "Opening..." : "Demo Admin"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={demoBusyRole !== null}
                      onClick={() => handleDemoLogin("reception")}
                      className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] text-[#075E63] px-4 py-2.5 text-xs font-semibold hover:bg-white min-h-[40px] inline-flex items-center gap-1.5"
                    >
                      <ClipboardList className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{demoBusyRole === "reception" ? "Opening..." : "Demo Reception Staff"}</span>
                    </button>
                  </div>
                </section>
              </motion.section>
            ) : (
              <motion.section
                key={`login-${activeCard.portal}`}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ duration: 0.22, ease: "easeOut" }}
                className="max-w-xl mx-auto w-full"
              >
                <div className="liquid-glass-solid rounded-[32px] p-6 sm:p-8 space-y-6">
                  <div className="flex items-center justify-between gap-3">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedPortal(null);
                        setForgotMode(false);
                        setPassword("");
                      }}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[38px]"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Change Role</span>
                    </button>

                    <span className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] px-3 py-1 text-xs font-semibold text-[#075E63]">
                      {activeCard.accentBadge}
                    </span>
                  </div>

                  <div className="flex items-start gap-3.5 border-b border-[#D5DFE5] pb-4">
                    <span className="h-11 w-11 rounded-2xl bg-[#091C26] text-white flex items-center justify-center shrink-0">
                      <activeCard.icon className="h-5 w-5" aria-hidden />
                    </span>
                    <div>
                      <h1 className="font-display text-2xl font-bold text-[#091C26]">{activeCard.title}</h1>
                      <p className="text-xs text-[#425864] mt-0.5">{activeCard.subtitle}</p>
                    </div>
                  </div>

                  {!forgotMode ? (
                    <form onSubmit={handleSignIn} className="space-y-4">
                      <div>
                        <label htmlFor="login-org" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                          Hospital or Organization Name
                        </label>
                        <input
                          id="login-org"
                          type="text"
                          required
                          value={organization}
                          onChange={(e) => setOrganization(e.target.value)}
                          placeholder="MedNex General Hospital"
                          className="w-full rounded-xl border border-[#D5DFE5] bg-white/95 px-3.5 py-2.5 text-sm min-h-[44px]"
                        />
                      </div>

                      <div>
                        <label htmlFor="login-ident" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                          Staff ID or Email
                        </label>
                        <input
                          id="login-ident"
                          type="text"
                          required
                          autoComplete="username"
                          value={identifier}
                          onChange={(e) => setIdentifier(e.target.value)}
                          placeholder={activeCard.identifierHint}
                          className="w-full rounded-xl border border-[#D5DFE5] bg-white/95 px-3.5 py-2.5 text-sm min-h-[44px]"
                        />
                      </div>

                      <div>
                        <div className="flex items-center justify-between mb-1.5">
                          <label htmlFor="login-pass" className="block text-xs font-semibold text-[#091C26]">
                            Password
                          </label>
                          <button
                            type="button"
                            onClick={() => {
                              setForgotMode(true);
                              setForgotIdent(identifier);
                              setForgotSentMsg(null);
                            }}
                            className="text-xs font-semibold text-[#075E63] hover:underline inline-flex items-center gap-1"
                          >
                            <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Forgot password?</span>
                          </button>
                        </div>

                        <div className="relative">
                          <input
                            id="login-pass"
                            type={showPassword ? "text" : "password"}
                            required
                            autoComplete="current-password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            placeholder="Enter staff password"
                            className="w-full rounded-xl border border-[#D5DFE5] bg-white/95 pl-3.5 pr-11 py-2.5 text-sm min-h-[44px]"
                          />
                          <button
                            type="button"
                            onClick={() => setShowPassword((v) => !v)}
                            aria-label={showPassword ? "Hide password" : "Show password"}
                            className="absolute right-2 top-1/2 -translate-y-1/2 h-8 w-8 rounded-lg flex items-center justify-center text-[#425864] hover:text-[#091C26]"
                          >
                            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                          </button>
                        </div>
                      </div>

                      <div className="rounded-xl bg-[#F8FAFC] border border-[#D5DFE5] px-3.5 py-2.5 flex items-center gap-2 text-xs text-[#425864]">
                        <Lock className="h-3.5 w-3.5 text-[#075E63] shrink-0" aria-hidden="true" />
                        <span>
                          Your assigned role and department permissions are cryptographically verified by the backend.
                        </span>
                      </div>

                      <button
                        type="submit"
                        disabled={busy}
                        className="w-full rounded-full bg-[#091C26] text-white py-3 text-sm font-semibold hover:bg-[#075E63] transition-colors min-h-[46px]"
                      >
                        {busy ? "Verifying Credentials..." : "Sign In"}
                      </button>
                    </form>
                  ) : (
                    <form onSubmit={handleForgotSubmit} className="space-y-4">
                      <div>
                        <h2 className="font-display text-lg font-bold text-[#091C26]">Staff Password Recovery</h2>
                        <p className="text-xs text-[#425864] mt-1">
                          Submit your Staff ID or hospital email to log a verified password reset request with Hospital Administration.
                        </p>
                      </div>

                      <div>
                        <label htmlFor="forgot-ident" className="block text-xs font-semibold text-[#091C26] mb-1.5">
                          Staff ID or Email
                        </label>
                        <input
                          id="forgot-ident"
                          type="text"
                          required
                          value={forgotIdent}
                          onChange={(e) => setForgotIdent(e.target.value)}
                          placeholder={activeCard.identifierHint}
                          className="w-full rounded-xl border border-[#D5DFE5] bg-white/95 px-3.5 py-2.5 text-sm min-h-[44px]"
                        />
                      </div>

                      {forgotSentMsg && (
                        <div className="rounded-xl border border-[#80DDD5] bg-[#EAF6FA] p-3 text-xs font-medium text-[#091C26]">
                          {forgotSentMsg}
                        </div>
                      )}

                      <div className="flex items-center gap-2.5">
                        <button
                          type="submit"
                          disabled={busy}
                          className="flex-1 rounded-full bg-[#091C26] text-white py-2.5 text-sm font-semibold hover:bg-[#075E63] min-h-[44px]"
                        >
                          {busy ? "Sending..." : "Request Reset"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setForgotMode(false)}
                          className="rounded-full border border-[#D5DFE5] bg-white px-5 py-2.5 text-sm font-semibold text-[#091C26] min-h-[44px]"
                        >
                          Back to Sign In
                        </button>
                      </div>
                    </form>
                  )}

                  {/* Isolated Judge Demo Quick Launch for the Selected Portal */}
                  <div className="pt-4 border-t border-[#D5DFE5] space-y-2.5">
                    <p className="text-xs font-semibold text-[#075E63] flex items-center gap-1.5">
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Judge Demo Access (Fictional · Isolated Synthetic Records)</span>
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {activeCard.portal === "nurse" && (
                        <button
                          type="button"
                          disabled={demoBusyRole !== null}
                          onClick={() => handleDemoLogin("nurse")}
                          className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] text-[#075E63] px-4 py-2 text-xs font-semibold hover:bg-white min-h-[40px]"
                        >
                          {demoBusyRole === "nurse" ? "Launching..." : "Launch Demo Triage Nurse Workspace"}
                        </button>
                      )}
                      {activeCard.portal === "doctor" && (
                        <button
                          type="button"
                          disabled={demoBusyRole !== null}
                          onClick={() => handleDemoLogin("doctor")}
                          className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] text-[#075E63] px-4 py-2 text-xs font-semibold hover:bg-white min-h-[40px]"
                        >
                          {demoBusyRole === "doctor" ? "Launching..." : "Launch Demo Doctor Console"}
                        </button>
                      )}
                      {activeCard.portal === "staff_admin" && (
                        <>
                          <button
                            type="button"
                            disabled={demoBusyRole !== null}
                            onClick={() => handleDemoLogin("admin")}
                            className="rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
                          >
                            {demoBusyRole === "admin" ? "Launching..." : "Launch Demo Administrator"}
                          </button>
                          <button
                            type="button"
                            disabled={demoBusyRole !== null}
                            onClick={() => handleDemoLogin("reception")}
                            className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] text-[#075E63] px-4 py-2 text-xs font-semibold hover:bg-white min-h-[40px]"
                          >
                            {demoBusyRole === "reception" ? "Launching..." : "Launch Demo Reception Staff"}
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </div>
              </motion.section>
            )}
          </AnimatePresence>
        </div>
      </main>

      <footer className="relative z-10 py-4 px-5 sm:px-8 text-center text-xs text-[#425864]">
        MedNex · OPD Triage Research &amp; Hackathon Prototype (Synthetic Data Only · Clinician Confirmation Mandatory)
      </footer>
    </div>
  );
};
