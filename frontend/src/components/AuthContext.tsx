import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getStoredSession, storeSession } from "../lib/api";
import type { AuthSession, PortalType, UserRole } from "../types/mednex";

export interface LoginPayload {
  identifier: string;
  password: string;
  organization?: string;
  portal?: PortalType;
}

interface AuthContextValue {
  session: AuthSession | null;
  initializing: boolean;
  login: (payload: LoginPayload) => Promise<AuthSession>;
  demoLogin: (portal: UserRole, organization?: string) => Promise<AuthSession>;
  logout: () => void;
  authModalOpen: boolean;
  setAuthModalOpen: (v: boolean) => void;
}

export function getRoleHomePath(role: UserRole): string {
  switch (role) {
    case "nurse":
      return "/workspace/nurse";
    case "doctor":
      return "/workspace/doctor";
    case "admin":
      return "/workspace/admin";
    case "reception":
      return "/workspace/reception";
    default:
      return "/";
  }
}

export function getRoleDisplayLabel(role: UserRole): string {
  switch (role) {
    case "nurse":
      return "Clinician / Triage Nurse";
    case "doctor":
      return "Doctor";
    case "admin":
      return "Hospital Administrator";
    case "reception":
      return "Reception Staff";
    default:
      return role;
  }
}

const AuthContext = createContext<AuthContextValue>({
  session: null,
  initializing: false,
  login: async () => {
    throw new Error("AuthProvider not mounted");
  },
  demoLogin: async () => {
    throw new Error("AuthProvider not mounted");
  },
  logout: () => {},
  authModalOpen: false,
  setAuthModalOpen: () => {},
});

export const useAuth = () => useContext(AuthContext);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<AuthSession | null>(() => getStoredSession());
  const [initializing, setInitializing] = useState<boolean>(() => Boolean(getStoredSession()));
  const [authModalOpen, setAuthModalOpen] = useState(false);

  useEffect(() => {
    if (!session) {
      setInitializing(false);
      return;
    }
    api
      .get<Omit<AuthSession, "access_token">>("/api/auth/me")
      .then((me) => {
        setSession((prev) => {
          if (!prev) return null;
          const updated: AuthSession = { ...prev, ...me };
          storeSession(updated);
          return updated;
        });
      })
      .catch(() => {
        storeSession(null);
        setSession(null);
      })
      .finally(() => setInitializing(false));
  }, []);

  const login = useCallback(async ({ identifier, password, organization, portal }: LoginPayload) => {
    const res = await api.post<AuthSession>("/api/auth/login", {
      identifier,
      password,
      organization,
      portal,
    });
    storeSession(res);
    setSession(res);
    setAuthModalOpen(false);
    return res;
  }, []);

  const demoLogin = useCallback(async (portal: UserRole, organization?: string) => {
    const res = await api.post<AuthSession>("/api/auth/demo-login", {
      portal,
      organization,
    });
    storeSession(res);
    setSession(res);
    setAuthModalOpen(false);
    return res;
  }, []);

  const logout = useCallback(() => {
    if (getStoredSession()) {
      api.post("/api/auth/logout", {}).catch(() => {});
    }
    storeSession(null);
    setSession(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{ session, initializing, login, demoLogin, logout, authModalOpen, setAuthModalOpen }}
    >
      {children}
    </AuthContext.Provider>
  );
};
