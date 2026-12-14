import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Building2,
  Check,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Plus,
  Settings,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  UserCheck,
  UserPlus,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { MedNexLogo } from "./MedNexLogo";
import { getRoleDisplayLabel, getRoleHomePath, useAuth } from "./AuthContext";
import { useToast } from "./ToastProvider";
import { WorkspaceAuthModal } from "./workspace/WorkspaceAuthModal";
import type { EscalationAlertItem, UserRole } from "../types/mednex";

interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  end?: boolean;
}

const ROLE_NAV_ITEMS: Record<UserRole, NavItem[]> = {
  nurse: [
    { label: "Triage Desk", to: "/workspace/nurse", icon: Stethoscope, end: true },
    { label: "Intake & Vitals", to: "/workspace/register", icon: UserPlus },
    { label: "AI Assessments", to: "/workspace/triage", icon: Activity },
    { label: "OPD Queue", to: "/workspace/queue", icon: ListChecks },
    { label: "Departments", to: "/workspace/departments", icon: Building2 },
  ],
  doctor: [
    { label: "Doctor Console", to: "/workspace/doctor", icon: Activity, end: true },
    { label: "Department Queue", to: "/workspace/queue", icon: ListChecks },
    { label: "Patient Assessment", to: "/workspace/triage", icon: Stethoscope },
    { label: "Departments", to: "/workspace/departments", icon: Building2 },
  ],
  admin: [
    { label: "Hospital Overview", to: "/workspace/admin", icon: LayoutDashboard, end: true },
    { label: "Departments", to: "/workspace/departments", icon: Building2 },
    { label: "Staff & Roles", to: "/workspace/staff", icon: Users },
    { label: "Analytics & AI Eval", to: "/workspace/analytics", icon: BarChart3 },
    { label: "Audit & Settings", to: "/workspace/settings", icon: Settings },
  ],
  reception: [
    { label: "Reception Desk", to: "/workspace/reception", icon: ClipboardList, end: true },
    { label: "Register & Token", to: "/workspace/register", icon: UserPlus },
    { label: "OPD Queue Status", to: "/workspace/queue", icon: ListChecks },
    { label: "Departments", to: "/workspace/departments", icon: Building2 },
  ],
};

export const WorkspaceLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { session, logout, setAuthModalOpen } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const location = useLocation();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [alerts, setAlerts] = useState<EscalationAlertItem[]>([]);

  const isClinical = session?.role === "nurse" || session?.role === "doctor";
  const canRegisterPatient = session?.role === "nurse" || session?.role === "reception";

  const navItems = useMemo(
    () => (session ? ROLE_NAV_ITEMS[session.role] || [] : []),
    [session]
  );

  const loadAlerts = useCallback(() => {
    if (!session || !isClinical) {
      setAlerts([]);
      return;
    }
    api
      .get<{ unacknowledged_alerts: EscalationAlertItem[] }>("/api/queue")
      .then((res) => setAlerts(res.unacknowledged_alerts || []))
      .catch(() => {});
  }, [session, isClinical]);

  useEffect(() => {
    loadAlerts();
    if (!isClinical) return;
    const timer = setInterval(loadAlerts, 18000);
    return () => clearInterval(timer);
  }, [loadAlerts, isClinical, location.pathname]);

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

  const handleSignOut = () => {
    logout();
    notify("info", "Signed out cleanly");
    navigate("/", { replace: true });
  };

  const homePath = session ? getRoleHomePath(session.role) : "/";

  return (
    <div className="min-h-screen relative flex glass-atmosphere-bg text-[#091C26]">
      <a href="#workspace-main" className="skip-link">
        Skip to Workspace Content
      </a>

      <div className="fixed inset-0 z-0 pointer-events-none glass-atmosphere-bg" aria-hidden="true" />

      {/* Desktop Collapsible Liquid Glass Sidebar */}
      <aside
        aria-label="Role Workspace Navigation"
        className={`hidden lg:flex flex-col sticky top-0 h-screen z-30 liquid-glass-solid border-r border-white/80 transition-all duration-200 ${
          collapsed ? "w-20" : "w-64"
        }`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-white/75">
          <Link to={homePath} title="Workspace Home" className="flex items-center">
            <MedNexLogo collapsed={collapsed} size="sm" />
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="h-8 w-8 rounded-full border border-white/85 bg-white/80 flex items-center justify-center text-[#425864] hover:text-[#091C26]"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {!collapsed && session && (
          <div className="px-4 py-3 border-b border-white/75 space-y-1.5">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#075E63]">
              {getRoleDisplayLabel(session.role)}
            </p>
            <p className="text-xs font-bold text-[#091C26] truncate">{session.full_name}</p>
            <p className="text-[11px] text-[#425864] truncate">
              {session.staff_id || session.username} · {session.organization}
            </p>
            {session.role === "doctor" && session.assigned_departments.length > 0 && (
              <p className="text-[11px] text-[#075E63] font-medium truncate">
                Assigned: {session.assigned_departments.join(", ")}
              </p>
            )}
          </div>
        )}

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium transition-colors min-h-[44px] ${
                    isActive
                      ? "bg-[#091C26] text-[#F8FAFC] font-semibold shadow-sm"
                      : "text-[#425864] hover:text-[#091C26] hover:bg-white/75"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-white/75 space-y-1.5">
          {!collapsed && session?.is_demo_account && (
            <div className="rounded-xl bg-[#EAF6FA] border border-[#80DDD5] px-3 py-2 text-[11px] text-[#075E63] font-semibold flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Demo Mode · Synthetic Data</span>
            </div>
          )}
          <button
            type="button"
            onClick={handleSignOut}
            className="w-full flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-xs font-semibold text-[#091C26] hover:bg-white/80 min-h-[40px]"
          >
            <LogOut className="h-4 w-4 shrink-0 text-[#075E63]" aria-hidden="true" />
            {!collapsed && <span>Sign Out &amp; Switch Role</span>}
          </button>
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
                <Link to={homePath} onClick={() => setMobileOpen(false)}>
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

              {session && (
                <div className="rounded-2xl bg-white/80 border border-white p-3 text-xs space-y-0.5">
                  <p className="font-bold text-[#091C26]">{session.full_name}</p>
                  <p className="text-[#075E63] font-semibold">{getRoleDisplayLabel(session.role)}</p>
                  <p className="text-[11px] text-[#425864]">{session.organization}</p>
                </div>
              )}

              <nav className="space-y-1">
                {navItems.map((item) => {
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
                      <Icon className="h-4 w-4 shrink-0" aria-hidden />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </nav>
            </div>

            <button
              type="button"
              onClick={handleSignOut}
              className="flex items-center gap-2 rounded-2xl border border-white/85 bg-white/85 px-4 py-2.5 text-xs font-semibold text-[#091C26]"
            >
              <LogOut className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      )}

      {/* Main Workspace Canvas */}
      <div className="flex-1 min-w-0 relative z-10 flex flex-col">
        <header className="sticky top-0 z-20 h-16 liquid-glass-solid border-b border-white/80 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open workspace navigation"
              className="lg:hidden h-10 w-10 rounded-full border border-white/85 bg-white/80 flex items-center justify-center text-[#091C26] shrink-0"
            >
              <Menu className="h-4 w-4" />
            </button>
            {session && (
              <div className="hidden sm:flex items-center gap-2 text-xs min-w-0">
                <ShieldCheck className="h-4 w-4 text-[#075E63] shrink-0" aria-hidden="true" />
                <span className="font-semibold text-[#091C26] truncate">{session.organization}</span>
                {session.is_demo_account && (
                  <span className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] px-2.5 py-0.5 text-[11px] font-semibold text-[#075E63] shrink-0">
                    Isolated Synthetic Demo
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 relative">
            {canRegisterPatient && (
              <Link
                to="/workspace/register"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-4 py-2 text-xs font-semibold hover:bg-[#091C26] transition-colors min-h-[40px]"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{session?.role === "reception" ? "Register & Token" : "New Patient"}</span>
              </Link>
            )}

            {isClinical && (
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
                              {al.patient_id && (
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
                              )}
                              <button
                                type="button"
                                onClick={() => handleAck(al.id)}
                                className="inline-flex items-center gap-1 rounded-full bg-[#091C26] text-white px-2.5 py-1 font-semibold ml-auto"
                              >
                                <Check className="h-3 w-3" aria-hidden="true" />
                                <span>Acknowledge</span>
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {session && (
              <div className="inline-flex items-center gap-1.5 rounded-full border border-white/85 bg-white/80 pl-3.5 pr-1.5 py-1 text-xs min-h-[40px]">
                <UserCheck className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                <span className="font-semibold text-[#091C26] capitalize">{session.role}</span>
                <button
                  type="button"
                  onClick={handleSignOut}
                  aria-label="Sign out"
                  title="Sign Out"
                  className="h-7 w-7 rounded-full hover:bg-[#EAF6FA] flex items-center justify-center text-[#425864]"
                >
                  <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
        </header>

        <main id="workspace-main" className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>

      <WorkspaceAuthModal />
    </div>
  );
};
