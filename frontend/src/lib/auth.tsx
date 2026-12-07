// Auth context: access token kept strictly in memory (no sessionStorage/localStorage).
// Session restores on mount via HttpOnly refresh cookie (`POST /auth/refresh`),
// logout is synchronized across browser tabs via BroadcastChannel,
// and refresh failure of an active session triggers redirect to /login with return URL.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, refreshAccessToken, setAuthBridge } from "./api";
import type { AuthToken, User } from "./types";

const AUTH_CHANNEL_NAME = "22tech_auth";

type SessionExpiredHandler = () => void;
let sessionExpiredHandler: SessionExpiredHandler | null = null;

export function setSessionExpiredHandler(handler: SessionExpiredHandler | null) {
  sessionExpiredHandler = handler;
}

interface AuthState {
  token: string | null;
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  setSession: (session: AuthToken) => void;
  logout: () => void;
  logoutAll: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthCtx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const channelRef = useRef<BroadcastChannel | null>(null);
  const tokenRef = useRef<string | null>(null);

  useEffect(() => {
    tokenRef.current = token;
  }, [token]);

  const clearSessionState = useCallback(() => {
    tokenRef.current = null;
    setToken(null);
    setUser(null);
    qc.removeQueries({ queryKey: ["cart"] });
    qc.removeQueries({ queryKey: ["orders"] });
    qc.removeQueries({ queryKey: ["payments"] });
    qc.removeQueries({ queryKey: ["auth"] });
    qc.removeQueries({ queryKey: ["staff"] });
    qc.removeQueries({ queryKey: ["admin"] });
  }, [qc]);

  useEffect(() => {
    setAuthBridge({
      onTokenRefreshed: (session) => {
        tokenRef.current = session.access_token;
        setToken(session.access_token);
        setUser(session.user);
      },
      onAuthExpired: () => {
        const hadActiveSession = tokenRef.current !== null;
        clearSessionState();
        if (hadActiveSession) {
          sessionExpiredHandler?.();
        }
      },
    });
    return () => setAuthBridge({});
  }, [clearSessionState]);

  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const ch = new BroadcastChannel(AUTH_CHANNEL_NAME);
    channelRef.current = ch;
    ch.onmessage = (event) => {
      if (event.data?.type === "LOGOUT") {
        clearSessionState();
      }
    };
    return () => {
      ch.close();
      channelRef.current = null;
    };
  }, [clearSessionState]);

  // Restore session on mount from HttpOnly refresh cookie.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const session = await refreshAccessToken();
        if (!cancelled && session) {
          tokenRef.current = session.access_token;
          setToken(session.access_token);
          setUser(session.user);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const setSession = useCallback((session: AuthToken) => {
    tokenRef.current = session.access_token;
    setToken(session.access_token);
    setUser(session.user);
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login({ email, password });
    setSession(res);
  };

  const logout = () => {
    const current = tokenRef.current;
    clearSessionState();
    channelRef.current?.postMessage({ type: "LOGOUT" });
    api.logout(current).catch(() => {});
  };

  const logoutAll = async () => {
    const current = tokenRef.current;
    clearSessionState();
    channelRef.current?.postMessage({ type: "LOGOUT" });
    if (current) {
      await api.logoutAll(current).catch(() => {});
    }
  };

  const refreshUser = async () => {
    const current = tokenRef.current;
    if (!current) return;
    const me = await api.me(current);
    setUser(me);
  };

  return (
    <AuthCtx.Provider
      value={{ token, user, loading, login, setSession, logout, logoutAll, refreshUser }}
    >
      {children}
    </AuthCtx.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
