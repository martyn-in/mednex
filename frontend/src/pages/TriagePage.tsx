import React from "react";
import { useNavigate, useParams } from "react-router-dom";
import { TriagePanel } from "../components/workspace/TriagePanel";

export const TriagePage: React.FC = () => {
  const { patientId } = useParams<{ patientId?: string }>();
  const navigate = useNavigate();
  const parsedId = patientId ? Number(patientId) : null;

  return (
    <div className="liquid-glass-solid rounded-[28px] p-5 sm:p-8">
      <TriagePanel
        selectedPatientId={parsedId && !Number.isNaN(parsedId) ? parsedId : null}
        onSelectPatientId={(id) => navigate(`/workspace/triage/${id}`, { replace: true })}
        onReviewCompleted={() => {}}
      />
    </div>
  );
};
