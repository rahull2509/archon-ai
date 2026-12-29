"use client";

import React from "react";
import Link from "next/link";
import { SignUp } from "@clerk/nextjs";
import { AlertBanner, Card } from "@archon/ui";
import { IS_CLERK_CONFIGURED, IS_DEMO_AUTH_ENABLED } from "@/lib/auth";

export default function SignUpPage(): React.ReactElement {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      {IS_CLERK_CONFIGURED ? (
        <SignUp path="/sign-up" routing="path" signInUrl="/sign-in" forceRedirectUrl="/onboarding" />
      ) : IS_DEMO_AUTH_ENABLED ? (
        <Card className="max-w-md">
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-amber-700">
            LOCAL DEMO MODE
          </p>
          <h1 className="mt-2 text-lg font-semibold text-slate-900">Demo Workspace Ready</h1>
          <p className="mt-2 text-sm text-slate-600">
            Clerk sign-up is disabled in local demo mode. Use the pre-configured demo architect
            credentials on the sign-in page to enter the workspace directly.
          </p>
          <div className="mt-5">
            <Link
              href="/sign-in"
              className="inline-flex w-full justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
            >
              Continue to Demo Sign-In
            </Link>
          </div>
        </Card>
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
