import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { authApi, configureApiAuth, type AuthMeResponse } from "../api";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  status: AuthStatus;
  profile: AuthMeResponse | null;
  sessionExpiredNotice: boolean;
  login: (identity: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  hasPermission: (code: string) => boolean;
  hasAnyPermission: (codes: string[]) => boolean;
  clearSessionExpiredNotice: () => void;
}

const TOKEN_STORAGE_KEY = "sk_gov360_access_token";

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredToken(token: string | null): void {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

function readJwtExpiryMs(token: string): number | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const payload = JSON.parse(atob(padded)) as { exp?: unknown };
    return typeof payload.exp === "number" ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(readStoredToken);
  const [profile, setProfile] = useState<AuthMeResponse | null>(null);
  const [status, setStatus] = useState<AuthStatus>(() =>
    readStoredToken() ? "loading" : "unauthenticated",
  );
  const [sessionExpiredNotice, setSessionExpiredNotice] = useState(false);
  const tokenRef = useRef<string | null>(token);
  tokenRef.current = token;

  const expireSession = useCallback(() => {
    writeStoredToken(null);
    tokenRef.current = null;
    setToken(null);
    setProfile(null);
    setStatus("unauthenticated");
    setSessionExpiredNotice(true);
  }, []);

  useEffect(() => {
    configureApiAuth({
      getToken: () => tokenRef.current,
      onUnauthorized: expireSession,
    });
  }, [expireSession]);

  const loadProfile = useCallback(async () => {
    if (!tokenRef.current) {
      setProfile(null);
      setStatus("unauthenticated");
      return;
    }
    try {
      const me = await authApi.me();
      setProfile(me);
      setStatus("authenticated");
    } catch {
      writeStoredToken(null);
      tokenRef.current = null;
      setToken(null);
      setProfile(null);
      setStatus("unauthenticated");
    }
  }, []);

  useEffect(() => {
    if (token) {
      void loadProfile();
    } else {
      setProfile(null);
      setStatus("unauthenticated");
    }
  }, [token, loadProfile]);

  useEffect(() => {
    if (!token) return;
    const expMs = readJwtExpiryMs(token);
    if (!expMs) return;
    const remainingMs = expMs - Date.now();
    if (remainingMs <= 0) {
      expireSession();
      return;
    }
    const timer = window.setTimeout(expireSession, remainingMs);
    return () => window.clearTimeout(timer);
  }, [token, expireSession]);

  const login = useCallback(async (identity: string, password: string) => {
    setSessionExpiredNotice(false);
    const res = await authApi.login({ identity: identity.trim(), password });
    writeStoredToken(res.access_token);
    tokenRef.current = res.access_token;
    setStatus("loading");
    setToken(res.access_token);
    try {
      const me = await authApi.me();
      setProfile(me);
      setStatus("authenticated");
    } catch (error) {
      writeStoredToken(null);
      tokenRef.current = null;
      setToken(null);
      setProfile(null);
      setStatus("unauthenticated");
      throw error;
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      if (tokenRef.current) {
        await authApi.logout();
      }
    } catch {
      // Clear local session even if token was already expired/revoked
    } finally {
      writeStoredToken(null);
      tokenRef.current = null;
      setToken(null);
      setProfile(null);
      setStatus("unauthenticated");
      setSessionExpiredNotice(false);
    }
  }, []);

  const permissionSet = useMemo(
    () => new Set(profile?.permissions ?? []),
    [profile?.permissions],
  );

  const hasPermission = useCallback(
    (code: string) => permissionSet.has(code),
    [permissionSet],
  );

  const hasAnyPermission = useCallback(
    (codes: string[]) => codes.some((code) => permissionSet.has(code)),
    [permissionSet],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      profile,
      sessionExpiredNotice,
      login,
      logout,
      refreshProfile: loadProfile,
      hasPermission,
      hasAnyPermission,
      clearSessionExpiredNotice: () => setSessionExpiredNotice(false),
    }),
    [
      status,
      profile,
      sessionExpiredNotice,
      login,
      logout,
      loadProfile,
      hasPermission,
      hasAnyPermission,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
