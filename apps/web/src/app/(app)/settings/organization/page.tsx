"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchonApiError } from "@archon/api-client";
import { AlertBanner, Button, Card, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

export default function OrganizationSettingsPage(): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [statusMsg, setStatusMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const orgQuery = useQuery({
    queryKey: ["organization", activeOrgId],
    queryFn: () => client.getOrganization(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  useEffect(() => {
    if (orgQuery.data) {
      setName(orgQuery.data.name);
      setSlug(orgQuery.data.slug);
    }
  }, [orgQuery.data]);

  const mutation = useMutation({
    mutationFn: () => client.updateOrganization(activeOrgId!, { name: name.trim(), slug: slug.trim() }),
    onSuccess: async () => {
      setStatusMsg({ tone: "success", text: "Organization settings saved." });
      await queryClient.invalidateQueries({ queryKey: ["organization", activeOrgId] });
      await queryClient.invalidateQueries({ queryKey: ["organizations"] });
    },
    onError: (err: unknown) => {
      setStatusMsg({
        tone: "error",
        text: err instanceof ArchonApiError ? err.message : "Failed to update organization.",
      });
    },
  });

  if (!activeOrgId || orgQuery.isLoading) {
    return <Skeleton className="h-52 w-full" />;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-950">Organization settings</h1>
        <p className="mt-0.5 text-sm text-slate-600">
          Update organization identity. Only owners and admins may modify these settings.
        </p>
      </div>

      {statusMsg && <AlertBanner tone={statusMsg.tone} message={statusMsg.text} />}

      <Card>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            mutation.mutate();
          }}
          className="max-w-md space-y-4"
        >
          <div>
            <label htmlFor="settings-org-name" className="block text-sm font-medium text-slate-700">
              Organization name
            </label>
            <input
              id="settings-org-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="settings-org-slug" className="block text-sm font-medium text-slate-700">
              Slug
            </label>
            <input
              id="settings-org-slug"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
            />
          </div>
          <Button type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving..." : "Save settings"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
