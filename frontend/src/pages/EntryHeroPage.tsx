import React, { Suspense, lazy, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowRight, ArrowUpRight, Info } from "lucide-react";
import { getRoleHomePath, useAuth } from "../components/AuthContext";
import { MedNexLogo } from "../components/MedNexLogo";
import { liquidGlassStore } from "../components/webgl/LiquidGlassStore";

const LiquidSculptureCanvas = lazy(() =>
  import("../components/webgl/LiquidSculptureCanvas").then((m) => ({
    default: m.LiquidSculptureCanvas,
  }))
);

const DoctorCrystalEmblem: React.FC = () => (
  <svg
    viewBox="0 0 64 64"
    fill="none"
    aria-hidden="true"
    className="h-12 w-12 drop-shadow-[0_10px_18px_rgba(9,28,38,0.14)]"
  >
    <defs>
      <linearGradient id="docGlassBg" x1="6" y1="6" x2="58" y2="58" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.95" />
        <stop offset="55%" stopColor="#DCE8F2" stopOpacity="0.78" />
        <stop offset="100%" stopColor="#9DB7CF" stopOpacity="0.6" />
      </linearGradient>
      <linearGradient id="docMetal" x1="16" y1="14" x2="48" y2="50" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#091C26" />
        <stop offset="100%" stopColor="#1E4B7A" />
      </linearGradient>
    </defs>
    <rect x="4" y="4" width="56" height="56" rx="18" fill="url(#docGlassBg)" stroke="rgba(255,255,255,0.9)" strokeWidth="1.5" />
    <path
      d="M22 18V29C22 34.523 26.477 39 32 39C37.523 39 42 34.523 42 29V18"
      stroke="url(#docMetal)"
      strokeWidth="2.8"
      strokeLinecap="round"
    />
    <path
      d="M32 39V44C32 46.761 34.239 49 37 49H41C43.761 49 46 46.761 46 44V37"
      stroke="url(#docMetal)"
      strokeWidth="2.6"
      strokeLinecap="round"
    />
    <circle cx="46" cy="34" r="4" fill="#FFFFFF" stroke="#1E4B7A" strokeWidth="2.4" />
    <circle cx="22" cy="17" r="2.2" fill="#091C26" />
    <circle cx="42" cy="17" r="2.2" fill="#091C26" />
  </svg>
);

const ClinicianCrystalEmblem: React.FC = () => (
  <svg
    viewBox="0 0 64 64"
    fill="none"
    aria-hidden="true"
    className="h-12 w-12 drop-shadow-[0_10px_18px_rgba(7,94,99,0.16)]"
  >
    <defs>
      <linearGradient id="clinGlassBg" x1="6" y1="6" x2="58" y2="58" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.96" />
        <stop offset="55%" stopColor="#D7F4EE" stopOpacity="0.82" />
        <stop offset="100%" stopColor="#80DDD5" stopOpacity="0.64" />
      </linearGradient>
      <linearGradient id="clinStroke" x1="14" y1="32" x2="50" y2="32" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#075E63" />
        <stop offset="100%" stopColor="#00A896" />
      </linearGradient>
    </defs>
    <rect x="4" y="4" width="56" height="56" rx="18" fill="url(#clinGlassBg)" stroke="rgba(255,255,255,0.92)" strokeWidth="1.5" />
    <path
      d="M14 33H22.5L26.5 21L33 43L37.5 29L41 33H50"
      stroke="url(#clinStroke)"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <circle cx="50" cy="33" r="2.6" fill="#075E63" />
  </svg>
);

export const EntryHeroPage: React.FC = () => {
  const { session } = useAuth();
  const navigate = useNavigate();
  const [infoOpen, setInfoOpen] = useState(false);

  useEffect(() => {
    const rm =
      typeof window !== "undefined" ? window.matchMedia("(prefers-reduced-motion: reduce)").matches : false;
    liquidGlassStore.setReducedMotion(rm);
  }, []);

  return (
    <div
      onMouseMove={(e) => {
        if (liquidGlassStore.reducedMotion) return;
        const nx = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
        const ny = -((e.clientY / Math.max(1, window.innerHeight)) * 2 - 1);
        liquidGlassStore.setPointer(nx, ny);
      }}
      className="relative min-h-[100svh] flex flex-col justify-between glass-atmosphere-bg text-[#091C26] overflow-x-hidden"
    >
      <a href="#entry-role-cards" className="skip-link">
        Skip to Role Selection
      </a>

      {/* Interactive Abstract Liquid-Glass Medical Sculpture Background */}
      <div className="fixed inset-0 z-0 pointer-events-none glass-atmosphere-bg" aria-hidden="true">
        <Suspense fallback={null}>
          <LiquidSculptureCanvas theme="entry" />
        </Suspense>
      </div>

      {/* Minimal Top Bar */}
      <header className="relative z-20 pt-3.5 px-5 sm:px-8">
        <div className="max-w-6xl mx-auto flex items-center justify-between gap-4">
          <Link to="/" className="liquid-glass-nav rounded-full px-4 py-1.5 inline-flex items-center hover:bg-white/80 transition-colors" aria-label="Back to MedNex interactive home">
            <MedNexLogo size="md" />
          </Link>

          <div className="relative flex items-center gap-2.5">
            {session && (
              <Link
                to={getRoleHomePath(session.role)}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] transition-colors min-h-[36px]"
              >
                <span>Open Workspace</span>
                <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            )}

            <button
              type="button"
              onClick={() => setInfoOpen((v) => !v)}
              aria-expanded={infoOpen}
              className="liquid-glass-nav rounded-full px-3.5 py-1.5 inline-flex items-center gap-1.5 text-xs font-medium text-[#425864] hover:text-[#091C26] min-h-[36px]"
            >
              <Info className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
              <span>Demo environment</span>
            </button>

            {infoOpen && (
              <div
                role="dialog"
                aria-label="Prototype disclosure"
                className="absolute right-0 top-12 w-72 liquid-glass-solid rounded-2xl p-4 text-xs text-[#425864] space-y-1.5 z-50"
              >
                <p className="font-semibold text-[#091C26]">MedNex Research Prototype</p>
                <p className="leading-relaxed">
                  Demonstrates HC-01 OPD triage coordination using synthetic data only. All priority assessments require qualified clinician confirmation.
                </p>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Centerpiece Hero + Dual Equal-Importance Role Cards */}
      <main id="entry-role-cards" className="relative z-10 flex-1 flex items-center justify-center px-5 sm:px-8 py-3">
        <div className="max-w-4xl w-full space-y-5 sm:space-y-6">
          <motion.div
            initial={false}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            className="text-center space-y-2.5"
          >
            <h1 className="display-hero text-[#091C26]">
              Connected care.
              <br />
              Extraordinary possibilities.
            </h1>
            <p className="text-sm sm:text-lg text-[#425864] font-normal max-w-xl mx-auto">
              Your intelligent clinical workspace begins here.
            </p>
          </motion.div>

          {/* Exactly Two Equal-Importance Premium Glassmorphism Cards */}
          <motion.div
            initial={false}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, ease: "easeOut" }}
            className="grid grid-cols-1 md:grid-cols-2 gap-5"
          >
            {/* DOCTOR CARD */}
            <article
              onClick={() => navigate("/login/doctor")}
              className="group cursor-pointer liquid-glass rounded-[28px] p-5 sm:p-6 flex flex-col justify-between gap-5 transition-all duration-300 hover:bg-white/75 hover:-translate-y-1"
            >
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold tracking-[0.18em] uppercase text-[#0B2239]">
                    DOCTOR
                  </span>
                  <div className="transition-transform duration-300 group-hover:scale-105">
                    <DoctorCrystalEmblem />
                  </div>
                </div>

                <ul className="space-y-2 text-sm sm:text-[15px] font-medium text-[#091C26]">
                  <li className="flex items-center gap-3">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#1E4B7A]" aria-hidden="true" />
                    <span>Department queues</span>
                  </li>
                  <li className="flex items-center gap-3">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#1E4B7A]" aria-hidden="true" />
                    <span>Patient consultations</span>
                  </li>
                  <li className="flex items-center gap-3">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#1E4B7A]" aria-hidden="true" />
                    <span>Clinical records</span>
                  </li>
                </ul>
              </div>

              <Link
                to="/login/doctor"
                onClick={(e) => e.stopPropagation()}
                className="inline-flex items-center justify-center gap-2 rounded-full bg-[#071827] text-[#F8FAFC] px-6 py-3 text-sm font-semibold hover:bg-[#103D46] transition-colors min-h-[44px] shadow-sm"
              >
                <span>Doctor Login</span>
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </Link>
            </article>

            {/* CLINICIAN CARD */}
            <article
              onClick={() => navigate("/login/clinician")}
              className="group cursor-pointer liquid-glass rounded-[28px] p-5 sm:p-6 flex flex-col justify-between gap-5 transition-all duration-300 hover:bg-white/75 hover:-translate-y-1"
            >
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold tracking-[0.18em] uppercase text-[#075E63]">
                    CLINICIAN
                  </span>
                  <div className="transition-transform duration-300 group-hover:scale-105">
                    <ClinicianCrystalEmblem />
                  </div>
                </div>

                <ul className="space-y-2 text-sm sm:text-[15px] font-medium text-[#091C26]">
                  <li className="flex items-center gap-3">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#075E63]" aria-hidden="true" />
                    <span>Patient registration</span>
                  </li>
                  <li className="flex items-center gap-3">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#075E63]" aria-hidden="true" />
                    <span>Clinical intake</span>
                  </li>
                  <li className="flex items-center gap-3">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#075E63]" aria-hidden="true" />
                    <span>AI-assisted triage</span>
                  </li>
                </ul>
              </div>

              <Link
                to="/login/clinician"
                onClick={(e) => e.stopPropagation()}
                className="inline-flex items-center justify-center gap-2 rounded-full bg-[#075E63] text-[#F8FAFC] px-6 py-3 text-sm font-semibold hover:bg-[#091C26] transition-colors min-h-[44px] shadow-sm"
              >
                <span>Clinician Login</span>
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </Link>
            </article>
          </motion.div>

          {/* Small Subtle Text Link for Administration & Staff Login */}
          <div className="text-center">
            <Link
              to="/login/admin"
              className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-medium text-[#425864] hover:text-[#091C26] underline-offset-4 hover:underline py-1.5 px-3 rounded-full"
            >
              <span>Administration &amp; Staff Login</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </main>

      <footer className="relative z-10 pb-3 px-5 text-center text-[11px] text-[#425864]">
        MedNex · Intelligent Triage. Timely Care.
      </footer>
    </div>
  );
};
