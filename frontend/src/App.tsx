import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes, useParams } from "react-router-dom";
import { AuthProvider } from "./components/AuthContext";
import { ToastProvider } from "./components/ToastProvider";
import { WorkspaceLayout } from "./components/WorkspaceLayout";

const LandingPage = lazy(() =>
  import("./pages/LandingPage").then((m) => ({ default: m.LandingPage }))
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const RegistrationPage = lazy(() =>
  import("./pages/RegistrationPage").then((m) => ({ default: m.RegistrationPage }))
);
const TriagePage = lazy(() =>
  import("./pages/TriagePage").then((m) => ({ default: m.TriagePage }))
);
const QueuePage = lazy(() =>
  import("./pages/QueuePage").then((m) => ({ default: m.QueuePage }))
);
const DepartmentsPage = lazy(() =>
  import("./pages/DepartmentsPage").then((m) => ({ default: m.DepartmentsPage }))
);
const AnalyticsPage = lazy(() =>
  import("./pages/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage }))
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);

const PageLoader: React.FC = () => (
  <div className="min-h-[60vh] flex items-center justify-center text-sm font-medium text-[#425864]">
    Loading MedNex...
  </div>
);

const WorkspaceRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <WorkspaceLayout>
    <Suspense fallback={<PageLoader />}>{children}</Suspense>
  </WorkspaceLayout>
);

const LegacyTriageRedirect: React.FC = () => {
  const { patientId } = useParams<{ patientId?: string }>();
  return <Navigate to={patientId ? `/workspace/triage/${patientId}` : "/workspace/triage"} replace />;
};

export const App: React.FC = () => {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<PageLoader />}>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/about" element={<Navigate to="/" replace />} />

              <Route path="/workspace" element={<WorkspaceRoute><DashboardPage /></WorkspaceRoute>} />
              <Route path="/workspace/login" element={<WorkspaceRoute><DashboardPage /></WorkspaceRoute>} />
              <Route path="/workspace/register" element={<WorkspaceRoute><RegistrationPage /></WorkspaceRoute>} />
              <Route path="/workspace/queue" element={<WorkspaceRoute><QueuePage /></WorkspaceRoute>} />
              <Route path="/workspace/triage" element={<WorkspaceRoute><TriagePage /></WorkspaceRoute>} />
              <Route path="/workspace/triage/:patientId" element={<WorkspaceRoute><TriagePage /></WorkspaceRoute>} />
              <Route path="/workspace/departments" element={<WorkspaceRoute><DepartmentsPage /></WorkspaceRoute>} />
              <Route path="/workspace/analytics" element={<WorkspaceRoute><AnalyticsPage /></WorkspaceRoute>} />
              <Route path="/workspace/settings" element={<WorkspaceRoute><SettingsPage /></WorkspaceRoute>} />

              <Route path="/register" element={<Navigate to="/workspace/register" replace />} />
              <Route path="/triage" element={<Navigate to="/workspace/triage" replace />} />
              <Route path="/triage/:patientId" element={<LegacyTriageRedirect />} />
              <Route path="/queue" element={<Navigate to="/workspace/queue" replace />} />
              <Route path="/departments" element={<Navigate to="/workspace/departments" replace />} />
              <Route path="/analytics" element={<Navigate to="/workspace/analytics" replace />} />
              <Route path="/settings" element={<Navigate to="/workspace/settings" replace />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
};

export default App;
