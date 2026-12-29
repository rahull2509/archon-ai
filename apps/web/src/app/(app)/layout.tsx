"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { UserButton } from "@clerk/nextjs";
import { AlertBanner, ErrorBoundary, Skeleton } from "@archon/ui";
import { IS_CLERK_CONFIGURED, useArchonAuth } from "@/lib/auth";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { OrgSwitcher } from "@/components/OrgSwitcher";
import { NotificationBell } from "@/components/NotificationBell";

export default function AppShellLayout({
  children,
}: {
  children: React.ReactNode;
}): React.ReactElement {
  const pathname = usePathname();
  const router = useRouter();
  const { isLoaded, isSignedIn, isConfigured, isDemoMode, demoUserEmail, signOutDemo } =
    useArchonAuth();
  const client = useArchonClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const setActiveOrgId = useOrgStore((s) => s.setActiveOrgId);

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => client.getMe(),
    enabled: isLoaded && isSignedIn,
  });

  const orgsQuery = useQuery({
    queryKey: ["organizations"],
    queryFn: () => client.listOrganizations(),
    enabled: isLoaded && isSignedIn,
  });

  useEffect(() => {
    if (isLoaded && !isSignedIn) {
      router.replace("/sign-in");
    }
  }, [isLoaded, isSignedIn, router]);

  useEffect(() => {
    if (!orgsQuery.data) return;
    if (orgsQuery.data.length === 0) {
      router.replace("/onboarding");
      return;
    }
    const exists = orgsQuery.data.some((o) => o.id === activeOrgId);
    if (!exists) {
      const preferred = meQuery.data?.default_org_id;
      const match = orgsQuery.data.find((o) => o.id === preferred) ?? orgsQuery.data[0];
      if (match) setActiveOrgId(match.id);
    }
  }, [orgsQuery.data, meQuery.data, activeOrgId, setActiveOrgId, router]);

  if (!isConfigured) {
    return (
      <main className="mx-auto max-w-lg px-6 py-16">
        <AlertBanner
          tone="warning"
          title="Authentication provider required"
          message="Configure NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY to access the protected workspace."
        />
      </main>
    );
  }

  if (!isLoaded || !isSignedIn || orgsQuery.isLoading) {
    return (
      <div className="mx-auto max-w-6xl space-y-4 px-6 py-8">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (pathname.startsWith("/studio")) {
    return <ErrorBoundary>{children}</ErrorBoundary>;
  }

  const navItems = [
    { href: "/dashboard", label: "Projects" },
    { href: "/settings/organization", label: "Organization" },
    { href: "/settings/team", label: "Team" },
    { href: "/settings/billing", label: "Billing" },
    { href: "/settings/enterprise", label: "Enterprise" },
    { href: "/admin", label: "Admin" },
  ];

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-3">
          <div className="flex items-center gap-6">
            <Link href="/dashboard" className="flex items-center gap-2 font-semibold text-slate-950">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-slate-900 font-mono text-xs text-white">
                AR
              </span>
              <span>ARCHON</span>
            </Link>
            <nav className="flex items-center gap-1 text-sm">
              {navItems.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`rounded-md px-3 py-1.5 font-medium ${
                      active
                        ? "bg-slate-100 text-slate-950"
                        : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {activeOrgId && <NotificationBell orgId={activeOrgId} />}
            {orgsQuery.data && orgsQuery.data.length > 0 && (
              <OrgSwitcher organizations={orgsQuery.data} activeOrgId={activeOrgId} />
            )}
            {IS_CLERK_CONFIGURED && <UserButton afterSignOutUrl="/" />}
            {isDemoMode && (
              <div className="flex items-center gap-2">
                <span
                  className="hidden rounded-full bg-amber-100 px-2.5 py-1 font-mono text-[11px] font-medium text-amber-900 sm:inline-block"
                  title={demoUserEmail ?? "Local Demo Mode"}
                >
                  Demo
                </span>
                <button
                  type="button"
                  onClick={() => {
                    signOutDemo();
                    router.replace("/sign-in");
                  }}
                  className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                >
                  Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        <ErrorBoundary>{children}</ErrorBoundary>
      </main>
    </div>
  );
}
