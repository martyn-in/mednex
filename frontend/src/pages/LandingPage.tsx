import React, { Suspense, lazy, useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowUpRight, Clock, Sparkles, Stethoscope } from "lucide-react";
import { api } from "../lib/api";
import { getDeptVisualProfile, type DepartmentCategory } from "../lib/departmentMeta";
import type { DepartmentItem } from "../types/mednex";
import { MedNexLogo } from "../components/MedNexLogo";
import { PublicHeader } from "../components/PublicHeader";
import { getRoleHomePath, useAuth } from "../components/AuthContext";
import { CardSkeleton } from "../components/Skeletons";
import { liquidGlassStore } from "../components/webgl/LiquidGlassStore";

const HospitalInteriorCanvas = lazy(() =>
  import("../components/webgl/HospitalInteriorCanvas").then((m) => ({
    default: m.HospitalInteriorCanvas,
  }))
);

const CATEGORIES: DepartmentCategory[] = [
  "All",
  "Acute & Critical",
  "Cardio-Neuro",
  "Specialty Clinics",
  "Primary & Pediatric",
];

export const LandingPage: React.FC = () => {
  const { session } = useAuth();
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loadingDepts, setLoadingDepts] = useState(true);
  const [activeCategory, setActiveCategory] = useState<DepartmentCategory>("All");
  const [selectedDeptCode, setSelectedDeptCode] = useState<string>("GEN");
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== "undefined" ? window.matchMedia("(prefers-reduced-motion: reduce)").matches : false
  );

  const loadDepartments = useCallback(() => {
    api
      .get<{ items: DepartmentItem[] }>("/api/departments")
      .then((res) => setDepartments(res.items || []))
      .catch(() => setDepartments([]))
      .finally(() => setLoadingDepts(false));
  }, []);

  useEffect(() => {
    loadDepartments();
  }, [loadDepartments]);

  useEffect(() => {
    liquidGlassStore.setReducedMotion(reducedMotion);
  }, [reducedMotion]);

  useEffect(() => {
    const onScroll = () => {
      const docH = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      liquidGlassStore.setScrollProgress(window.scrollY / docH);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const filteredDepts = useMemo(() => {
    if (activeCategory === "All") return departments;
    return departments.filter((d) => getDeptVisualProfile(d.code, d.name).category === activeCategory);
  }, [departments, activeCategory]);

  const liveDept = useMemo(
    () =>
      departments.find((d) => d.code.toUpperCase() === selectedDeptCode.toUpperCase()) ||
      filteredDepts[0] ||
      departments[0] ||
      null,
    [departments, filteredDepts, selectedDeptCode]
  );

  const liveProfile = liveDept ? getDeptVisualProfile(liveDept.code, liveDept.name) : null;

  return (
    <div
      onMouseMove={(e) => {
        if (liquidGlassStore.reducedMotion) return;
        const nx = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
        const ny = -((e.clientY / Math.max(1, window.innerHeight)) * 2 - 1);
        liquidGlassStore.setPointer(nx, ny);
      }}
      className="relative min-h-screen glass-atmosphere-bg text-[#091C26]"
    >
      <a href="#main-landing-cta" className="skip-link">
        Skip to Workspace
      </a>

      {/* Full-Viewport Hospital Interior WebGL Layer (lazy loaded over CSS atmosphere) */}
      <div className="fixed inset-0 z-0 pointer-events-none glass-atmosphere-bg" aria-hidden="true">
        <Suspense fallback={null}>
          <HospitalInteriorCanvas mode="landing" selectedDeptCode={selectedDeptCode} />
        </Suspense>
      </div>

      <PublicHeader />

      <main className="relative z-10">
        {/* Scene 1: Sunlit Hospital Atrium Hero */}
        <section id="inside-hospital" className="min-h-[100svh] flex items-center">
          <div className="w-full max-w-7xl mx-auto px-5 sm:px-8 pt-24 pb-16">
            <div className="hero-pearl-feather rounded-[40px] max-w-2xl p-6 sm:p-10 space-y-6">
              <h1 className="display-hero text-[#091C26]">
                Intelligence.
                <br />
                In every moment of care.
              </h1>

              <p className="text-base sm:text-xl text-[#425864] leading-relaxed max-w-xl">
                Patient registration, triage prioritization, and live department coordination.
              </p>

              <div id="main-landing-cta" className="flex flex-wrap items-center gap-3 pt-2">
                <Link
                  to={session ? getRoleHomePath(session.role) : "/portal"}
                  className="inline-flex items-center gap-2 rounded-full bg-[#091C26] text-[#F8FAFC] px-7 py-3.5 text-sm sm:text-base font-semibold hover:bg-[#075E63] transition-colors shadow-lg min-h-[48px]"
                >
                  <span>{session ? "Open Workspace" : "Launch MedNex"}</span>
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                </Link>

                <Link
                  to="/login/clinician"
                  className="liquid-glass-nav inline-flex items-center gap-2 rounded-full px-5 py-3.5 text-sm font-semibold text-[#075E63] hover:bg-white transition-colors min-h-[48px]"
                >
                  <span>Clinician Login</span>
                </Link>

                <Link
                  to="/login/doctor"
                  className="liquid-glass-nav inline-flex items-center gap-2 rounded-full px-5 py-3.5 text-sm font-semibold text-[#091C26] hover:bg-white transition-colors min-h-[48px]"
                >
                  <span>Doctor Login</span>
                </Link>
              </div>

              <div className="pt-1 flex flex-wrap items-center gap-4 text-xs text-[#425864]">
                <button
                  type="button"
                  onClick={() =>
                    document
                      .getElementById("corridor-wings")
                      ?.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth" })
                  }
                  className="font-semibold text-[#075E63] hover:text-[#091C26] inline-flex items-center gap-1"
                >
                  <span>Explore Hospital Wings</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span aria-hidden="true">·</span>
                <Link to="/login/admin" className="hover:text-[#091C26] underline-offset-4 hover:underline">
                  Administration &amp; Staff Login
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* Scene 2: Interactive Department Wings Inside the Hospital */}
        <section id="corridor-wings" aria-label="Hospital Departments" className="py-20 sm:py-28 scroll-mt-20">
          <div className="max-w-7xl mx-auto px-5 sm:px-8">
            <div className="liquid-glass rounded-[32px] p-6 sm:p-9 space-y-7 max-w-5xl">
              <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
                <h2 className="display-section text-[#091C26]">Departments</h2>
                <Link
                  to="/workspace/departments"
                  className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-semibold text-[#075E63] hover:text-[#091C26]"
                >
                  <span>Open Departments Workspace</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>

              <div role="tablist" aria-label="Department types" className="flex flex-wrap gap-1.5">
                {CATEGORIES.map((cat) => {
                  const active = cat === activeCategory;
                  return (
                    <button
                      key={cat}
                      role="tab"
                      type="button"
                      aria-selected={active}
                      onClick={() => setActiveCategory(cat)}
                      className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all border min-h-[36px] ${
                        active
                          ? "bg-[#075E63] text-white border-[#075E63]"
                          : "bg-white/65 text-[#425864] border-white/85 hover:text-[#091C26]"
                      }`}
                    >
                      {cat}
                    </button>
                  );
                })}
              </div>

              {loadingDepts ? (
                <CardSkeleton count={4} />
              ) : filteredDepts.length === 0 ? (
                <div className="liquid-glass-solid rounded-2xl p-6 text-sm text-[#425864]">
                  No departments available.
                </div>
              ) : (
                <>
                  <div role="tablist" aria-label="Hospital Wing Corridors" className="flex flex-wrap gap-2">
                    {filteredDepts.map((dept) => {
                      const active = dept.code.toUpperCase() === liveDept?.code.toUpperCase();
                      const prof = getDeptVisualProfile(dept.code, dept.name);
                      return (
                        <button
                          key={dept.id}
                          role="tab"
                          type="button"
                          aria-selected={active}
                          onClick={() => {
                            setSelectedDeptCode(dept.code.toUpperCase());
                            liquidGlassStore.setSelectedDepartment(dept.code);
                          }}
                          className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs sm:text-sm font-semibold transition-all min-h-[42px] border ${
                            active
                              ? "bg-[#091C26] text-white border-[#091C26] shadow-md"
                              : "bg-white/75 backdrop-blur-md text-[#425864] border-white/85 hover:border-[#075E63] hover:text-[#091C26]"
                          }`}
                        >
                          {prof.renderIcon("h-3.5 w-3.5 shrink-0")}
                          <span>{dept.name}</span>
                        </button>
                      );
                    })}
                  </div>

                  {liveDept && liveProfile && (
                    <div className="liquid-glass-solid rounded-2xl p-6 space-y-5">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/80 pb-4">
                        <div className="flex items-start gap-3.5">
                          <div className="h-12 w-12 rounded-2xl bg-white/90 border border-white flex items-center justify-center shrink-0 shadow-xs">
                            {liveProfile.renderIcon()}
                          </div>
                          <div>
                            <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#075E63]">
                              {liveProfile.typeLabel} · {liveProfile.bayLocation}
                            </p>
                            <h3 className="font-display text-2xl font-bold text-[#091C26] mt-0.5">{liveDept.name}</h3>
                            <p className="text-xs sm:text-sm text-[#425864] mt-1">{liveDept.description}</p>
                          </div>
                        </div>

                        <Link
                          to={`/workspace/queue?department=${encodeURIComponent(liveDept.name)}`}
                          className="inline-flex items-center gap-2 rounded-full bg-[#075E63] text-white px-5 py-2.5 text-xs sm:text-sm font-semibold hover:bg-[#091C26] transition-colors shrink-0 min-h-[44px]"
                        >
                          <span>View Queue</span>
                          <ArrowRight className="h-4 w-4" aria-hidden="true" />
                        </Link>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                        <div className="rounded-xl bg-white/75 backdrop-blur-md border border-white/85 p-3.5">
                          <span className="text-[#425864]">Patients Waiting</span>
                          <p className="font-display text-xl font-bold text-[#091C26] mt-1 tabular-nums">
                            {liveDept.queue_stats.waiting + liveDept.queue_stats.awaiting_review}
                          </p>
                        </div>
                        <div className="rounded-xl bg-white/75 backdrop-blur-md border border-white/85 p-3.5">
                          <span className="text-[#425864] flex items-center gap-1">
                            <Stethoscope className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                            Doctors On Duty
                          </span>
                          <p className="font-display text-xl font-bold text-[#091C26] mt-1 tabular-nums">
                            {liveDept.active_doctors}
                          </p>
                        </div>
                        <div className="rounded-xl bg-white/75 backdrop-blur-md border border-white/85 p-3.5">
                          <span className="text-[#425864] flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                            Est. Clearance
                          </span>
                          <p className="font-display text-xl font-bold text-[#075E63] mt-1 tabular-nums">
                            {liveDept.queue_stats.estimated_clearance_minutes}m
                          </p>
                        </div>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </section>
      </main>

      {/* Minimal Footer */}
      <footer className="relative z-10 pb-12 pt-8 px-4 sm:px-8">
        <div className="max-w-7xl mx-auto liquid-glass-solid rounded-[28px] px-6 py-6 flex flex-wrap items-center justify-between gap-4">
          <MedNexLogo size="sm" />

          <div className="flex flex-wrap items-center gap-3 text-xs font-semibold text-[#091C26]">
            <Link to="/portal" className="hover:text-[#075E63] px-2 py-1.5">
              Role Portal
            </Link>
            <Link to="/login/clinician" className="hover:text-[#075E63] px-2 py-1.5">
              Clinician Login
            </Link>
            <Link to="/login/doctor" className="hover:text-[#075E63] px-2 py-1.5">
              Doctor Login
            </Link>
            <Link to="/login/admin" className="hover:text-[#075E63] px-2 py-1.5">
              Admin &amp; Staff
            </Link>
            <button
              type="button"
              aria-pressed={reducedMotion}
              onClick={() => setReducedMotion((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-semibold min-h-[38px] ${
                reducedMotion
                  ? "bg-[#091C26] text-white border-[#091C26]"
                  : "bg-white/80 text-[#091C26] border-white/85"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{reducedMotion ? "Motion Reduced" : "Reduce Motion"}</span>
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
};
