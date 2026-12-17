"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArchonApiError } from "@archon/api-client";
import { AlertBanner, Card, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

export default function AdminDashboardPage(): React.ReactElement {
  const client = useArchonClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const overviewQuery = useQuery({
    queryKey: ["admin-overview", activeOrgId],
    queryFn: () => client.getAdminOverview(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  if (!activeOrgId || overviewQuery.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  if (overviewQuery.error) {
    const msg =
      overviewQuery.error instanceof ArchonApiError
        ? overviewQuery.error.message
        : String(overviewQuery.error);
    return (
      <AlertBanner
        tone="warning"
        title="Admin access required"
        message={msg || "Only Organization Owners and Admins can view tenant administration metrics."}
      />
    );
  }

  const d = overviewQuery.data!;
  const stats = [
    { label: "Active Members", value: d.active_members },
    { label: "Projects", value: d.total_projects },
    { label: "Design Models", value: d.total_models },
    { label: "AI Architect Runs", value: d.total_ai_runs },
    { label: "BOQ Estimates", value: d.total_estimates },
    { label: "Unread Alerts", value: d.unread_notifications },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-950">Organization Admin Dashboard</h1>
          <p className="mt-1 text-sm text-slate-600">
            Live tenant telemetry, subscription health, and security audit stream.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-md bg-slate-900 px-3 py-1.5 font-mono text-xs font-semibold text-white">
            {d.plan_name} · {d.subscription_status.toUpperCase()}
          </span>
          <Link
            href="/settings/billing"
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
          >
            Manage Plan
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {stats.map((st) => (
          <Card key={st.label} className="p-4">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">{st.label}</div>
            <div className="mt-1 font-mono text-2xl font-bold text-slate-950">{st.value}</div>
          </Card>
        ))}
      </div>

      <Card className="p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Recent Security & Activity Audit Trail</h2>
          <Link href="/settings/enterprise" className="text-xs font-medium text-blue-600 hover:underline">
            Full Audit Export →
          </Link>
        </div>
        <div className="space-y-2">
          {d.recent_audit_events.length === 0 ? (
            <p className="text-xs text-slate-500">No audit events recorded yet.</p>
          ) : (
            d.recent_audit_events.map((ev) => (
              <div
                key={ev.id}
                className="flex items-center justify-between rounded-md border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-mono font-semibold text-slate-900">{ev.action}</span>
                  <span className="ml-2 font-mono text-[11px] text-slate-500">
                    {ev.resource_type}:{ev.resource_id.slice(0, 8)}
                  </span>
                </div>
                <span className="font-mono text-[11px] text-slate-500">
                  {ev.created_at.slice(0, 19).replace("T", " ")}
                </span>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
}
