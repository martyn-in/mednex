import React from "react";
import { BrowserRouter, Navigate, Route, Routes, useParams } from "react-router-dom";
import { AuthProvider } from "./components/AuthContext";
import { ToastProvider } from "./components/ToastProvider";
import { WorkspaceLayout } from "./components/WorkspaceLayout";
import { LandingPage } from "./pages/LandingPage";
import { WaitingDisplayPage } from "./pages/WaitingDisplayPage";
import { DashboardPage } from "./pages/DashboardPage";
import { RegistrationPage } from "./pages/RegistrationPage";
import { TriagePage } from "./pages/TriagePage";
import { QueuePage } from "./pages/QueuePage";
import { DepartmentsPage } from "./pages/DepartmentsPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { SettingsPage } from "./pages/SettingsPage";

const LegacyTriageRedirect: React.FC = () => {
  const { patientId } = useParams<{ patientId?: string }>();
  return <Navigate to={patientId ? `/workspace/triage/${patientId}` : "/workspace/triage"} replace />;
};

export const App: React.FC = () => {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/display" element={<WaitingDisplayPage />} />
            <Route path="/about" element={<Navigate to="/" replace />} />

            <Route path="/workspace" element={<WorkspaceLayout />}>
              <Route index element={<DashboardPage />} />
              <Route path="login" element={<DashboardPage />} />
              <Route path="register" element={<RegistrationPage />} />
              <Route path="queue" element={<QueuePage />} />
              <Route path="triage" element={<TriagePage />} />
              <Route path="triage/:patientId" element={<TriagePage />} />
              <Route path="departments" element={<DepartmentsPage />} />
              <Route path="analytics" element={<AnalyticsPage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>

            <Route path="/register" element={<Navigate to="/workspace/register" replace />} />
            <Route path="/triage" element={<Navigate to="/workspace/triage" replace />} />
            <Route path="/triage/:patientId" element={<LegacyTriageRedirect />} />
            <Route path="/queue" element={<Navigate to="/workspace/queue" replace />} />
            <Route path="/departments" element={<Navigate to="/workspace/departments" replace />} />
            <Route path="/analytics" element={<Navigate to="/workspace/analytics" replace />} />
            <Route path="/settings" element={<Navigate to="/workspace/settings" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
};

export default App;
