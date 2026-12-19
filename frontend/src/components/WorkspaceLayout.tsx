import React, { Component, useCallback, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  Building2,
  Check,
  ChevronLeft,
  ChevronRight,
  Home,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Plus,
  Settings,
  Stethoscope,
  Tv,
  UserCheck,
  UserPlus,
  X,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { MedNexLogo } from "./MedNexLogo";
import { useAuth } from "./AuthContext";
import { useToast } from "./ToastProvider";
import { WorkspaceAuthModal } from "./workspace/WorkspaceAuthModal";
import { WorkspaceRoleGate } from "./workspace/WorkspaceRoleGate";
import type { EscalationAlertItem } from "../types/mednex";

const NAV_ITEMS = [
  { label: "Overview", to: "/workspace", icon: LayoutDashboard, end: true, roles: ["nurse", "doctor", "admin"] },
  { label: "New Patient", to: "/workspace/register", icon: UserPlus, roles: ["nurse"] },
  { label: "Patient Queue", to: "/workspace/queue", icon: ListChecks, roles: ["nurse", "doctor", "admin"] },
  { label: "Assessments", to: "/workspace/triage", icon: Stethoscope, roles: ["nurse"] },
  { label: "Departments", to: "/workspace/departments", icon: Building2, roles: ["nurse", "doctor", "admin"] },
  { label: "Analytics", to: "/workspace/analytics", icon: BarChart3, roles: ["nurse", "doctor", "admin"] },
  { label: "Admin", to: "/workspace/settings", icon: Settings, roles: ["admin"] },
];

class WorkspaceRouteBoundary extends Component<{ children: React.ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  componentDidCatch(error: Error) {
    const msg = error?.message || "";
    if (
      /Failed to fetch dynamically imported module|Importing a module script failed|Loading chunk/i.test(msg) &&
      !sessionStorage.getItem("mednex_chunk_reloaded")
    ) {
      sessionStorage.setItem("mednex_chunk_reloaded", "1");
      window.location.reload();
    }
  }
  render() {
    if (this.state.error) {
      return (
        <div role="alert" className="rounded-2xl border border-[#D5DFE5] bg-white/90 p-6 max-w-lg mx-auto mt-10 space-y-3 text-center">
          <p className="font-display text-base font-bold text-[#091C26]">This section could not be displayed</p>
          <p className="text-xs text-[#425864]">{this.state.error.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ error: null })}
            className="rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
          >
            Try Again
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export const WorkspaceLayout: React.FC<{ children?: React.ReactNode }> = ({ children }) => {
  const { session, logout, setAuthModalOpen } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const location = useLocation();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [alerts, setAlerts] = useState<EscalationAlertItem[]>([]);

  const loadAlerts = useCallback(() => {
    if (!session) {
      setAlerts([]);
      return;
    }
    api
      .get<{ unacknowledged_alerts: EscalationAlertItem[] }>("/api/queue")
      .then((res) => setAlerts(res.unacknowledged_alerts || []))
      .catch(() => {});
  }, [session]);

  useEffect(() => {
    loadAlerts();
    if (!session) return;
    const timer = setInterval(loadAlerts, 18000);
    return () => clearInterval(timer);
  }, [loadAlerts, location.pathname, session]);

  useEffect(() => {
    setMobileOpen(false);
    setNotifOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileOpen(false);
        setNotifOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const handleAck = async (alertId: number) => {
    if (!session) {
      notify("warning", "Sign in required");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.post(`/api/alerts/${alertId}/acknowledge`, { notes: "Acknowledged from workspace" });
      notify("success", "Urgent alert acknowledged");
      loadAlerts();
    } catch (err) {
      notify("error", "Unable to acknowledge", err instanceof ApiError ? err.message : undefined);
    }
  };

  const isWaitingTvActive =
    location.pathname === "/workspace/queue" && new URLSearchParams(location.search).get("view") === "tv";

  if (!session) {
    return <WorkspaceRoleGate />;
  }

  return (
    <div className="min-h-dvh w-full max-w-full overflow-x-clip relative flex glass-atmosphere-bg text-[#091C26]">
      <a href="#workspace-main" className="skip-link">
        Skip to Workspace Content
      </a>

      {/* Atmospheric Refraction Mesh Behind Frosted Glass UI */}
      <div className="fixed inset-0 z-0 pointer-events-none glass-atmosphere-bg" aria-hidden="true" />

      {/* Desktop Fixed Full-Height Sidebar */}
      <aside
        aria-label="Workspace navigation"
        className={`hidden lg:flex flex-col fixed inset-y-0 left-0 h-dvh z-30 bg-white/88 backdrop-blur-2xl border-r border-[#D5DFE5]/85 shadow-[4px_0_24px_-14px_rgba(9,28,38,0.10)] transition-[width] duration-200 ${
          collapsed ? "w-[76px]" : "w-60 xl:w-64"
        }`}
      >
        <div
          className={`relative h-16 shrink-0 flex items-center border-b border-[#D5DFE5]/75 ${
            collapsed ? "justify-center px-2" : "justify-start px-5"
          }`}
        >
          <Link to="/" title="Back to Landing Page" className="flex items-center">
            <MedNexLogo collapsed={collapsed} size="sm" />
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="absolute -right-3 top-1/2 -translate-y-1/2 h-6 w-6 rounded-full border border-[#D5DFE5] bg-white shadow-sm flex items-center justify-center text-[#425864] hover:text-[#075E63] hover:border-[#075E63] transition-colors z-40"
          >
            {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-3 py-4">
          {!collapsed && (
            <p className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-widest text-[#425864]/80">
              Workspace
            </p>
          )}
          <nav className="space-y-1">
            {NAV_ITEMS.filter((item) =>
              session ? item.roles.includes(session.role as "nurse" | "doctor" | "admin") : item.label !== "Admin",
            ).map((item) => {
              const Icon = item.icon;
              const isQueueItem = item.to === "/workspace/queue";
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) => {
                    const effectiveActive = isQueueItem ? isActive && !isWaitingTvActive : isActive;
                    return `group flex items-center ${
                      collapsed ? "justify-center px-0" : "gap-3 px-3.5"
                    } rounded-xl py-2.5 text-[13.5px] transition-all min-h-[42px] ${
                      effectiveActive
                        ? "bg-[#091C26] text-[#F8FAFC] font-semibold shadow-sm"
                        : "text-[#425864] font-medium hover:text-[#091C26] hover:bg-[#EAF6FA]/85"
                    }`;
                  }}
                >
                  {({ isActive }) => {
                    const effectiveActive = isQueueItem ? isActive && !isWaitingTvActive : isActive;
                    return (
                      <>
                        <Icon
                          className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                            effectiveActive ? "text-[#80DDD5]" : "text-[#425864] group-hover:text-[#075E63]"
                          }`}
                          aria-hidden="true"
                        />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </>
                    );
                  }}
                </NavLink>
              );
            })}
          </nav>
        </div>

        <div className="shrink-0 p-3 border-t border-[#D5DFE5]/75 space-y-1 bg-[#F8FAFC]/65">
          <Link
            to="/workspace/queue?view=tv"
            title={collapsed ? "Waiting TV" : undefined}
            className={`group flex items-center ${
              collapsed ? "justify-center px-0" : "gap-3 px-3.5"
            } rounded-xl py-2.5 text-xs font-semibold transition-all min-h-[40px] ${
              isWaitingTvActive
                ? "bg-[#075E63] text-white shadow-sm"
                : "text-[#091C26] hover:bg-[#EAF6FA]/90 hover:text-[#075E63]"
            }`}
          >
            <Tv
              className={`h-4 w-4 shrink-0 ${isWaitingTvActive ? "text-white" : "text-[#075E63]"}`}
              aria-hidden="true"
            />
            {!collapsed && <span className="truncate">Waiting TV</span>}
          </Link>
          <Link
            to="/"
            title={collapsed ? "Hospital Landing" : undefined}
            className={`flex items-center ${
              collapsed ? "justify-center px-0" : "gap-3 px-3.5"
            } rounded-xl py-2.5 text-xs font-semibold text-[#425864] hover:text-[#075E63] hover:bg-white/90 transition-colors min-h-[40px]`}
          >
            <Home className="h-4 w-4 shrink-0 text-[#075E63]" aria-hidden="true" />
            {!collapsed && <span className="truncate">Hospital Landing</span>}
          </Link>
          {!collapsed && (
            <div className="mt-2 px-3.5 py-2 rounded-xl border border-[#D5DFE5]/70 bg-white/80 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="text-[11px] font-semibold text-[#091C26] capitalize truncate">
                  {session.role === "nurse" ? "Clinician Desk" : `${session.role} Desk`}
                </p>
                <p className="text-[10px] text-[#425864]">OPD Triage Active</p>
              </div>
              <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" aria-hidden="true" />
            </div>
          )}
        </div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Mobile workspace navigation"
          className="lg:hidden fixed inset-0 z-50 flex bg-[#091C26]/35 backdrop-blur-sm"
        >
          <div className="w-72 h-full liquid-glass-solid p-4 flex flex-col justify-between border-r border-white/80">
            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-white/75 pb-3">
                <Link to="/" onClick={() => setMobileOpen(false)}>
                  <MedNexLogo size="sm" />
                </Link>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation"
                  className="h-9 w-9 rounded-full border border-white/85 bg-white flex items-center justify-center"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <nav className="space-y-1">
                {NAV_ITEMS.filter((item) =>
            session ? item.roles.includes(session.role as "nurse" | "doctor" | "admin") : item.label !== "Admin",
          ).map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      onClick={() => setMobileOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium min-h-[44px] ${
                          isActive ? "bg-[#091C26] text-white font-semibold" : "text-[#425864] hover:bg-white/80"
                        }`
                      }
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </nav>
            </div>

            <div className="space-y-1.5 pt-3 border-t border-[#D5DFE5]/75">
              <Link
                to="/workspace/queue?view=tv"
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold min-h-[40px] ${
                  isWaitingTvActive
                    ? "bg-[#075E63] text-white"
                    : "border border-[#D5DFE5] bg-white/90 text-[#091C26]"
                }`}
              >
                <Tv className={`h-4 w-4 ${isWaitingTvActive ? "text-white" : "text-[#075E63]"}`} aria-hidden="true" />
                <span>Waiting TV</span>
              </Link>
              <Link
                to="/"
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2 rounded-xl border border-[#D5DFE5] bg-white/90 px-4 py-2.5 text-xs font-semibold text-[#091C26] min-h-[40px]"
              >
                <Home className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
                <span>Hospital Landing</span>
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Main Workspace Canvas */}
      <div
        className={`flex-1 min-w-0 relative z-10 flex flex-col transition-[padding] duration-200 ${
          collapsed ? "lg:pl-[76px]" : "lg:pl-60 xl:pl-64"
        }`}
      >
        <header className="sticky top-0 z-20 h-16 shrink-0 bg-white/80 backdrop-blur-2xl border-b border-[#D5DFE5]/80 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open workspace navigation"
              className="lg:hidden h-10 w-10 rounded-full border border-white/85 bg-white/80 flex items-center justify-center text-[#091C26]"
            >
              <Menu className="h-4 w-4" />
            </button>
          </div>

          <div className="flex items-center gap-2 relative">
            {session.role === "nurse" && (
              <Link
                to="/workspace/register"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-4 py-2 text-xs font-semibold hover:bg-[#091C26] transition-colors min-h-[40px]"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>New Patient</span>
              </Link>
            )}

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-expanded={notifOpen}
                aria-label={`Urgent notifications (${alerts.length})`}
                className="relative h-10 w-10 rounded-full border border-white/85 bg-white/80 flex items-center justify-center text-[#091C26] hover:border-[#075E63]"
              >
                <Bell className="h-4 w-4" aria-hidden="true" />
                {alerts.length > 0 && (
                  <span className="absolute -top-1 -right-1 h-5 min-w-[20px] px-1 rounded-full bg-red-700 text-white text-[10px] font-bold flex items-center justify-center tabular-nums">
                    {alerts.length}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div
                  role="region"
                  aria-label="Urgent clinical alerts"
                  className="absolute right-0 mt-2 w-80 sm:w-96 liquid-glass-solid rounded-2xl p-4 z-50 space-y-3"
                >
                  <div className="flex items-center justify-between border-b border-[#D5DFE5] pb-2">
                    <span className="text-xs font-semibold text-[#091C26]">Urgent Reviews ({alerts.length})</span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs text-[#425864] hover:text-[#091C26]"
                    >
                      Close
                    </button>
                  </div>

                  {alerts.length === 0 ? (
                    <p className="text-xs text-[#425864] py-2">No unacknowledged clinical escalations.</p>
                  ) : (
                    <div className="max-h-64 overflow-y-auto space-y-2">
                      {alerts.map((al) => (
                        <div key={al.id} className="rounded-xl bg-white/85 border border-white p-3 text-xs space-y-2">
                          <p className="font-medium text-[#091C26]">{al.message}</p>
                          <div className="flex items-center justify-between gap-2">
                            {session.role === "admin" || session.role === "doctor" ? (
                              <span className="text-[11px] font-medium text-[#425864]">
                                {session.role === "doctor" ? "Read-only alert view" : "Clinician review required"}
                              </span>
                            ) : al.patient_id !== null && al.patient_id !== undefined ? (
                              <button
                                type="button"
                                onClick={() => {
                                  setNotifOpen(false);
                                  navigate(`/workspace/triage/${al.patient_id}`);
                                }}
                                className="font-semibold text-[#075E63] hover:underline"
                              >
                                Inspect Patient
                              </button>
                            ) : (
                              <button
                                type="button"
                                onClick={() => {
                                  setNotifOpen(false);
                                  navigate("/workspace/triage");
                                }}
                                className="font-semibold text-[#425864] hover:underline"
                              >
                                Sign in to Inspect
                              </button>
                            )}
                            {session.role !== "doctor" && (
                              <button
                                type="button"
                                onClick={() => handleAck(al.id)}
                                className="inline-flex items-center gap-1 rounded-full bg-[#091C26] text-white px-2.5 py-1 font-semibold"
                              >
                                <Check className="h-3 w-3" aria-hidden="true" />
                                <span>Acknowledge</span>
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {session ? (
              <div className="inline-flex items-center gap-1.5 rounded-full border border-white/85 bg-white/80 pl-3.5 pr-1.5 py-1 text-xs min-h-[40px]">
                <UserCheck className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                <span className="font-semibold text-[#091C26] capitalize">
                  {session.role === "nurse" ? "Clinician" : session.role}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    logout();
                    navigate("/workspace");
                  }}
                  title="Switch role or sign out"
                  aria-label="Switch role or sign out"
                  className="inline-flex items-center gap-1 rounded-full hover:bg-[#EAF6FA] px-2 py-1 text-[11px] font-semibold text-[#425864] hover:text-[#091C26]"
                >
                  <span>Switch</span>
                  <LogOut className="h-3 w-3" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
              >
                Sign In
              </button>
            )}
          </div>
        </header>

        <main id="workspace-main" className="flex-1 p-4 sm:p-5 lg:p-6 max-w-[1440px] w-full mx-auto overflow-x-hidden">
          <WorkspaceRouteBoundary key={location.pathname}>{children ?? <Outlet />}</WorkspaceRouteBoundary>
        </main>
      </div>

      <WorkspaceAuthModal />
    </div>
  );
};
