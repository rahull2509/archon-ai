"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchonApiError, type PlanDTO } from "@archon/api-client";
import { AlertBanner, Card, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

function fmtUsd(cents: number): string {
  return `$${(cents / 100).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export default function BillingSettingsPage(): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const [interval, setInterval] = useState<"monthly" | "annual">("monthly");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const plansQuery = useQuery({
    queryKey: ["billing-plans"],
    queryFn: () => client.listBillingPlans(),
  });

  const subQuery = useQuery({
    queryKey: ["billing-sub", activeOrgId],
    queryFn: () => client.getOrgSubscription(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const usageQuery = useQuery({
    queryKey: ["billing-usage", activeOrgId],
    queryFn: () => client.getOrgUsage(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const invoicesQuery = useQuery({
    queryKey: ["billing-invoices", activeOrgId],
    queryFn: () => client.listOrgInvoices(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const changePlanMut = useMutation({
    mutationFn: (planCode: PlanDTO["code"]) =>
      client.changeOrgSubscription(activeOrgId!, { plan_code: planCode, billing_interval: interval }),
    onSuccess: (updated) => {
      setErrorMsg(null);
      setSuccessMsg(`Subscription updated to ${updated.plan_name} (${updated.billing_interval}).`);
      void queryClient.invalidateQueries({ queryKey: ["billing-sub", activeOrgId] });
      void queryClient.invalidateQueries({ queryKey: ["billing-usage", activeOrgId] });
      void queryClient.invalidateQueries({ queryKey: ["billing-invoices", activeOrgId] });
      void queryClient.invalidateQueries({ queryKey: ["notifications", activeOrgId] });
    },
    onError: (err) => {
      setSuccessMsg(null);
      setErrorMsg(err instanceof ArchonApiError ? err.message : String(err));
    },
  });

  if (!activeOrgId || subQuery.isLoading || plansQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  const currentSub = subQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-950">Subscription & Usage Metering</h1>
          <p className="mt-1 text-sm text-slate-600">
            Manage plan entitlements, live metered quotas, and Stripe-compatible billing invoices.
          </p>
        </div>
        <div className="inline-flex rounded-md border border-slate-200 bg-white p-1 text-xs font-medium">
          {(["monthly", "annual"] as const).map((opt) => (
            <button
              key={opt}
              type="button"
              onClick={() => setInterval(opt)}
              className={`rounded px-3 py-1.5 capitalize ${
                interval === opt ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {opt} {opt === "annual" ? "(Save 20%)" : ""}
            </button>
          ))}
        </div>
      </div>

      {errorMsg && <AlertBanner tone="error" title="Billing update blocked" message={errorMsg} />}
      {successMsg && <AlertBanner tone="success" title="Plan updated" message={successMsg} />}

      {/* Usage Meters */}
      {usageQuery.data && (
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Current Billing Period Usage ({currentSub?.plan_name})
            </h2>
            <span className="rounded bg-emerald-50 px-2 py-0.5 font-mono text-xs text-emerald-700">
              {currentSub?.status.toUpperCase()}
            </span>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {usageQuery.data.meters.map((m) => (
              <div key={m.metric} className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <div className="flex justify-between text-xs font-medium text-slate-700">
                  <span className="capitalize">{m.metric.replace("_", " ")}</span>
                  <span className="font-mono">
                    {m.used} / {m.limit}
                  </span>
                </div>
                <div className="mt-2 h-2 w-full overflow-hidden rounded bg-slate-200">
                  <div
                    className={`h-full ${m.over_quota ? "bg-red-600" : "bg-blue-600"}`}
                    style={{ width: `${Math.min(100, m.utilization_pct)}%` }}
                  />
                </div>
                <div className="mt-1 text-[11px] text-slate-500">{m.utilization_pct}% utilized</div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Plan Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {(plansQuery.data ?? []).map((plan) => {
          const isCurrent = currentSub?.plan_code === plan.code;
          const priceCents = interval === "annual" ? plan.annual_price_cents : plan.monthly_price_cents;
          return (
            <Card
              key={plan.code}
              className={`flex flex-col justify-between p-5 ${
                isCurrent ? "ring-2 ring-blue-600" : ""
              }`}
            >
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-slate-950">{plan.name}</h3>
                  {isCurrent && (
                    <span className="rounded bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                      Current
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-slate-600">{plan.description}</p>
                <div className="mt-4 font-mono text-2xl font-bold text-slate-950">
                  {fmtUsd(priceCents)}
                  <span className="text-xs font-normal text-slate-500">
                    /{interval === "annual" ? "yr" : "mo"}
                  </span>
                </div>
                <ul className="mt-4 space-y-1.5 text-xs text-slate-700">
                  <li>Up to {plan.seat_limit} team seats</li>
                  <li>Up to {plan.project_limit} active projects</li>
                  <li>{plan.ai_runs_per_month.toLocaleString()} AI runs / mo</li>
                  <li>{plan.exports_per_month.toLocaleString()} CAD/BIM exports / mo</li>
                  <li>IFC4 & Custom Price Books: {plan.features.ifc_interop ? "Included" : "—"}</li>
                  <li>Enterprise SSO/SCIM: {plan.features.sso_enabled ? "Included" : "—"}</li>
                </ul>
              </div>
              <button
                type="button"
                disabled={isCurrent || changePlanMut.isPending}
                onClick={() => changePlanMut.mutate(plan.code)}
                className={`mt-5 w-full rounded-md py-2 text-xs font-semibold ${
                  isCurrent
                    ? "bg-slate-100 text-slate-400"
                    : "bg-slate-900 text-white hover:bg-slate-800"
                }`}
              >
                {isCurrent ? "Active Plan" : `Switch to ${plan.name}`}
              </button>
            </Card>
          );
        })}
      </div>

      {/* Invoices */}
      <Card className="p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Invoice History</h2>
        {(invoicesQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-500">No invoices issued yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2">Invoice #</th>
                  <th className="py-2">Plan</th>
                  <th className="py-2">Status</th>
                  <th className="py-2">Amount</th>
                  <th className="py-2">Issued</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(invoicesQuery.data ?? []).map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-2 font-mono font-medium">{inv.invoice_number}</td>
                    <td className="py-2 capitalize">{inv.plan_code}</td>
                    <td className="py-2 uppercase text-emerald-700">{inv.status}</td>
                    <td className="py-2 font-mono">
                      {fmtUsd(inv.amount_paid_cents)} {inv.currency}
                    </td>
                    <td className="py-2 text-slate-500">{inv.issued_at.slice(0, 10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
