"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { ApiError, api, setCsrfToken } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  llmMode: string;
  isLiveLlm: boolean;
  activeProvider: string;
  demoAuthEnabled: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  demoLogin: (role: string, tenantId: string) => Promise<UserProfile>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<UserProfile | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [llmMode, setLlmMode] = useState("demo");
  const [isLiveLlm, setIsLiveLlm] = useState(false);
  const [activeProvider, setActiveProvider] = useState("demo");
  const [demoAuthEnabled, setDemoAuthEnabled] = useState(true);

  const refreshMe = useCallback(async (): Promise<UserProfile | null> => {
    try {
      const me = await api.getMe();
      setUser(me.user);
      if (me.csrf_token) {
        setCsrfToken(me.csrf_token);
      }
      setLlmMode(me.llm_mode || "demo");
      setIsLiveLlm(Boolean(me.is_live_llm));
      setActiveProvider(me.active_provider || (me.is_live_llm ? me.llm_mode : "demo"));
      if (typeof me.demo_auth_enabled === "boolean") {
        setDemoAuthEnabled(me.demo_auth_enabled);
      }
      return me.user;
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setUser(null);
        setCsrfToken(null);
      } else {
        setUser(null);
      }
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getMe()
      .then((me) => {
        if (!active) return;
        setUser(me.user);
        if (me.csrf_token) {
          setCsrfToken(me.csrf_token);
        }
        setLlmMode(me.llm_mode || "demo");
        setIsLiveLlm(Boolean(me.is_live_llm));
        setActiveProvider(
          me.active_provider || (me.is_live_llm ? me.llm_mode : "demo")
        );
        if (typeof me.demo_auth_enabled === "boolean") {
          setDemoAuthEnabled(me.demo_auth_enabled);
        }
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          setCsrfToken(null);
        }
        setUser(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login(email, password);
    setCsrfToken(res.csrf_token);
    setUser(res.user);
    setLlmMode(res.llm_mode || "demo");
    setIsLiveLlm(Boolean(res.is_live_llm));
    setActiveProvider(res.active_provider || (res.is_live_llm ? res.llm_mode : "demo"));
    setLoading(false);
    return res.user;
  }, []);

  const demoLogin = useCallback(async (role: string, tenantId: string) => {
    const res = await api.demoLogin(role, tenantId);
    setCsrfToken(res.csrf_token);
    setUser(res.user);
    setLlmMode(res.llm_mode || "demo");
    setIsLiveLlm(Boolean(res.is_live_llm));
    setActiveProvider(res.active_provider || (res.is_live_llm ? res.llm_mode : "demo"));
    setLoading(false);
    return res.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // Clear local session even if server already expired JTI
    } finally {
      setCsrfToken(null);
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({
      user,
      loading,
      llmMode,
      isLiveLlm,
      activeProvider,
      demoAuthEnabled,
      login,
      demoLogin,
      logout,
      refreshMe,
    }),
    [
      user,
      loading,
      llmMode,
      isLiveLlm,
      activeProvider,
      demoAuthEnabled,
      login,
      demoLogin,
      logout,
      refreshMe,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
