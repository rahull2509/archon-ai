"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArchonApiError } from "@archon/api-client";
import { AlertBanner, Button, Card } from "@archon/ui";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";

const createOrgSchema = z.object({
  name: z.string().trim().min(2, "Organization name must be at least 2 characters").max(120),
  slug: z
    .string()
    .trim()
    .regex(/^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$/, "Use lowercase letters, numbers, and hyphens (3-64 chars)"),
});

type FormValues = z.infer<typeof createOrgSchema>;

export default function OnboardingPage(): React.ReactElement {
  const router = useRouter();
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const setActiveOrgId = useOrgStore((s) => s.setActiveOrgId);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(createOrgSchema),
    defaultValues: { name: "", slug: "" },
  });

  const mutation = useMutation({
    mutationFn: (values: FormValues) => client.createOrganization(values),
    onSuccess: async (org) => {
      setActiveOrgId(org.id);
      await queryClient.invalidateQueries({ queryKey: ["organizations"] });
      router.push("/dashboard");
    },
  });

  const handleNameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const slugified = e.target.value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 64);
    setValue("slug", slugified, { shouldValidate: false });
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <Card className="w-full max-w-md">
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-blue-600">
          Organization Setup
        </p>
        <h1 className="mt-1 text-xl font-bold text-slate-950">Create your studio workspace</h1>
        <p className="mt-1 text-sm text-slate-600">
          Projects, teams, and building models are isolated per organization.
        </p>

        {mutation.error && (
          <div className="mt-4">
            <AlertBanner
              tone="error"
              message={
                mutation.error instanceof ArchonApiError
                  ? mutation.error.message
                  : "Failed to create organization."
              }
            />
          </div>
        )}

        <form onSubmit={handleSubmit((v) => mutation.mutate(v))} className="mt-5 space-y-4">
          <div>
            <label htmlFor="org-name" className="block text-sm font-medium text-slate-700">
              Organization name
            </label>
            <input
              id="org-name"
              type="text"
              placeholder="Atelier Meridian"
              {...register("name", { onChange: handleNameChange })}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
            {errors.name && <p className="mt-1 text-xs text-red-600">{errors.name.message}</p>}
          </div>

          <div>
            <label htmlFor="org-slug" className="block text-sm font-medium text-slate-700">
              URL slug
            </label>
            <input
              id="org-slug"
              type="text"
              placeholder="atelier-meridian"
              {...register("slug")}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
            {errors.slug && <p className="mt-1 text-xs text-red-600">{errors.slug.message}</p>}
          </div>

          <Button type="submit" disabled={mutation.isPending} className="w-full">
            {mutation.isPending ? "Creating workspace..." : "Create organization"}
          </Button>
        </form>
      </Card>
    </main>
  );
}
