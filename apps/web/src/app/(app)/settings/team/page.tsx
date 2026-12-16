"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ALL_ROLE_CODES, ArchonApiError } from "@archon/api-client";
import type { RoleCode } from "@archon/api-client";
import { AlertBanner, Badge, Button, Card, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

export default function TeamSettingsPage(): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<RoleCode>("architect");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const membersQuery = useQuery({
    queryKey: ["members", activeOrgId],
    queryFn: () => client.listMembers(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const invitationsQuery = useQuery({
    queryKey: ["invitations", activeOrgId],
    queryFn: () => client.listInvitations(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const onError = (err: unknown) => {
    setErrorMsg(err instanceof ArchonApiError ? err.message : "Operation failed.");
  };

  const roleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: RoleCode }) =>
      client.updateMemberRole(activeOrgId!, userId, role),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["members", activeOrgId] });
    },
    onError,
  });

  const removeMutation = useMutation({
    mutationFn: (userId: string) => client.removeMember(activeOrgId!, userId),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["members", activeOrgId] });
    },
    onError,
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      client.createInvitation(activeOrgId!, { email: inviteEmail.trim(), role_code: inviteRole }),
    onSuccess: async (inv) => {
      setErrorMsg(null);
      setInviteEmail("");
      setCreatedToken(inv.invitation_token);
      await queryClient.invalidateQueries({ queryKey: ["invitations", activeOrgId] });
    },
    onError,
  });

  const revokeMutation = useMutation({
    mutationFn: (invitationId: string) => client.revokeInvitation(activeOrgId!, invitationId),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["invitations", activeOrgId] });
    },
    onError,
  });

  if (!activeOrgId || membersQuery.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-950">Team &amp; Access</h1>
        <p className="mt-0.5 text-sm text-slate-600">
          Manage organization roles and pending invitations. Permissions are enforced server-side.
        </p>
      </div>

      {errorMsg && <AlertBanner tone="error" message={errorMsg} />}

      {createdToken && (
        <AlertBanner
          tone="success"
          title="Invitation created (shown once)"
          message={`Share this token with the invitee to accept at /invitations/accept: ${createdToken}`}
        />
      )}

      <Card>
        <h2 className="text-base font-semibold text-slate-950">Invite member</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            inviteMutation.mutate();
          }}
          className="mt-4 flex flex-wrap items-end gap-3"
        >
          <div className="min-w-64 flex-1">
            <label htmlFor="invite-email" className="block text-sm font-medium text-slate-700">
              Email address
            </label>
            <input
              id="invite-email"
              type="email"
              required
              placeholder="colleague@studio.com"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="invite-role" className="block text-sm font-medium text-slate-700">
              Role
            </label>
            <select
              id="invite-role"
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as RoleCode)}
              className="mt-1 block rounded-md border border-slate-300 px-3 py-2 text-sm"
            >
              {ALL_ROLE_CODES.map((role) => (
                <option key={role} value={role}>
                  {role}
                </option>
              ))}
            </select>
          </div>
          <Button type="submit" disabled={inviteMutation.isPending}>
            {inviteMutation.isPending ? "Sending..." : "Send invitation"}
          </Button>
        </form>
      </Card>

      <Card>
        <h2 className="text-base font-semibold text-slate-950">Members</h2>
        <div className="mt-4 divide-y divide-slate-200">
          {membersQuery.data?.map((member) => (
            <div key={member.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
              <div>
                <p className="font-medium text-slate-900">{member.full_name || member.email}</p>
                <p className="text-xs text-slate-500">{member.email}</p>
              </div>
              <div className="flex items-center gap-2">
                <select
                  aria-label={`Role for ${member.email}`}
                  value={member.role_code}
                  onChange={(e) =>
                    roleMutation.mutate({ userId: member.user_id, role: e.target.value as RoleCode })
                  }
                  className="rounded-md border border-slate-300 px-2.5 py-1 text-xs"
                >
                  {ALL_ROLE_CODES.map((role) => (
                    <option key={role} value={role}>
                      {role}
                    </option>
                  ))}
                </select>
                <Button variant="ghost" size="sm" onClick={() => removeMutation.mutate(member.user_id)}>
                  Remove
                </Button>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h2 className="text-base font-semibold text-slate-950">Invitations</h2>
        <div className="mt-4 divide-y divide-slate-200">
          {invitationsQuery.data?.length === 0 && (
            <p className="py-2 text-sm text-slate-500">No invitations sent yet.</p>
          )}
          {invitationsQuery.data?.map((inv) => (
            <div key={inv.id} className="flex items-center justify-between gap-3 py-3 text-sm">
              <div>
                <p className="font-medium text-slate-900">{inv.email}</p>
                <p className="text-xs text-slate-500">
                  Role: {inv.role_code} · Expires {new Date(inv.expires_at).toLocaleDateString()}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Badge tone={inv.status === "pending" ? "info" : "neutral"}>{inv.status}</Badge>
                {inv.status === "pending" && (
                  <Button variant="ghost" size="sm" onClick={() => revokeMutation.mutate(inv.id)}>
                    Revoke
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
