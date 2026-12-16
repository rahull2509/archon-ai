"use client";

import React from "react";
import { SignIn } from "@clerk/nextjs";
import { AlertBanner, Card } from "@archon/ui";
import { IS_CLERK_CONFIGURED } from "@/lib/auth";

export default function SignInPage(): React.ReactElement {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      {IS_CLERK_CONFIGURED ? (
        <SignIn path="/sign-in" routing="path" signUpUrl="/sign-up" forceRedirectUrl="/dashboard" />
      ) : (
        <Card className="max-w-md">
          <h1 className="text-lg font-semibold text-slate-900">Sign in to ARCHON AI</h1>
          <div className="mt-4">
            <AlertBanner
              tone="warning"
              title="Authentication provider not configured"
              message="Set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY and CLERK_SECRET_KEY in apps/web/.env.local to enable Clerk sign-in."
            />
          </div>
        </Card>
      )}
    </main>
  );
}
