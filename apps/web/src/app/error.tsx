"use client";

import React from "react";
import { AlertBanner, Button } from "@archon/ui";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}): React.ReactElement {
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center px-6">
      <AlertBanner
        tone="error"
        title="Application Error"
        message={error.message || "An unexpected error occurred while rendering this page."}
      />
      <div className="mt-4">
        <Button onClick={reset}>Retry</Button>
      </div>
    </main>
  );
}
