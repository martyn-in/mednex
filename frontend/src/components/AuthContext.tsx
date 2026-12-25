import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getStoredSession, storeSession } from "../lib/api";
import type { AuthSession, UserRole } from "../types/mednex";

interface AuthContextValue {
  session: AuthSession | null;
  login: (username: string, password: string) => Promise<AuthSession>;
  enterClinicianWorkspace: () => Promise<AuthSession>;
  enterDoctorWorkspace: () => Promise<AuthSession>;
  logout: () => void;
  authModalOpen: boolean;
  setAuthModalOpen: (v: boolean) => void;
}

const AuthContext = createContext<AuthContextValue>({
  session: null,
  login: async () => {
    throw new Error("AuthProvider not mounted");
  },
  enterClinicianWorkspace: async () => {
    throw new Error("AuthProvider not mounted");
  },
  enterDoctorWorkspace: async () => {
    throw new Error("AuthProvider not mounted");
  },
  logout: () => {},
  authModalOpen: false,
  setAuthModalOpen: () => {},
});

export const useAuth = () => useContext(AuthContext);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<AuthSession | null>(() => getStoredSession());
  const [authModalOpen, setAuthModalOpen] = useState(false);

  useEffect(() => {
    if (!session) return;
    api
      .get<{ username: string; role: UserRole; full_name: string }>("/api/auth/me")
      .catch(() => {
        storeSession(null);
        setSession(null);
      });
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.post<AuthSession>("/api/auth/login", { username, password });
    storeSession(res);
    setSession(res);
    setAuthModalOpen(false);
    return res;
  }, []);

  const enterClinicianWorkspace = useCallback(async () => {
    const res = await api.post<AuthSession>("/api/auth/clinician-session", {});
    storeSession(res);
    setSession(res);
    setAuthModalOpen(false);
    return res;
  }, []);

  const enterDoctorWorkspace = useCallback(async () => {
    const res = await api.post<AuthSession>("/api/auth/doctor-session", {});
    storeSession(res);
    setSession(res);
    setAuthModalOpen(false);
    return res;
  }, []);

  const logout = useCallback(() => {
    void api.post("/api/auth/logout", {}).catch(() => {});
    storeSession(null);
    setSession(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{ session, login, enterClinicianWorkspace, enterDoctorWorkspace, logout, authModalOpen, setAuthModalOpen }}
    >
      {children}
    </AuthContext.Provider>
  );
};
