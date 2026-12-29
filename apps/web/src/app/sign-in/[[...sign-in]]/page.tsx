"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { SignIn } from "@clerk/nextjs";
import { AlertBanner, Button, Card } from "@archon/ui";
import { IS_CLERK_CONFIGURED, IS_DEMO_AUTH_ENABLED, useArchonAuth } from "@/lib/auth";
import { useOrgStore } from "@/lib/org-store";

export default function SignInPage(): React.ReactElement {
  const router = useRouter();
  const { signInWithDemo } = useArchonAuth();
  const setActiveOrgId = useOrgStore((s) => s.setActiveOrgId);

  const [email, setEmail] = useState("architect@archon.demo");
  const [password, setPassword] = useState("ArchonDemo!2026");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDemoSubmit(e: React.FormEvent<HTMLFormElement>): Promise<void> {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await signInWithDemo(email, password);
      if (res.default_org_id) {
        setActiveOrgId(res.default_org_id);
      }
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      {IS_CLERK_CONFIGURED ? (
        <SignIn path="/sign-in" routing="path" signUpUrl="/sign-up" forceRedirectUrl="/dashboard" />
      ) : IS_DEMO_AUTH_ENABLED ? (
        <Card className="w-full max-w-md">
          <div className="flex items-center justify-between gap-2">
            <p className="font-mono text-xs font-semibold uppercase tracking-wider text-blue-600">
              ARCHON AI
            </p>
            <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-amber-800">
              LOCAL DEMO MODE
            </span>
          </div>
          <h1 className="mt-2 text-xl font-bold text-slate-950">Sign in with Demo Credentials</h1>
          <p className="mt-1 text-sm text-slate-600">
            Clerk is disabled for local development. Signs a real local JWT and connects directly to
            PostgreSQL with full RBAC &amp; Row-Level Security.
          </p>

          {error && (
            <div className="mt-4">
              <AlertBanner tone="error" title="Sign-in failed" message={error} />
            </div>
          )}

          <form onSubmit={handleDemoSubmit} className="mt-5 space-y-4">
            <div>
              <label htmlFor="demo-email" className="block text-sm font-medium text-slate-700">
                Demo Email
              </label>
              <input
                id="demo-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            <div>
              <label htmlFor="demo-password" className="block text-sm font-medium text-slate-700">
                Demo Password
              </label>
              <input
                id="demo-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            <Button type="submit" disabled={submitting} className="w-full">
              {submitting ? "Signing in & preparing studio..." : "Sign in to Demo Studio"}
            </Button>
          </form>

          <div className="mt-5 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
            <p className="font-semibold text-slate-800">Pre-filled Local Demo Account:</p>
            <p className="mt-1 font-mono">Email: architect@archon.demo</p>
            <p className="font-mono">Pass: ArchonDemo!2026</p>
          </div>
        </Card>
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
