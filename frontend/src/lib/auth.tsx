"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError, getToken, setToken } from "./api";
import type { Family } from "./types";

type Session = { user: { id: number; email: string; full_name: string }; family: Family };
type Ctx = {
  session: Session | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (d: { family_name: string; full_name: string; email: string; password: string }) => Promise<void>;
  demo: () => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
};

const AuthContext = createContext<Ctx | null>(null);

/** Current session from the stored token. Only a rejected token signs out; network hiccups are retried. */
async function loadSession(): Promise<Session | null> {
  if (!getToken()) return null;
  for (let attempt = 0; attempt < 5; attempt++) {
    try {
      return await api<Session>("/api/auth/me");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return null;
      await new Promise((r) => setTimeout(r, 1500));
    }
  }
  return null;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setSession(await loadSession());
    setLoading(false);
  }, []);

  useEffect(() => {
    let alive = true;
    loadSession().then((s) => {
      if (alive) {
        setSession(s);
        setLoading(false);
      }
    });
    return () => { alive = false; };
  }, []);

  const login = async (email: string, password: string) => {
    const r = await api<Session & { token: string }>("/api/auth/login", { method: "POST", json: { email, password } });
    setToken(r.token);
    setSession({ user: r.user, family: r.family });
  };
  const register = async (d: { family_name: string; full_name: string; email: string; password: string }) => {
    const r = await api<Session & { token: string }>("/api/auth/register", { method: "POST", json: d });
    setToken(r.token);
    setSession({ user: r.user, family: r.family });
  };
  const demo = async () => {
    const r = await api<Session & { token: string }>("/api/auth/demo", { method: "POST" });
    setToken(r.token);
    setSession({ user: r.user, family: r.family });
  };
  const logout = () => {
    setToken(null);
    setSession(null);
    // full reload so no data from the previous session stays in memory
    window.location.href = new URL("/login", window.location.origin).toString();
  };

  return <AuthContext.Provider value={{ session, loading, login, register, demo, logout, refresh }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const c = useContext(AuthContext);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
