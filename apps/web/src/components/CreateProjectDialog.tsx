"use client";

import React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArchonApiError } from "@archon/api-client";
import { AlertBanner, Button } from "@archon/ui";
import { useArchonClient } from "@/lib/api";

const createProjectSchema = z.object({
  name: z.string().trim().min(2, "Project name must be at least 2 characters").max(160),
  description: z.string().trim().max(4000).optional(),
});

type FormValues = z.infer<typeof createProjectSchema>;

export function CreateProjectDialog({
  orgId,
  open,
  onClose,
}: {
  orgId: string;
  open: boolean;
  onClose: () => void;
}): React.ReactElement | null {
  const client = useArchonClient();
  const queryClient = useQueryClient();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(createProjectSchema),
    defaultValues: { name: "", description: "" },
  });

  const mutation = useMutation({
    mutationFn: (values: FormValues) =>
      client.createProject(orgId, {
        name: values.name,
        description: values.description?.trim() ? values.description.trim() : null,
      }),
    onSuccess: async () => {
      reset();
      await queryClient.invalidateQueries({ queryKey: ["projects", orgId] });
      onClose();
    },
  });

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-project-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
    >
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
        <h2 id="create-project-title" className="text-lg font-semibold text-slate-950">
          Create new project
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Initialize a project container. Plot geometry and floor plans are configured inside the studio.
        </p>

        {mutation.error && (
          <div className="mt-4">
            <AlertBanner
              tone="error"
              message={
                mutation.error instanceof ArchonApiError
                  ? mutation.error.message
                  : "Failed to create project."
              }
            />
          </div>
        )}

        <form onSubmit={handleSubmit((v) => mutation.mutate(v))} className="mt-4 space-y-4">
          <div>
            <label htmlFor="project-name" className="block text-sm font-medium text-slate-700">
              Project name
            </label>
            <input
              id="project-name"
              type="text"
              placeholder="Indiranagar Residence"
              {...register("name")}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
            {errors.name && <p className="mt-1 text-xs text-red-600">{errors.name.message}</p>}
          </div>

          <div>
            <label htmlFor="project-desc" className="block text-sm font-medium text-slate-700">
              Description (optional)
            </label>
            <textarea
              id="project-desc"
              rows={3}
              placeholder="40x60 corner plot, G+2 residential..."
              {...register("description")}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? "Creating..." : "Create project"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
