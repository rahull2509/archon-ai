"use client";

import { useMemo } from "react";
import { ArchonApiClient } from "@archon/api-client";
import { useArchonAuth } from "./auth";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export function useArchonClient(): ArchonApiClient {
  const { getToken } = useArchonAuth();
  return useMemo(
    () =>
      new ArchonApiClient({
        baseUrl: API_BASE_URL,
        getToken,
      }),
    [getToken]
  );
}
