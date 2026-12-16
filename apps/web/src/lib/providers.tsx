"use client";

import React, { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ArchonApiError } from "@archon/api-client";
import { ArchonAuthProvider } from "./auth";

export function AppProviders({ children }: { children: React.ReactNode }): React.ReactElement {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            retry: (failureCount, error) => {
              if (error instanceof ArchonApiError && error.status >= 400 && error.status < 500) {
                return false;
              }
              return failureCount < 2;
            },
          },
        },
      })
  );

  return (
    <ArchonAuthProvider>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </ArchonAuthProvider>
  );
}
