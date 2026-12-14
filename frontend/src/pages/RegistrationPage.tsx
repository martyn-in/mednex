import React from "react";
import { useNavigate } from "react-router-dom";
import { RegistrationPanel } from "../components/workspace/RegistrationPanel";

export const RegistrationPage: React.FC = () => {
  const navigate = useNavigate();

  return (
    <div className="max-w-5xl mx-auto liquid-glass-solid rounded-[28px] p-5 sm:p-8">
      <RegistrationPanel onRegistered={(pid) => navigate(`/workspace/triage/${pid}`)} />
    </div>
  );
};
