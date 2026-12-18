import React from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { TriagePanel } from "../components/workspace/TriagePanel";
import type { RegisteredPatientResponse } from "../components/workspace/RegistrationPanel";

export const TriagePage: React.FC = () => {
  const { patientId } = useParams<{ patientId?: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const parsedId = patientId ? Number(patientId) : null;
  const routeState = (location.state || {}) as { registeredPayload?: RegisteredPatientResponse };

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
