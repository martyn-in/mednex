import React from "react";
import { useNavigate } from "react-router-dom";
import { RegistrationPanel, type RegisteredPatientResponse } from "../components/workspace/RegistrationPanel";

export const RegistrationPage: React.FC = () => {
  const navigate = useNavigate();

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
