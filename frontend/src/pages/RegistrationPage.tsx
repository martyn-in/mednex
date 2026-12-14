import React from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../components/AuthContext";
import { RegistrationPanel } from "../components/workspace/RegistrationPanel";

export const RegistrationPage: React.FC = () => {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { session } = useAuth();

  const rawId = params.get("patientId");
  const existingPatientId = rawId && !Number.isNaN(Number(rawId)) ? Number(rawId) : null;

  return (
    <div className="max-w-5xl mx-auto liquid-glass-solid rounded-[28px] p-5 sm:p-8">
      <RegistrationPanel
        existingPatientId={existingPatientId}
        onRegistered={(pid) => {
          if (session?.role === "reception") {
            navigate("/workspace/reception");
          } else {
            navigate(`/workspace/triage/${pid}`);
          }
        }}
      />
    </div>
  );
};
