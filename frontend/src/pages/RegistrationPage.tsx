import React from "react";
import { ShieldAlert } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../components/AuthContext";
import { RegistrationPanel, type RegisteredPatientResponse } from "../components/workspace/RegistrationPanel";

export const RegistrationPage: React.FC = () => {
  const navigate = useNavigate();
  const { session } = useAuth();

  if (session?.role === "admin") {
    return (
      <div className="max-w-lg mx-auto liquid-glass-solid rounded-[28px] p-8 text-center space-y-4">
        <div className="h-12 w-12 rounded-2xl bg-[#EAF6FA] border border-[#D5DFE5] flex items-center justify-center mx-auto">
          <ShieldAlert className="h-6 w-6 text-[#075E63]" aria-hidden="true" />
        </div>
        <h1 className="font-display text-xl font-bold text-[#091C26]">Clinician Access Only</h1>
        <p className="text-sm text-[#425864]">
          Only Clinicians can register new walk-in patients. Administrators manage departments, staffing, settings, and audit logs.
        </p>
        <div className="flex items-center justify-center gap-2 pt-2">
          <button
            type="button"
            onClick={() => navigate("/workspace")}
            className="rounded-full border border-[#D5DFE5] bg-white px-5 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
          >
            Back to Overview
          </button>
          <button
            type="button"
            onClick={() => navigate("/workspace/settings")}
            className="rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[40px]"
          >
            Open Admin
          </button>
        </div>
      </div>
    );
  }

  const handleRegistered = (pid: number, payload?: RegisteredPatientResponse) => {
    navigate(`/workspace/triage/${pid}`, {
      state: payload ? { registeredPayload: payload } : undefined,
    });
  };

  return (
    <div className="max-w-5xl mx-auto liquid-glass-solid rounded-[28px] p-5 sm:p-8">
      <RegistrationPanel onRegistered={handleRegistered} />
    </div>
  );
};
