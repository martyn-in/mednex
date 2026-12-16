import React, { Component, Suspense, lazy } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useParams } from "react-router-dom";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { AuthProvider, getRoleDisplayLabel, getRoleHomePath, useAuth } from "./components/AuthContext";
import { ToastProvider } from "./components/ToastProvider";
import { WorkspaceLayout } from "./components/WorkspaceLayout";
import { LandingPage } from "./pages/LandingPage";
import { EntryHeroPage } from "./pages/EntryHeroPage";
import { DoctorLoginPage } from "./pages/DoctorLoginPage";
import { ClinicianLoginPage } from "./pages/ClinicianLoginPage";
import { AdminLoginPage } from "./pages/AdminLoginPage";
import type { UserRole } from "./types/mednex";

class ChunkErrorBoundary extends Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  state = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || "Failed to load module." };
  }

  componentDidCatch(error: Error) {
    const msg = error?.message || "";
    const isChunkErr =
      msg.includes("Failed to fetch dynamically imported module") ||
      msg.includes("Importing a module script failed") ||
      msg.includes("Loading chunk");
    if (isChunkErr && typeof window !== "undefined") {
      const reloaded = sessionStorage.getItem("mednex_chunk_reload");
      if (!reloaded) {
        sessionStorage.setItem("mednex_chunk_reload", "1");
        window.location.reload();
      }
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-[60vh] flex items-center justify-center p-6">
          <div className="max-w-md w-full liquid-glass-solid rounded-3xl p-7 text-center space-y-4">
            <h1 className="font-display text-xl font-bold text-[#091C26]">Workspace update available</h1>
            <p className="text-xs sm:text-sm text-[#425864]">
              A newer version of MedNex was deployed. Reload once to load the updated interface.
            </p>
            <button
              type="button"
              onClick={() => {
                sessionStorage.removeItem("mednex_chunk_reload");
                window.location.reload();
              }}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#075E63]"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Reload MedNex</span>
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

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
  if (!session) return <Navigate to="/portal" replace />;
  return <Navigate to={getRoleHomePath(session.role)} replace />;
};

const AdminOrReceptionWorkspace: React.FC = () => {
  const { session } = useAuth();
  if (session?.role === "reception") {
    return <ReceptionWorkspacePage />;
  }
  return <AdminWorkspacePage />;
};

const ProtectedWorkspaceRoute: React.FC<{
  allowedRoles: UserRole[];
  unauthRedirect?: string;
  children: React.ReactNode;
}> = ({ allowedRoles, unauthRedirect = "/portal", children }) => {
  const { session, initializing } = useAuth();

  if (initializing) return <PageLoader />;
  if (!session) {
    return <Navigate to={unauthRedirect} replace />;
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
          <ChunkErrorBoundary>
            <Suspense fallback={<PageLoader />}>
              <Routes>
              {/* Restored Interactive WebGL Landing Experience + Role Portal & Login Routes */}
              <Route path="/" element={<LandingPage />} />
              <Route path="/portal" element={<EntryHeroPage />} />
              <Route path="/login" element={<Navigate to="/portal" replace />} />
              <Route path="/login/doctor" element={<DoctorLoginPage />} />
              <Route path="/login/clinician" element={<ClinicianLoginPage />} />
              <Route path="/login/admin" element={<AdminLoginPage />} />

              {/* Primary Role Workspaces */}
              <Route
                path="/doctor"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["doctor"]} unauthRedirect="/login/doctor">
                    <DoctorWorkspacePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/clinician"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse"]} unauthRedirect="/login/clinician">
                    <NurseWorkspacePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/admin"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin", "reception"]} unauthRedirect="/login/admin">
                    <AdminOrReceptionWorkspace />
                  </ProtectedWorkspaceRoute>
                }
              />

              {/* Workspace Redirect & Alias Routes */}
              <Route path="/workspace" element={<WorkspaceRedirect />} />
              <Route path="/workspace/doctor" element={<Navigate to="/doctor" replace />} />
              <Route path="/workspace/nurse" element={<Navigate to="/clinician" replace />} />
              <Route path="/workspace/admin" element={<Navigate to="/admin" replace />} />
              <Route path="/workspace/reception" element={<Navigate to="/admin" replace />} />

              {/* Shared Authorized Clinical & Operational Modules */}
              <Route
                path="/workspace/staff"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]} unauthRedirect="/login/admin">
                    <StaffManagementPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/register"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "reception"]} unauthRedirect="/login/clinician">
                    <RegistrationPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/triage"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "doctor"]} unauthRedirect="/login/clinician">
                    <TriagePage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/triage/:patientId"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["nurse", "doctor"]} unauthRedirect="/login/clinician">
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
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]} unauthRedirect="/login/admin">
                    <AnalyticsPage />
                  </ProtectedWorkspaceRoute>
                }
              />
              <Route
                path="/workspace/settings"
                element={
                  <ProtectedWorkspaceRoute allowedRoles={["admin"]} unauthRedirect="/login/admin">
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
          </ChunkErrorBoundary>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
};

export default App;
