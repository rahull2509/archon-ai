"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { Organization } from "@archon/api-client";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

export function OrgSwitcher({
  organizations,
  activeOrgId,
}: {
  organizations: Organization[];
  activeOrgId: string | null;
}): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const router = useRouter();
  const setActiveOrgId = useOrgStore((s) => s.setActiveOrgId);

  const switchMutation = useMutation({
    mutationFn: (orgId: string) => client.switchOrganization(orgId),
    onSuccess: async (res) => {
      setActiveOrgId(res.active_org_id);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      await queryClient.invalidateQueries({ queryKey: ["members"] });
      await queryClient.invalidateQueries({ queryKey: ["invitations"] });
    },
  });

  return (
    <div className="flex items-center gap-2">
      <label htmlFor="org-switcher" className="sr-only">
        Active organization
      </label>
      <select
        id="org-switcher"
        aria-label="Active organization"
        value={activeOrgId ?? ""}
        disabled={switchMutation.isPending}
        onChange={(e) => {
          const val = e.target.value;
          if (val === "__new__") {
            router.push("/onboarding");
            return;
          }
          if (val) {
            switchMutation.mutate(val);
          }
        }}
        className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
      >
        {organizations.map((org) => (
          <option key={org.id} value={org.id}>
            {org.name} ({org.role_code})
          </option>
        ))}
        <option value="__new__">+ New organization</option>
      </select>
    </div>
  );
}
