"use client";

import React from "react";
import { SignUp } from "@clerk/nextjs";
import { AlertBanner, Card } from "@archon/ui";
import { IS_CLERK_CONFIGURED } from "@/lib/auth";

export default function SignUpPage(): React.ReactElement {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      {IS_CLERK_CONFIGURED ? (
        <SignUp path="/sign-up" routing="path" signInUrl="/sign-in" forceRedirectUrl="/onboarding" />
      ) : (
        <Card className="max-w-md">
          <h1 className="text-lg font-semibold text-slate-900">Create your ARCHON AI account</h1>
          <div className="mt-4">
            <AlertBanner
              tone="warning"
              title="Authentication provider not configured"
              message="Set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY and CLERK_SECRET_KEY in apps/web/.env.local to enable Clerk sign-up."
            />
          </div>
        </Card>
      )}
    </main>
  );
}
