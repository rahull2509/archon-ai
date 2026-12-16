"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArchonApiError } from "@archon/api-client";
import type { Project } from "@archon/api-client";
import { AlertBanner, Badge, Button, Card, EmptyState, Skeleton } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { CreateProjectDialog } from "@/components/CreateProjectDialog";

export default function DashboardPage(): React.ReactElement {
  const client = useArchonClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"active" | "archived" | "all">("active");
  const [sortBy, setSortBy] = useState<"updated_at" | "created_at" | "name">("updated_at");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");
  const [cursor, setCursor] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  const projectsQuery = useQuery({
    queryKey: ["projects", activeOrgId, search, statusFilter, sortBy, sortOrder, cursor],
    queryFn: () =>
      client.listProjects(activeOrgId!, {
        limit: 12,
        cursor,
        q: search.trim() || undefined,
        status: statusFilter,
        sort_by: sortBy,
        sort_order: sortOrder,
      }),
    enabled: Boolean(activeOrgId),
  });

  if (!activeOrgId) {
    return <Skeleton className="h-40 w-full" />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-950">Projects</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Manage architectural projects isolated to your active organization.
          </p>
        </div>
        <Button onClick={() => setDialogOpen(true)}>New project</Button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          aria-label="Search projects"
          placeholder="Search projects..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setCursor(null);
          }}
          className="w-64 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
        />
        <select
          aria-label="Filter status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as "active" | "archived" | "all");
            setCursor(null);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="active">Active</option>
          <option value="archived">Archived</option>
          <option value="all">All (excl. deleted)</option>
        </select>
        <select
          aria-label="Sort field"
          value={`${sortBy}:${sortOrder}`}
          onChange={(e) => {
            const [field, ord] = e.target.value.split(":") as [
              "updated_at" | "created_at" | "name",
              "asc" | "desc",
            ];
            setSortBy(field);
            setSortOrder(ord);
            setCursor(null);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="updated_at:desc">Recently updated</option>
          <option value="created_at:desc">Newest created</option>
          <option value="name:asc">Name (A-Z)</option>
          <option value="name:desc">Name (Z-A)</option>
        </select>
      </div>

      {projectsQuery.isError && (
        <AlertBanner
          tone="error"
          title="Could not load projects"
          message={
            projectsQuery.error instanceof ArchonApiError
              ? projectsQuery.error.message
              : "Unexpected error loading projects."
          }
        />
      )}

      {projectsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-36" />
          <Skeleton className="h-36" />
          <Skeleton className="h-36" />
        </div>
      ) : projectsQuery.data && projectsQuery.data.items.length === 0 ? (
        <EmptyState
          title="No projects found"
          description={
            search
              ? "No projects match your current search or filter."
              : "Create your first project to start setting up plots, floor plans, and 3D models."
          }
          action={!search ? <Button onClick={() => setDialogOpen(true)}>Create project</Button> : undefined}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projectsQuery.data?.items.map((project: Project) => (
              <Link key={project.id} href={`/projects/${project.id}`} className="block">
                <Card className="h-full transition-colors hover:border-blue-400">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="font-semibold text-slate-950">{project.name}</h2>
                    <Badge tone={project.status === "archived" ? "warning" : "success"}>
                      {project.status}
                    </Badge>
                  </div>
                  <p className="mt-2 line-clamp-2 text-sm text-slate-600">
                    {project.description || "No description provided."}
                  </p>
                  <p className="mt-4 font-mono text-xs text-slate-400">
                    Updated {new Date(project.updated_at).toLocaleDateString()}
                  </p>
                </Card>
              </Link>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2 text-sm text-slate-600">
            <span>Total: {projectsQuery.data?.total ?? 0}</span>
            <div className="flex gap-2">
              {cursor && (
                <Button variant="secondary" size="sm" onClick={() => setCursor(null)}>
                  First page
                </Button>
              )}
              {projectsQuery.data?.next_cursor && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setCursor(projectsQuery.data.next_cursor)}
                >
                  Next page
                </Button>
              )}
            </div>
          </div>
        </>
      )}

      <CreateProjectDialog orgId={activeOrgId} open={dialogOpen} onClose={() => setDialogOpen(false)} />
    </div>
  );
}
