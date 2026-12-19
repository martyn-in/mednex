import React from "react";
import { ShieldAlert } from "lucide-react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../components/AuthContext";
import { TriagePanel } from "../components/workspace/TriagePanel";
import type { RegisteredPatientResponse } from "../components/workspace/RegistrationPanel";

export const TriagePage: React.FC = () => {
  const { patientId } = useParams<{ patientId?: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const { session } = useAuth();
  const parsedId = patientId ? Number(patientId) : null;
  const routeState = (location.state || {}) as { registeredPayload?: RegisteredPatientResponse };

  if (session?.role === "admin") {
    return (
      <div className="max-w-lg mx-auto liquid-glass-solid rounded-[28px] p-8 text-center space-y-4">
        <div className="h-12 w-12 rounded-2xl bg-[#EAF6FA] border border-[#D5DFE5] flex items-center justify-center mx-auto">
          <ShieldAlert className="h-6 w-6 text-[#075E63]" aria-hidden="true" />
        </div>
        <h1 className="font-display text-xl font-bold text-[#091C26]">Clinician Access Only</h1>
        <p className="text-sm text-[#425864]">
          Only Clinicians (nurses/doctors) can assess or review patient triage priorities. Administrators have read-only queue monitoring.
        </p>
        <div className="flex items-center justify-center gap-2 pt-2">
          <button
            type="button"
            onClick={() => navigate("/workspace/queue")}
            className="rounded-full border border-[#D5DFE5] bg-white px-5 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
          >
            View Patient Queue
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

  return (
    <div className="liquid-glass-solid rounded-[28px] p-5 sm:p-8">
      <TriagePanel
        selectedPatientId={parsedId && !Number.isNaN(parsedId) ? parsedId : null}
        initialRegisteredPayload={routeState.registeredPayload ?? null}
        onSelectPatientId={(id) => navigate(`/workspace/triage/${id}`, { replace: true })}
        onReviewCompleted={() => {}}
      />
    </div>
  );
};
