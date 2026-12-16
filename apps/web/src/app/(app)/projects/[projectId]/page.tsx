"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ALL_ROLE_CODES, ArchonApiError } from "@archon/api-client";
import type { RoleCode } from "@archon/api-client";
import { AlertBanner, Badge, Button, Card, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

export default function ProjectSettingsPage(): React.ReactElement {
  const params = useParams<{ projectId: string }>();
  const projectId = params.projectId;
  const router = useRouter();
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedRole, setSelectedRole] = useState<RoleCode>("architect");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const projectQuery = useQuery({
    queryKey: ["project", activeOrgId, projectId],
    queryFn: () => client.getProject(activeOrgId!, projectId),
    enabled: Boolean(activeOrgId && projectId),
  });

  const projectMembersQuery = useQuery({
    queryKey: ["project-members", activeOrgId, projectId],
    queryFn: () => client.listProjectMembers(activeOrgId!, projectId),
    enabled: Boolean(activeOrgId && projectId),
  });

  const orgMembersQuery = useQuery({
    queryKey: ["members", activeOrgId],
    queryFn: () => client.listMembers(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  useEffect(() => {
    if (projectQuery.data) {
      setName(projectQuery.data.name);
      setDescription(projectQuery.data.description ?? "");
    }
  }, [projectQuery.data]);

  const onError = (err: unknown) => {
    setErrorMsg(err instanceof ArchonApiError ? err.message : "Operation failed.");
  };

  const updateMutation = useMutation({
    mutationFn: () =>
      client.updateProject(activeOrgId!, projectId, {
        name: name.trim(),
        description: description.trim() || null,
      }),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["project", activeOrgId, projectId] });
      await queryClient.invalidateQueries({ queryKey: ["projects", activeOrgId] });
    },
    onError,
  });

  const archiveMutation = useMutation({
    mutationFn: () =>
      projectQuery.data?.status === "archived"
        ? client.restoreProject(activeOrgId!, projectId)
        : client.archiveProject(activeOrgId!, projectId),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["project", activeOrgId, projectId] });
      await queryClient.invalidateQueries({ queryKey: ["projects", activeOrgId] });
    },
    onError,
  });

  const deleteMutation = useMutation({
    mutationFn: () => client.deleteProject(activeOrgId!, projectId, true),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["projects", activeOrgId] });
      router.push("/dashboard");
    },
    onError,
  });

  const addMemberMutation = useMutation({
    mutationFn: () => client.addProjectMember(activeOrgId!, projectId, selectedUserId, selectedRole),
    onSuccess: async () => {
      setErrorMsg(null);
      setSelectedUserId("");
      await queryClient.invalidateQueries({ queryKey: ["project-members", activeOrgId, projectId] });
    },
    onError,
  });

  const removeMemberMutation = useMutation({
    mutationFn: (userId: string) => client.removeProjectMember(activeOrgId!, projectId, userId),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["project-members", activeOrgId, projectId] });
    },
    onError,
  });

  if (!activeOrgId || projectQuery.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  if (projectQuery.isError || !projectQuery.data) {
    return (
      <AlertBanner
        tone="error"
        title="Project unavailable"
        message={
          projectQuery.error instanceof ArchonApiError
            ? projectQuery.error.message
            : "Could not load project details."
        }
      />
    );
  }

  const project = projectQuery.data;
  const assignedIds = new Set(projectMembersQuery.data?.map((m) => m.user_id) ?? []);
  const availableOrgMembers = (orgMembersQuery.data ?? []).filter((m) => !assignedIds.has(m.user_id));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-950">{project.name}</h1>
          <Badge tone={project.status === "archived" ? "warning" : "success"}>{project.status}</Badge>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" disabled={archiveMutation.isPending} onClick={() => archiveMutation.mutate()}>
            {project.status === "archived" ? "Restore project" : "Archive project"}
          </Button>
          <Button
            variant="danger"
            disabled={deleteMutation.isPending}
            onClick={() => {
              if (window.confirm("Delete this project? Audit history will be preserved.")) {
                deleteMutation.mutate();
              }
            }}
          >
            Delete project
          </Button>
        </div>
      </div>

      {errorMsg && <AlertBanner tone="error" message={errorMsg} />}

      <Card>
        <h2 className="text-base font-semibold text-slate-950">Project metadata</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateMutation.mutate();
          }}
          className="mt-4 max-w-xl space-y-4"
        >
          <div>
            <label htmlFor="edit-project-name" className="block text-sm font-medium text-slate-700">
              Name
            </label>
            <input
              id="edit-project-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={project.status === "archived"}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="edit-project-desc" className="block text-sm font-medium text-slate-700">
              Description
            </label>
            <textarea
              id="edit-project-desc"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={project.status === "archived"}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <Button type="submit" disabled={updateMutation.isPending || project.status === "archived"}>
            {updateMutation.isPending ? "Saving..." : "Save changes"}
          </Button>
        </form>
      </Card>

      <Card>
        <h2 className="text-base font-semibold text-slate-950">Project team</h2>
        <div className="mt-4 space-y-3">
          {projectMembersQuery.data?.map((pm) => (
            <div
              key={pm.id}
              className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-sm"
            >
              <div>
                <p className="font-medium text-slate-900">{pm.full_name || pm.email}</p>
                <p className="text-xs text-slate-500">{pm.email}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge tone="info">{pm.role_code}</Badge>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => removeMemberMutation.mutate(pm.user_id)}
                >
                  Remove
                </Button>
              </div>
            </div>
          ))}
        </div>

        {availableOrgMembers.length > 0 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (selectedUserId) addMemberMutation.mutate();
            }}
            className="mt-4 flex flex-wrap items-end gap-2 border-t border-slate-200 pt-4"
          >
            <select
              aria-label="Select organization member"
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">Select member...</option>
              {availableOrgMembers.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.email}
                </option>
              ))}
            </select>
            <select
              aria-label="Project member role"
              value={selectedRole}
              onChange={(e) => setSelectedRole(e.target.value as RoleCode)}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            >
              {ALL_ROLE_CODES.map((role) => (
                <option key={role} value={role}>
                  {role}
                </option>
              ))}
            </select>
            <Button type="submit" disabled={!selectedUserId || addMemberMutation.isPending}>
              Add to project
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}
