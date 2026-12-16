"use client";

import React, { createContext, useContext, useMemo } from "react";
import { ClerkProvider, useAuth as useClerkAuth } from "@clerk/nextjs";

export interface ArchonAuthState {
  isConfigured: boolean;
  isLoaded: boolean;
  isSignedIn: boolean;
  getToken: () => Promise<string | null>;
}

const UnconfiguredAuthContext = createContext<ArchonAuthState>({
  isConfigured: false,
  isLoaded: true,
  isSignedIn: false,
  getToken: async () => null,
});

const CLERK_KEY = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?.trim() ?? "";
export const IS_CLERK_CONFIGURED = CLERK_KEY.length > 0;

function ClerkAuthBridge({ children }: { children: React.ReactNode }): React.ReactElement {
  const { isLoaded, isSignedIn, getToken } = useClerkAuth();
  const value = useMemo<ArchonAuthState>(
    () => ({
      isConfigured: true,
      isLoaded,
      isSignedIn: Boolean(isSignedIn),
      getToken: async () => getToken(),
    }),
    [isLoaded, isSignedIn, getToken]
  );
  return (
    <UnconfiguredAuthContext.Provider value={value}>{children}</UnconfiguredAuthContext.Provider>
  );
}

export function ArchonAuthProvider({ children }: { children: React.ReactNode }): React.ReactElement {
  if (!IS_CLERK_CONFIGURED) {
    return <>{children}</>;
  }
  return (
    <ClerkProvider publishableKey={CLERK_KEY}>
      <ClerkAuthBridge>{children}</ClerkAuthBridge>
    </ClerkProvider>
  );
}

export function useArchonAuth(): ArchonAuthState {
  return useContext(UnconfiguredAuthContext);
}
