"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ClerkProvider, useAuth as useClerkAuth } from "@clerk/nextjs";

export interface DemoLoginResult {
  access_token: string;
  token_type: string;
  expires_in: number;
  demo_mode: boolean;
  user: {
    id: string;
    email: string;
    full_name: string | null;
  };
  default_org_id: string | null;
  starter_project_id: string | null;
  starter_model_id: string | null;
}

export interface ArchonAuthState {
  isConfigured: boolean;
  isDemoMode: boolean;
  isLoaded: boolean;
  isSignedIn: boolean;
  demoUserEmail: string | null;
  getToken: () => Promise<string | null>;
  signInWithDemo: (email: string, password: string) => Promise<DemoLoginResult>;
  signOutDemo: () => void;
}

const DEMO_TOKEN_STORAGE_KEY = "archon_demo_token";
const DEMO_EMAIL_STORAGE_KEY = "archon_demo_email";
const DEMO_COOKIE_NAME = "archon_demo_token";
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

const CLERK_KEY = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?.trim() ?? "";
export const IS_CLERK_CONFIGURED = CLERK_KEY.length > 0;
export const IS_DEMO_AUTH_ENABLED =
  !IS_CLERK_CONFIGURED && process.env.NEXT_PUBLIC_DEMO_AUTH_ENABLED === "true";

const UnconfiguredAuthContext = createContext<ArchonAuthState>({
  isConfigured: false,
  isDemoMode: false,
  isLoaded: true,
  isSignedIn: false,
  demoUserEmail: null,
  getToken: async () => null,
  signInWithDemo: async () => {
    throw new Error("Local demo authentication is not enabled.");
  },
  signOutDemo: () => {},
});

function setDemoCookie(token: string | null, maxAgeSeconds = 43200): void {
  if (typeof document === "undefined") return;
  if (token) {
    document.cookie = `${DEMO_COOKIE_NAME}=${encodeURIComponent(token)}; Path=/; Max-Age=${maxAgeSeconds}; SameSite=Lax`;
  } else {
    document.cookie = `${DEMO_COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Lax`;
  }
}

function ClerkAuthBridge({ children }: { children: React.ReactNode }): React.ReactElement {
  const { isLoaded, isSignedIn, getToken } = useClerkAuth();
  const value = useMemo<ArchonAuthState>(
    () => ({
      isConfigured: true,
      isDemoMode: false,
      isLoaded,
      isSignedIn: Boolean(isSignedIn),
      demoUserEmail: null,
      getToken: async () => getToken(),
      signInWithDemo: async () => {
        throw new Error("Demo auth is disabled when Clerk is configured.");
      },
      signOutDemo: () => {},
    }),
    [isLoaded, isSignedIn, getToken]
  );
  return (
    <UnconfiguredAuthContext.Provider value={value}>{children}</UnconfiguredAuthContext.Provider>
  );
}

function DemoAuthBridge({ children }: { children: React.ReactNode }): React.ReactElement {
  const [token, setToken] = useState<string | null>(null);
  const [demoUserEmail, setDemoUserEmail] = useState<string | null>(null);
  const [isLoaded, setIsLoaded] = useState(false);

  useEffect(() => {
    try {
      const savedToken = window.localStorage.getItem(DEMO_TOKEN_STORAGE_KEY);
      const savedEmail = window.localStorage.getItem(DEMO_EMAIL_STORAGE_KEY);
      if (savedToken) {
        setToken(savedToken);
        setDemoUserEmail(savedEmail);
        setDemoCookie(savedToken);
      }
    } catch {
      // Ignore storage errors in restricted environments
    } finally {
      setIsLoaded(true);
    }
  }, []);

  const signInWithDemo = useCallback(async (email: string, password: string): Promise<DemoLoginResult> => {
    const res = await fetch(`${API_BASE_URL}/v1/auth/demo-login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!res.ok) {
      let detail = "Demo sign-in failed.";
      try {
        const body = (await res.json()) as { detail?: string; title?: string };
        detail = body.detail || body.title || detail;
      } catch {
        // fallback message
      }
      throw new Error(detail);
    }
    const data = (await res.json()) as DemoLoginResult;
    window.localStorage.setItem(DEMO_TOKEN_STORAGE_KEY, data.access_token);
    window.localStorage.setItem(DEMO_EMAIL_STORAGE_KEY, data.user.email);
    setDemoCookie(data.access_token, data.expires_in);
    setToken(data.access_token);
    setDemoUserEmail(data.user.email);
    return data;
  }, []);

  const signOutDemo = useCallback(() => {
    try {
      window.localStorage.removeItem(DEMO_TOKEN_STORAGE_KEY);
      window.localStorage.removeItem(DEMO_EMAIL_STORAGE_KEY);
    } catch {
      // ignore
    }
    setDemoCookie(null);
    setToken(null);
    setDemoUserEmail(null);
  }, []);

  const getToken = useCallback(async () => token, [token]);

  const value = useMemo<ArchonAuthState>(
    () => ({
      isConfigured: true,
      isDemoMode: true,
      isLoaded,
      isSignedIn: Boolean(token),
      demoUserEmail,
      getToken,
      signInWithDemo,
      signOutDemo,
    }),
    [isLoaded, token, demoUserEmail, getToken, signInWithDemo, signOutDemo]
  );

  return (
    <UnconfiguredAuthContext.Provider value={value}>{children}</UnconfiguredAuthContext.Provider>
  );
}

export function ArchonAuthProvider({ children }: { children: React.ReactNode }): React.ReactElement {
  if (IS_CLERK_CONFIGURED) {
    return (
      <ClerkProvider publishableKey={CLERK_KEY}>
        <ClerkAuthBridge>{children}</ClerkAuthBridge>
      </ClerkProvider>
    );
  }
  if (IS_DEMO_AUTH_ENABLED) {
    return <DemoAuthBridge>{children}</DemoAuthBridge>;
  }
  return <>{children}</>;
}

export function useArchonAuth(): ArchonAuthState {
  return useContext(UnconfiguredAuthContext);
}
