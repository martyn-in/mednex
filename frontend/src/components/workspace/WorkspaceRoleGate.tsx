import React, { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, ClipboardPlus, Lock, ShieldCheck, UserCog } from "lucide-react";
import { MedNexLogo } from "../MedNexLogo";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";

export const WorkspaceRoleGate: React.FC = () => {
  const { login, enterClinicianWorkspace } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const location = useLocation();

  const [clinicianBusy, setClinicianBusy] = useState(false);
  const [adminOpen, setAdminOpen] = useState(false);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [adminBusy, setAdminBusy] = useState(false);
  const passwordInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (adminOpen) {
      setTimeout(() => passwordInputRef.current?.focus(), 40);
    }
  }, [adminOpen]);

  const handleOpenClinician = async () => {
    setClinicianBusy(true);
    try {
      await enterClinicianWorkspace();
      notify("success", "Clinician Workspace ready", "Patient registration, voice triage & queue unlocked.");
      if (location.pathname === "/workspace" || location.pathname === "/workspace/login") {
        navigate("/workspace/register", { replace: true });
      }
    } catch {
      notify("error", "Unable to open Clinician workspace", "Please retry in a moment.");
    } finally {
      setClinicianBusy(false);
    }
  };

  const handleAdminSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setAdminBusy(true);
    try {
      const res = await login(username.trim(), password);
      notify("success", `Signed in as ${res.full_name}`, `Role: ${res.role}`);
      setPassword("");
      if (location.pathname === "/workspace" || location.pathname === "/workspace/login") {
        navigate("/workspace/settings", { replace: true });
      }
    } catch {
      notify("error", "Admin sign-in failed", "Verify your administrator username and password.");
    } finally {
      setAdminBusy(false);
    }
  };

  return (
    <div className="min-h-screen relative glass-atmosphere-bg text-[#091C26] flex flex-col justify-center p-4 sm:p-8">
      <div className="max-w-2xl w-full mx-auto liquid-glass-solid rounded-[32px] p-6 sm:p-10 space-y-8 shadow-xl border border-white/85">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D5DFE5]/70 pb-5">
          <MedNexLogo size="md" />
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white/85 px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[38px]"
          >
            <ArrowLeft className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
            <span>Hospital Landing</span>
          </Link>
        </div>

        <div className="text-center space-y-2">
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#075E63]">
            Workspace Entry
          </p>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">
            Select Your Role
          </h1>
          <p className="text-xs sm:text-sm text-[#425864] max-w-md mx-auto">
            Enter the Clinician workspace directly with one click, or sign in as Administrator below.
          </p>
        </div>

        {/* Direct One-Click Clinician Entry Card (No login details required) */}
        <button
          type="button"
          disabled={clinicianBusy}
          onClick={handleOpenClinician}
          className="w-full text-left rounded-3xl p-6 sm:p-7 transition-all border border-[#075E63]/35 bg-white/90 hover:bg-white hover:border-[#075E63] hover:shadow-md group disabled:opacity-60"
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-start gap-4">
              <span className="h-14 w-14 rounded-2xl bg-[#EAF6FA] text-[#075E63] flex items-center justify-center shrink-0">
                <ClipboardPlus className="h-7 w-7" aria-hidden="true" />
              </span>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="font-display text-xl sm:text-2xl font-bold text-[#091C26]">
                    Clinician
                  </h2>
                  <span className="rounded-full bg-[#EAF6FA] text-[#075E63] px-2.5 py-0.5 text-[11px] font-semibold">
                    Instant Access
                  </span>
                </div>
                <p className="text-xs sm:text-sm font-medium text-[#075E63] mt-0.5">
                  OPD Triage, Patient Registration &amp; Queue Desk
                </p>
                <p className="text-xs text-[#425864] mt-2 leading-relaxed max-w-lg">
                  Register walk-in patients with voice complaint input, inspect deterministic safety rules and AI triage priority, manage OPD queues, and review analytics.
                </p>
              </div>
            </div>

            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs sm:text-sm font-semibold group-hover:bg-[#075E63] transition-colors shrink-0 min-h-[42px]">
              <span>{clinicianBusy ? "Opening..." : "Open Clinician"}</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
        </button>

        {/* Bottom Administrator Login Section */}
        <div className="pt-4 border-t border-[#D5DFE5]/80 space-y-4">
          <button
            type="button"
            onClick={() => setAdminOpen((v) => !v)}
            aria-expanded={adminOpen}
            className={`w-full rounded-2xl border px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 transition-colors ${
              adminOpen
                ? "border-[#091C26] bg-[#091C26] text-white"
                : "border-[#D5DFE5] bg-white/75 text-[#091C26] hover:border-[#075E63]"
            }`}
          >
            <div className="flex items-center gap-3 text-left">
              <span
                className={`h-9 w-9 rounded-xl flex items-center justify-center shrink-0 ${
                  adminOpen ? "bg-white/15 text-white" : "bg-[#EAF6FA] text-[#075E63]"
                }`}
              >
                <UserCog className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <p className="text-sm font-bold">Admin Login</p>
                <p className={`text-[11px] ${adminOpen ? "text-white/75" : "text-[#425864]"}`}>
                  System Configuration, Departments, Official Evaluation Import &amp; Audit Logs
                </p>
              </div>
            </div>
            <span
              className={`rounded-full px-3.5 py-1.5 text-xs font-semibold ${
                adminOpen
                  ? "bg-white text-[#091C26]"
                  : "border border-[#D5DFE5] bg-white text-[#091C26]"
              }`}
            >
              {adminOpen ? "Hide Admin Form" : "Admin Sign-In"}
            </span>
          </button>

          {adminOpen && (
            <form
              onSubmit={handleAdminSignIn}
              aria-label="Administrator Sign-In Form"
              className="rounded-3xl border border-[#091C26]/20 bg-white/95 p-5 sm:p-6 space-y-4 shadow-sm"
            >
              <div className="flex items-center gap-2.5 border-b border-[#D5DFE5]/70 pb-3">
                <span className="h-8 w-8 rounded-full bg-[#091C26] text-white flex items-center justify-center">
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-sm font-bold text-[#091C26]">Administrator Credentials</p>
                  <p className="text-[11px] text-[#425864]">Protected hospital administration access</p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label htmlFor="gate-admin-user" className="block text-xs font-semibold text-[#091C26] mb-1">
                    Admin Username
                  </label>
                  <input
                    id="gate-admin-user"
                    type="text"
                    required
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="admin"
                    className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2.5 text-sm min-h-[44px]"
                  />
                </div>

                <div>
                  <label htmlFor="gate-admin-pass" className="block text-xs font-semibold text-[#091C26] mb-1">
                    Password
                  </label>
                  <input
                    ref={passwordInputRef}
                    id="gate-admin-pass"
                    type="password"
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter admin password"
                    className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2.5 text-sm min-h-[44px]"
                  />
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={adminBusy}
                  className="inline-flex items-center gap-2 rounded-full bg-[#091C26] text-white px-6 py-2.5 text-sm font-semibold hover:bg-[#075E63] transition-colors min-h-[44px] disabled:opacity-60"
                >
                  <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{adminBusy ? "Signing in..." : "Sign In as Admin"}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
