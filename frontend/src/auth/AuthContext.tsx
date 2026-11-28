import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, setCsrfToken, setUnauthorizedHandler } from "../lib/api";

export interface User {
  id: string;
  email: string;
  display_name: string;
  is_admin: boolean;
  is_active: boolean;
  must_change_password: boolean;
  totp_enabled: boolean;
}
interface SessionResponse { user: User; csrf_token: string }
interface LoginResponse { user: User | null; csrf_token: string | null; totp_required: boolean }

interface AuthState {
  user: User | null;
  loading: boolean;
  /** Resolves with totpRequired=true when the password was right but a code is still needed (nobody is signed in yet). */
  login: (email: string, password: string, code?: string) => Promise<{ totpRequired: boolean }>;
  logout: () => Promise<void>;
  updateUser: (user: User) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setUnauthorizedHandler(() => { setCsrfToken(null); setUser(null); });
    return () => setUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    api<SessionResponse>("/api/auth/me")
      .then((s) => { setCsrfToken(s.csrf_token); setUser(s.user); })
      .catch((e) => { if (!(e instanceof ApiError) || e.status !== 401) console.error(e); })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string, code?: string) => {
    const s = await api<LoginResponse>("/api/auth/login", { method: "POST", body: { email, password, code } });
    if (s.totp_required || !s.user || !s.csrf_token) return { totpRequired: true };
    setCsrfToken(s.csrf_token);
    setUser(s.user);
    return { totpRequired: false };
  }, []);

  const logout = useCallback(async () => {
    try { await api("/api/auth/logout", { method: "POST" }); } finally {
      setCsrfToken(null);
      setUser(null);
    }
  }, []);

  const updateUser = useCallback((u: User) => setUser(u), []);

  const value = useMemo(() => ({ user, loading, login, logout, updateUser }), [user, loading, login, logout, updateUser]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
