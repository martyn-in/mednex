import React, { Suspense, lazy } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useParams } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { AuthProvider, getRoleDisplayLabel, getRoleHomePath, useAuth } from "./components/AuthContext";
import { ToastProvider } from "./components/ToastProvider";
import { WorkspaceLayout } from "./components/WorkspaceLayout";
import type { UserRole } from "./types/mednex";

const AuthPortalPage = lazy(() =>
  import("./pages/AuthPortalPage").then((m) => ({ default: m.AuthPortalPage }))
);
const NurseWorkspacePage = lazy(() =>
  import("./pages/NurseWorkspacePage").then((m) => ({ default: m.NurseWorkspacePage }))
);
const DoctorWorkspacePage = lazy(() =>
  import("./pages/DoctorWorkspacePage").then((m) => ({ default: m.DoctorWorkspacePage }))
);
const AdminWorkspacePage = lazy(() =>
  import("./pages/AdminWorkspacePage").then((m) => ({ default: m.AdminWorkspacePage }))
);
const StaffManagementPage = lazy(() =>
  import("./pages/StaffManagementPage").then((m) => ({ default: m.StaffManagementPage }))
);
const ReceptionWorkspacePage = lazy(() =>
  import("./pages/ReceptionWorkspacePage").then((m) => ({ default: m.ReceptionWorkspacePage }))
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

const WorkspaceRedirect: React.FC = () => {
  const { session, initializing } = useAuth();
  if (initializing) return <PageLoader />;
  if (!session) return <Navigate to="/" replace />;
  return <Navigate to={getRoleHomePath(session.role)} replace />;
};

const ProtectedWorkspaceRoute: React.FC<{
  allowedRoles: UserRole[];
  children: React.ReactNode;
}> = ({ allowedRoles, children }) => {
  const { session, initializing } = useAuth();

  if (initializing) return <PageLoader />;
  if (!session) {
    return <Navigate to="/" replace />;
  }

  if (!allowedRoles.includes(session.role)) {
    return (
      <WorkspaceLayout>
        <div className="max-w-lg mx-auto mt-12 liquid-glass-solid rounded-3xl p-7 text-center space-y-4">
          <div className="mx-auto h-12 w-12 rounded-2xl bg-red-50 border border-red-200 text-red-700 flex items-center justify-center">
            <ShieldAlert className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="font-display text-xl font-bold text-[#091C26]">Access Restricted for Current Role</h1>
          <p className="text-xs sm:text-sm text-[#425864]">
            Your signed-in role (<strong>{getRoleDisplayLabel(session.role)}</strong>) does not have permission to access this workspace route.
          </p>
          <Link
            to={getRoleHomePath(session.role)}
            className="inline-flex items-center justify-center rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#075E63]"
          >
            Return to My Workspace
          </Link>
        </div>
      </WorkspaceLayout>
    );
  }

  return (
    <WorkspaceLayout>
      <Suspense fallback={<PageLoader />}>{children}</Suspense>
    </WorkspaceLayout>
  );
};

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
              {/* Role Selection & Sign-In Entry Portal */}
              <Route path="/" element={<AuthPortalPage />} />
              <Route path="/login" element={<AuthPortalPage />} />

              {/* Role Home Redirect */}
              <Route path="/workspace" element={<WorkspaceRedirect />} />

              {/* Role-Specific Primary Workspaces */}
              <Route
                path="/workspace/nurse"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse"]}>
                    <NurseWorkspacePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/doctor"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["doctor"]}>
                    <DoctorWorkspacePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/admin"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]}>
                    <AdminWorkspacePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/staff"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]}>
                    <StaffManagementPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/reception"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["reception"]}>
                    <ReceptionWorkspacePage />
                  </ProtectedWorkspaceRoute>
                }
              />

              {/* Role-Authorized Functional Modules */}
              <Route
                path="/workspace/register"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "reception"]}>
                    <RegistrationPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/triage"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "doctor"]}>
                    <TriagePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/triage/:patientId"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "doctor"]}>
                    <TriagePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/queue"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "doctor", "reception", "admin"]}>
                    <QueuePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/departments"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "doctor", "reception", "admin"]}>
                    <DepartmentsPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/analytics"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]}>
                    <AnalyticsPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/settings"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]}>
                    <SettingsPage />
                  </ProtectedWorkspaceRoute>
                }
              />

              {/* Legacy Redirects */}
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
