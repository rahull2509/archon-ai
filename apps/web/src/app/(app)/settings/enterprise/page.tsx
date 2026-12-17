"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchonApiError, type EnterpriseSettingsDTO } from "@archon/api-client";
import { AlertBanner, Card, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

export default function EnterpriseSettingsPage(): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const [ssoEnabled, setSsoEnabled] = useState(false);
  const [ssoProvider, setSsoProvider] = useState<EnterpriseSettingsDTO["sso_provider"]>("none");
  const [ssoIssuer, setSsoIssuer] = useState("");
  const [ssoDomain, setSsoDomain] = useState("");
  const [scimEnabled, setScimEnabled] = useState(false);
  const [residency, setResidency] = useState<EnterpriseSettingsDTO["data_residency_region"]>("us-east");
  const [retentionDays, setRetentionDays] = useState(365);
  const [enforceMfa, setEnforceMfa] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const entQuery = useQuery({
    queryKey: ["enterprise-settings", activeOrgId],
    queryFn: () => client.getEnterpriseSettings(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const auditQuery = useQuery({
    queryKey: ["audit-events", activeOrgId],
    queryFn: () => client.listAuditEvents(activeOrgId!, 50),
    enabled: Boolean(activeOrgId),
  });

  useEffect(() => {
    const d = entQuery.data;
    if (!d) return;
    setSsoEnabled(d.sso_enabled);
    setSsoProvider(d.sso_provider);
    setSsoIssuer(d.sso_issuer_url ?? "");
    setSsoDomain(d.sso_domain ?? "");
    setScimEnabled(d.scim_enabled);
    setResidency(d.data_residency_region);
    setRetentionDays(d.audit_retention_days);
    setEnforceMfa(d.enforce_mfa);
  }, [entQuery.data]);

  const saveMut = useMutation({
    mutationFn: () =>
      client.updateEnterpriseSettings(activeOrgId!, {
        sso_enabled: ssoEnabled,
        sso_provider: ssoProvider,
        sso_issuer_url: ssoIssuer.trim() || null,
        sso_domain: ssoDomain.trim() || null,
        scim_enabled: scimEnabled,
        data_residency_region: residency,
        audit_retention_days: retentionDays,
        enforce_mfa: enforceMfa,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setSavedMsg("Enterprise governance controls updated and recorded in audit log.");
      void queryClient.invalidateQueries({ queryKey: ["enterprise-settings", activeOrgId] });
      void queryClient.invalidateQueries({ queryKey: ["audit-events", activeOrgId] });
    },
    onError: (err) => {
      setSavedMsg(null);
      setErrorMsg(err instanceof ArchonApiError ? err.message : String(err));
    },
  });

  const handleAuditCsv = async () => {
    if (!activeOrgId) return;
    try {
      const csv = await client.downloadAuditCsv(activeOrgId);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `archon-audit-${activeOrgId.slice(0, 8)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Audit export failed");
    }
  };

  if (!activeOrgId || entQuery.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-950">Enterprise Security & Governance</h1>
        <p className="mt-1 text-sm text-slate-600">
          Configure SAML/OIDC SSO, SCIM directory sync, data residency, MFA policy, and immutable audit exports.
        </p>
      </div>

      {errorMsg && <AlertBanner tone="error" title="Governance error" message={errorMsg} />}
      {savedMsg && <AlertBanner tone="success" title="Saved" message={savedMsg} />}

      <Card className="p-5">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMut.mutate();
          }}
          className="grid gap-4 md:grid-cols-2"
        >
          <label className="flex items-center gap-2 text-sm font-medium text-slate-800">
            <input type="checkbox" checked={ssoEnabled} onChange={(e) => setSsoEnabled(e.target.checked)} />
            Enable Enterprise SSO (SAML / OIDC)
          </label>

          <label className="flex items-center gap-2 text-sm font-medium text-slate-800">
            <input type="checkbox" checked={scimEnabled} onChange={(e) => setScimEnabled(e.target.checked)} />
            Enable SCIM 2.0 Automated Provisioning
          </label>

          <div>
            <label className="block text-xs font-medium text-slate-600">SSO Protocol</label>
            <select
              value={ssoProvider}
              onChange={(e) => setSsoProvider(e.target.value as EnterpriseSettingsDTO["sso_provider"])}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="none">None</option>
              <option value="saml">SAML 2.0</option>
              <option value="oidc">OpenID Connect (OIDC)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600">Verified Corporate Domain</label>
            <input
              value={ssoDomain}
              onChange={(e) => setSsoDomain(e.target.value)}
              placeholder="studio.example.com"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>

          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-600">IdP Issuer / Metadata URL</label>
            <input
              value={ssoIssuer}
              onChange={(e) => setSsoIssuer(e.target.value)}
              placeholder="https://idp.example.com/oauth2/default"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600">Data Residency Region</label>
            <select
              value={residency}
              onChange={(e) =>
                setResidency(e.target.value as EnterpriseSettingsDTO["data_residency_region"])
              }
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="us-east">US East (N. Virginia)</option>
              <option value="eu-central">EU Central (Frankfurt — GDPR)</option>
              <option value="ap-south">Asia Pacific (Mumbai)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600">Audit Retention (Days)</label>
            <input
              type="number"
              min={30}
              max={3650}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>

          <label className="flex items-center gap-2 text-sm font-medium text-slate-800 md:col-span-2">
            <input type="checkbox" checked={enforceMfa} onChange={(e) => setEnforceMfa(e.target.checked)} />
            Require Multi-Factor Authentication (MFA) for all organization members
          </label>

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={saveMut.isPending}
              className="rounded-md bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              {saveMut.isPending ? "Saving…" : "Save Enterprise Controls"}
            </button>
          </div>
        </form>
      </Card>

      <Card className="p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Immutable Tenant Audit Log</h2>
          <button
            type="button"
            onClick={() => void handleAuditCsv()}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Export Audit CSV
          </button>
        </div>
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2">Time</th>
                <th className="py-2">Action</th>
                <th className="py-2">Resource</th>
                <th className="py-2">Actor</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(auditQuery.data ?? []).map((ev) => (
                <tr key={ev.id}>
                  <td className="py-1.5 font-mono text-[11px] text-slate-500">
                    {ev.created_at.slice(0, 19).replace("T", " ")}
                  </td>
                  <td className="py-1.5 font-mono font-medium text-slate-900">{ev.action}</td>
                  <td className="py-1.5 font-mono text-[11px] text-slate-600">
                    {ev.resource_type}:{ev.resource_id.slice(0, 8)}
                  </td>
                  <td className="py-1.5 text-slate-600">{ev.actor_kind}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
