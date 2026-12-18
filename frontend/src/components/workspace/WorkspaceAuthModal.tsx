import React, { useEffect, useState } from "react";
import { ShieldCheck, X } from "lucide-react";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";

export const WorkspaceAuthModal: React.FC = () => {
  const { authModalOpen, setAuthModalOpen, login } = useAuth();
  const { notify } = useToast();

  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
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
      const res = await login(username.trim(), password);
      notify("success", `Signed in as ${res.full_name}`, `Role: ${res.role}`);
      setPassword("");
    } catch {
      notify("error", "Sign-in failed", "Verify your staff username and password.");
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
                Administrator Sign-In
              </h2>
              <p className="text-xs text-[#425864]">Admin authentication required for system settings, exports, and rule updates</p>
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
            <label htmlFor="auth-user" className="block text-xs font-semibold text-[#091C26] mb-1">
              Staff Username
            </label>
            <input
              id="auth-user"
              type="text"
              required
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter assigned username"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3.5 py-2.5 text-sm min-h-[44px]"
            />
          </div>
          <div>
            <label htmlFor="auth-pass" className="block text-xs font-semibold text-[#091C26] mb-1">
              Password
            </label>
            <input
              id="auth-pass"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white/90 px-3.5 py-2.5 text-sm min-h-[44px]"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-full bg-[#091C26] text-white py-2.5 text-sm font-semibold hover:bg-[#075E63] min-h-[44px]"
          >
            {busy ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
};
