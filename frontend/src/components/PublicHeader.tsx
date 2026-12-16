import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Menu, X } from "lucide-react";
import { getRoleHomePath, useAuth } from "./AuthContext";
import { MedNexLogo } from "./MedNexLogo";
import { liquidGlassStore } from "./webgl/LiquidGlassStore";

export const PublicHeader: React.FC = () => {
  const { session } = useAuth();
  const [compact, setCompact] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const workspaceHref = session ? getRoleHomePath(session.role) : "/portal";

  useEffect(() => {
    const sync = () => setCompact(liquidGlassStore.scrolledCompact);
    sync();
    return liquidGlassStore.subscribe(sync);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const scrollTo = (id: string) => {
    setMobileOpen(false);
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: liquidGlassStore.reducedMotion ? "auto" : "smooth", block: "start" });
  };

  return (
    <header className="fixed top-4 left-0 right-0 z-50 px-4 pointer-events-none">
      <div className="mx-auto max-w-6xl flex justify-center">
        <nav
          aria-label="Primary navigation"
          className={`pointer-events-auto liquid-glass-nav rounded-full flex items-center justify-between gap-2 transition-all duration-300 ${
            compact ? "px-4 py-1.5 shadow-lg" : "px-5 py-2.5 w-full"
          }`}
        >
          <a
            href="#inside-hospital"
            onClick={(e) => {
              e.preventDefault();
              scrollTo("inside-hospital");
            }}
            className="rounded-full pr-2 min-h-[40px] flex items-center"
          >
            <MedNexLogo size={compact ? "sm" : "md"} />
          </a>

          <div className="hidden md:flex items-center gap-1">
            <button
              type="button"
              onClick={() => scrollTo("inside-hospital")}
              className="rounded-full px-3.5 py-2 text-xs lg:text-sm font-medium text-[#425864] hover:text-[#091C26] hover:bg-white/65 min-h-[40px]"
            >
              Atrium
            </button>
            <button
              type="button"
              onClick={() => scrollTo("corridor-wings")}
              className="rounded-full px-3.5 py-2 text-xs lg:text-sm font-medium text-[#425864] hover:text-[#091C26] hover:bg-white/65 min-h-[40px]"
            >
              Departments
            </button>
            <Link
              to="/workspace/queue"
              className="rounded-full px-3.5 py-2 text-xs lg:text-sm font-medium text-[#425864] hover:text-[#091C26] hover:bg-white/65 min-h-[40px] inline-flex items-center"
            >
              Queue
            </Link>
          </div>

          <div className="flex items-center gap-2">
            <Link
              to="/portal"
              className="hidden sm:inline-flex items-center rounded-full border border-[#D5DFE5] bg-white/85 px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
            >
              {session ? "Switch Role" : "Role Portal"}
            </Link>

            <Link
              to={workspaceHref}
              className={`inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-[#F8FAFC] font-semibold hover:bg-[#075E63] transition-colors min-h-[40px] ${
                compact ? "px-4 py-1.5 text-xs" : "px-5 py-2 text-xs sm:text-sm"
              }`}
            >
              <span>{session ? "Open Workspace" : "Sign In"}</span>
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>

            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              aria-expanded={mobileOpen}
              aria-label="Toggle menu"
              className="md:hidden inline-flex items-center justify-center rounded-full bg-white/85 text-[#091C26] border border-[#D5DFE5] h-10 w-10"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </nav>
      </div>

      {mobileOpen && (
        <div className="md:hidden mx-auto max-w-sm mt-2 pointer-events-auto liquid-glass-solid rounded-3xl p-4 space-y-2">
          <button
            type="button"
            onClick={() => scrollTo("inside-hospital")}
            className="w-full text-left rounded-2xl px-4 py-3 text-sm font-semibold text-[#091C26] hover:bg-white"
          >
            Atrium
          </button>
          <button
            type="button"
            onClick={() => scrollTo("corridor-wings")}
            className="w-full text-left rounded-2xl px-4 py-3 text-sm font-semibold text-[#091C26] hover:bg-white"
          >
            Departments
          </button>
          <div className="pt-2 border-t border-[#D5DFE5] grid grid-cols-2 gap-2">
            <Link
              to="/portal"
              onClick={() => setMobileOpen(false)}
              className="text-center rounded-2xl bg-[#075E63] text-white py-2.5 text-xs font-semibold"
            >
              Role Portal
            </Link>
            <Link
              to={workspaceHref}
              onClick={() => setMobileOpen(false)}
              className="text-center rounded-2xl border border-[#D5DFE5] bg-white text-[#091C26] py-2.5 text-xs font-semibold"
            >
              {session ? "Workspace" : "Sign In"}
            </Link>
          </div>
        </div>
      )}
    </header>
  );
};
