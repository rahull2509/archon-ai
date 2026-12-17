"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArchonApiError,
  type AIProposalDTO,
  type AIRunDTO,
  type CommandExecutionResponse,
  type SolvedRoomBoxDTO,
} from "@archon/api-client";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { useStudioStore } from "@/lib/studio-store";

interface StudioCopilotPanelProps {
  projectId: string;
  modelId: string;
  onProposalApplied: (res: CommandExecutionResponse) => void;
}

const QUICK_PROMPTS = [
  "Generate a 3 bedroom modern house with living, dining, kitchen, 2 bathrooms and a study",
  "Generate a compact 2 bedroom villa floor plan around 110 sqm",
  "Estimate construction materials and preliminary cost",
  "Analyze plot setbacks and validate geometry",
];

function MiniLayoutPreview({ rooms }: { rooms: SolvedRoomBoxDTO[] }): React.ReactElement | null {
  if (rooms.length === 0) return null;
  const minX = Math.min(...rooms.map((r) => r.x_mm));
  const minY = Math.min(...rooms.map((r) => r.y_mm));
  const maxX = Math.max(...rooms.map((r) => r.x_mm + r.width_mm));
  const maxY = Math.max(...rooms.map((r) => r.y_mm + r.depth_mm));
  const pad = 400;
  const vbW = Math.max(1000, maxX - minX + pad * 2);
  const vbH = Math.max(1000, maxY - minY + pad * 2);

  const zoneFill: Record<string, string> = {
    public: "rgba(59,130,246,0.22)",
    private: "rgba(16,185,129,0.22)",
    service: "rgba(245,158,11,0.22)",
    circulation: "rgba(148,163,184,0.22)",
  };

  return (
    <svg
      viewBox={`${minX - pad} ${-maxY - pad} ${vbW} ${vbH}`}
      className="h-28 w-full rounded border border-slate-700/60 bg-slate-950/70"
      aria-label="Candidate floor plan preview"
    >
      {rooms.map((r) => (
        <g key={`${r.name}-${r.x_mm}-${r.y_mm}`}>
          <rect
            x={r.x_mm}
            y={-(r.y_mm + r.depth_mm)}
            width={r.width_mm}
            height={r.depth_mm}
            fill={zoneFill[r.zone] ?? "rgba(59,130,246,0.18)"}
            stroke="#94a3b8"
            strokeWidth={120}
          />
          <text
            x={r.x_mm + r.width_mm / 2}
            y={-(r.y_mm + r.depth_mm / 2)}
            textAnchor="middle"
            dominantBaseline="middle"
            fontSize={Math.max(260, Math.min(480, r.width_mm / 6))}
            fill="#e2e8f0"
            fontFamily="sans-serif"
          >
            {r.name}
          </text>
        </g>
      ))}
    </svg>
  );
}

export function StudioCopilotPanel({
  projectId,
  modelId,
  onProposalApplied,
}: StudioCopilotPanelProps): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);

  const model = useStudioStore((s) => s.model);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const [prompt, setPrompt] = useState("");
  const [numCandidates, setNumCandidates] = useState(3);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showToolsForRun, setShowToolsForRun] = useState<string | null>(null);

  const runsQuery = useQuery({
    queryKey: ["ai-runs", activeOrgId, projectId, modelId],
    queryFn: () => client.listAIRuns(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && projectId && modelId),
  });

  const runMutation = useMutation({
    mutationFn: (text: string) =>
      client.createAIRun(activeOrgId!, projectId, modelId, {
        prompt: text,
        active_level_id: activeLevelId,
        num_candidates: numCandidates,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setPrompt("");
      void queryClient.invalidateQueries({ queryKey: ["ai-runs", activeOrgId, projectId, modelId] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ArchonApiError ? err.message : "AI Architect run failed.");
    },
  });

  const acceptMutation = useMutation({
    mutationFn: (proposalId: string) => client.acceptAIProposal(activeOrgId!, projectId, modelId, proposalId),
    onSuccess: (res) => {
      setErrorMsg(null);
      onProposalApplied(res);
      void queryClient.invalidateQueries({ queryKey: ["ai-runs", activeOrgId, projectId, modelId] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ArchonApiError ? err.message : "Could not approve proposal.");
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (proposalId: string) => client.rejectAIProposal(activeOrgId!, projectId, modelId, proposalId),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["ai-runs", activeOrgId, projectId, modelId] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ArchonApiError ? err.message : "Could not reject proposal.");
    },
  });

  const dark = editorTheme === "dark";
  const cardCls = dark
    ? "rounded border border-slate-700/80 bg-slate-950/80 p-2.5"
    : "rounded border border-slate-200 bg-slate-50 p-2.5";

  const activeLevel = model && activeLevelId ? model.levels[activeLevelId] : undefined;
  const latestRun: AIRunDTO | undefined = runsQuery.data?.[0];

  const renderProposalCard = (prop: AIProposalDTO) => {
    const m = prop.metrics;
    return (
      <div key={prop.id} className={cardCls}>
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="font-semibold text-blue-400">{prop.title}</p>
            <p className="font-mono text-[10px] opacity-65">
              Score {m.overall_score}/100 · {m.total_net_area_m2} m² · ~${Math.round(m.estimated_cost_usd).toLocaleString()}
            </p>
          </div>
          <span
            className={`rounded px-1.5 py-0.5 font-mono text-[10px] uppercase ${
              prop.status === "accepted"
                ? "bg-emerald-500/20 text-emerald-400"
                : prop.status === "rejected"
                  ? "bg-slate-700/60 text-slate-400"
                  : "bg-blue-500/20 text-blue-300"
            }`}
          >
            {prop.status}
          </span>
        </div>

        {prop.rooms.length > 0 && (
          <div className="mt-2">
            <MiniLayoutPreview rooms={prop.rooms} />
          </div>
        )}

        <div className="mt-2 grid grid-cols-3 gap-1 font-mono text-[10px] opacity-80">
          <div>Compact: {Math.round(m.compactness_ratio * 100)}%</div>
          <div>Adjacency: {Math.round(m.adjacency_satisfaction * 100)}%</div>
          <div>Daylight: {Math.round(m.daylight_access_ratio * 100)}%</div>
        </div>
        <p className="mt-1.5 text-[11px] leading-snug opacity-80">{prop.rationale}</p>

        {prop.status === "pending" && (
          <div className="mt-2.5 flex gap-1.5">
            <button
              type="button"
              disabled={acceptMutation.isPending || rejectMutation.isPending}
              onClick={() => acceptMutation.mutate(prop.id)}
              className="flex-1 rounded bg-blue-600 py-1 text-[11px] font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {acceptMutation.isPending ? "Applying…" : "Approve & Apply"}
            </button>
            <button
              type="button"
              disabled={acceptMutation.isPending || rejectMutation.isPending}
              onClick={() => rejectMutation.mutate(prop.id)}
              className="rounded border border-slate-600 px-2.5 py-1 text-[11px] opacity-80 hover:opacity-100"
            >
              Reject
            </button>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="flex flex-1 flex-col space-y-3 p-3">
      <div>
        <div className="flex items-center justify-between">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-blue-400">
            AI Architect Copilot
          </h2>
          <span className="font-mono text-[10px] opacity-65">CP-SAT + CBM</span>
        </div>
        <p className="mt-0.5 text-[10px] opacity-70">
          Context: <span className="font-mono">{activeLevel?.name ?? "Level"}</span> · Rev{" "}
          {model?.revision ?? 0} · {selectedIds.length} selected
        </p>
      </div>

      {/* Prompt composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (prompt.trim().length < 3) return;
          runMutation.mutate(prompt.trim());
        }}
        className="space-y-2"
      >
        <textarea
          rows={3}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Describe a floor plan (e.g. '3BR house with open living, dining, kitchen, 2 baths, study') or ask to analyze/estimate..."
          className={`w-full rounded border px-2 py-1.5 text-xs ${
            dark
              ? "border-slate-700 bg-slate-950 text-slate-100 placeholder:text-slate-500"
              : "border-slate-300 bg-white text-slate-900"
          }`}
        />
        <div className="flex items-center justify-between gap-2">
          <label className="flex items-center gap-1 text-[10px] opacity-75">
            <span>Options:</span>
            <select
              value={numCandidates}
              onChange={(e) => setNumCandidates(Number(e.target.value))}
              className={`rounded border px-1.5 py-0.5 text-[11px] ${
                dark ? "border-slate-700 bg-slate-950 text-slate-100" : "border-slate-300 bg-white"
              }`}
            >
              <option value={1}>1</option>
              <option value={2}>2</option>
              <option value={3}>3</option>
            </select>
          </label>
          <button
            type="submit"
            disabled={runMutation.isPending || prompt.trim().length < 3}
            className="rounded bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-40"
          >
            {runMutation.isPending ? "Solving…" : "Run AI Architect"}
          </button>
        </div>
      </form>

      {/* Quick architectural prompts */}
      <div className="flex flex-wrap gap-1">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => setPrompt(q)}
            className={`truncate rounded border px-1.5 py-0.5 text-[10px] ${
              dark
                ? "border-slate-700/80 bg-slate-800/60 text-slate-300 hover:bg-slate-800"
                : "border-slate-200 bg-slate-100 text-slate-700 hover:bg-slate-200"
            }`}
          >
            {q.slice(0, 34)}…
          </button>
        ))}
      </div>

      {errorMsg && (
        <div className="rounded border border-red-500/40 bg-red-500/10 p-2 text-[11px] text-red-300">
          {errorMsg}
        </div>
      )}

      {/* Latest Run Results & Candidate Proposals */}
      {latestRun && (
        <div className="space-y-2.5 border-t border-slate-800 pt-2.5">
          <div className="flex items-center justify-between font-mono text-[10px] opacity-75">
            <span>
              {latestRun.intent.toUpperCase()} · {latestRun.provider}
            </span>
            <span>{latestRun.status}</span>
          </div>
          <p className="text-[11px] leading-relaxed">{latestRun.summary}</p>

          <div className="rounded border border-amber-500/30 bg-amber-500/10 p-2 text-[10px] leading-snug text-amber-200">
            {latestRun.advisory_notice}
          </div>

          {latestRun.proposals.length > 0 && (
            <div className="space-y-2">{latestRun.proposals.map(renderProposalCard)}</div>
          )}

          {/* Audited Tool Log Toggle */}
          {latestRun.tool_invocations.length > 0 && (
            <div>
              <button
                type="button"
                onClick={() =>
                  setShowToolsForRun((prev) => (prev === latestRun.id ? null : latestRun.id))
                }
                className="font-mono text-[10px] text-blue-400 hover:underline"
              >
                {showToolsForRun === latestRun.id ? "Hide" : "Show"} audited tool log (
                {latestRun.tool_invocations.length})
              </button>
              {showToolsForRun === latestRun.id && (
                <div className="mt-1.5 space-y-1 font-mono text-[10px]">
                  {latestRun.tool_invocations.map((t) => (
                    <div key={t.id} className="flex items-center justify-between rounded bg-slate-950/60 px-2 py-1">
                      <span>{t.tool_name}</span>
                      <span className={t.status === "ok" ? "text-emerald-400" : "text-red-400"}>
                        {t.status} · {t.latency_ms.toFixed(1)}ms
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
