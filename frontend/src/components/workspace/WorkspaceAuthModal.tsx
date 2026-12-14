import React, { useEffect, useState } from "react";
import { Eye, EyeOff, ShieldCheck, X } from "lucide-react";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";
import { ApiError } from "../../lib/api";

export const WorkspaceAuthModal: React.FC = () => {
  const { authModalOpen, setAuthModalOpen, login, demoLogin } = useAuth();
  const { notify } = useToast();

  const [organization, setOrganization] = useState("MedNex General Hospital");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!authModalOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setAuthModalOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [authModalOpen, setAuthModalOpen]);

  if (!authModalOpen) return null;

  const handleManual = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await login({ identifier: identifier.trim(), password, organization: organization.trim() });
      notify("success", `Signed in as ${res.full_name}`, `Role: ${res.role}`);
      setPassword("");
    } catch (err) {
      notify("error", "Sign-in failed", err instanceof ApiError ? err.message : "Verify credentials.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-[#091C26]/35 backdrop-blur-md"
    >
      <div className="liquid-glass-solid rounded-3xl max-w-md w-full p-6 sm:p-7 space-y-5">
        <div className="flex items-start justify-between gap-3 border-b border-[#D5DFE5] pb-4">
          <div className="flex items-center gap-2.5">
            <span className="h-9 w-9 rounded-full bg-[#EAF6FA] text-[#075E63] flex items-center justify-center">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <h2 id="auth-modal-title" className="font-display text-lg font-bold text-[#091C26]">
                Switch Staff Account
              </h2>
              <p className="text-xs text-[#425864]">Verify credentials or switch demo role</p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setAuthModalOpen(false)}
            aria-label="Close sign-in dialog"
            className="h-9 w-9 rounded-full border border-[#D5DFE5] bg-white flex items-center justify-center text-[#091C26]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleManual} className="space-y-3.5">
          <div>
            <label htmlFor="auth-org" className="block text-xs font-semibold text-[#091C26] mb-1">
              Hospital / Organization
            </label>
            <input
              id="auth-org"
              type="text"
              required
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3.5 py-2.5 text-sm min-h-[44px]"
            />
          </div>
          <div>
            <label htmlFor="auth-user" className="block text-xs font-semibold text-[#091C26] mb-1">
              Staff ID, Email, or Username
            </label>
            <input
              id="auth-user"
              type="text"
              required
              autoComplete="username"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="Enter assigned Staff ID or email"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3.5 py-2.5 text-sm min-h-[44px]"
            />
          </div>
          <div>
            <label htmlFor="auth-pass" className="block text-xs font-semibold text-[#091C26] mb-1">
              Password
            </label>
            <div className="relative">
              <input
                id="auth-pass"
                type={showPass ? "text" : "password"}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 pl-3.5 pr-10 py-2.5 text-sm min-h-[44px]"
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
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-full bg-[#091C26] text-white py-2.5 text-sm font-semibold hover:bg-[#075E63] min-h-[44px]"
          >
            {busy ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="pt-3 border-t border-[#D5DFE5] space-y-2">
          <p className="text-[11px] font-semibold text-[#425864]">Quick Demo Switch (Synthetic Only)</p>
          <div className="grid grid-cols-2 gap-2">
            {(["nurse", "doctor", "admin", "reception"] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => demoLogin(r).catch(() => notify("error", "Demo unavailable"))}
                className="rounded-xl border border-[#D5DFE5] bg-white/90 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] capitalize"
              >
                Demo {r}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
