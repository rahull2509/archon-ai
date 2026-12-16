"use client";

import React, { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArchonApiError } from "@archon/api-client";
import { AlertBanner, Button, Card } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

function AcceptInvitationForm(): React.ReactElement {
  const searchParams = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const router = useRouter();
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const setActiveOrgId = useOrgStore((s) => s.setActiveOrgId);

  const mutation = useMutation({
    mutationFn: (rawToken: string) => client.acceptInvitation(rawToken.trim()),
    onSuccess: async (org) => {
      setActiveOrgId(org.id);
      await queryClient.invalidateQueries({ queryKey: ["organizations"] });
      router.push("/dashboard");
    },
  });

  return (
    <Card className="w-full max-w-md">
      <h1 className="text-xl font-bold text-slate-950">Accept organization invitation</h1>
      <p className="mt-1 text-sm text-slate-600">
        Paste your invitation token to join the organization with your verified account email.
      </p>

      {mutation.error && (
        <div className="mt-4">
          <AlertBanner
            tone="error"
            message={
              mutation.error instanceof ArchonApiError
                ? mutation.error.message
                : "Could not accept invitation."
            }
          />
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate(token);
        }}
        className="mt-5 space-y-4"
      >
        <div>
          <label htmlFor="inv-token" className="block text-sm font-medium text-slate-700">
            Invitation token
          </label>
          <input
            id="inv-token"
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
          />
        </div>
        <Button type="submit" disabled={mutation.isPending || token.trim().length < 16} className="w-full">
          {mutation.isPending ? "Joining organization..." : "Accept invitation"}
        </Button>
      </form>
    </Card>
  );
}

export default function AcceptInvitationPage(): React.ReactElement {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <Suspense fallback={<p className="text-sm text-slate-500">Loading invitation...</p>}>
        <AcceptInvitationForm />
      </Suspense>
    </main>
  );
}
