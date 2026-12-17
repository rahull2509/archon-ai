"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArchonApiError,
  type CommandExecutionResponse,
  type DesignMemoryDTO,
  type ExtractPlanResponseDTO,
  type WhatIfResultDTO,
} from "@archon/api-client";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { useStudioStore } from "@/lib/studio-store";

interface StudioIntelligencePanelProps {
  projectId: string;
  modelId: string;
  onProposalApplied: (res: CommandExecutionResponse) => void;
}

type IntelTab = "performance" | "whatif" | "memory" | "import";

export function StudioIntelligencePanel({
  projectId,
  modelId,
  onProposalApplied,
}: StudioIntelligencePanelProps): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const model = useStudioStore((s) => s.model);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const [tab, setTab] = useState<IntelTab>("performance");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // What-if controls
  const [glazingPct, setGlazingPct] = useState(20);
  const [wallDeltaMm, setWallDeltaMm] = useState(50);
  const [northDeg, setNorthDeg] = useState(0);
  const [toCasement, setToCasement] = useState(true);
  const [whatIfResult, setWhatIfResult] = useState<WhatIfResultDTO | null>(null);

  // Memory form
  const [memKind, setMemKind] = useState<DesignMemoryDTO["kind"]>("preference");
  const [memContent, setMemContent] = useState("");
  const [memTags, setMemTags] = useState("");

  // SVG import state
  const [extractResult, setExtractResult] = useState<ExtractPlanResponseDTO | null>(null);

  const analysesQuery = useQuery({
    queryKey: ["ai-analyses", activeOrgId, projectId, modelId],
    queryFn: () => client.listDesignAnalyses(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && projectId && modelId),
  });

  const memoriesQuery = useQuery({
    queryKey: ["ai-memories", activeOrgId, projectId],
    queryFn: () => client.listProjectMemories(activeOrgId!, projectId),
    enabled: Boolean(activeOrgId && projectId),
  });

  const analyzeMutation = useMutation({
    mutationFn: () => client.analyzeDesignModel(activeOrgId!, projectId, modelId),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["ai-analyses", activeOrgId, projectId, modelId] });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : "Analysis failed."),
  });

  const optimizeMutation = useMutation({
    mutationFn: () => client.optimizeDesignModel(activeOrgId!, projectId, modelId, activeLevelId),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["ai-runs", activeOrgId, projectId, modelId] });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : "Optimization failed."),
  });

  const acceptMutation = useMutation({
    mutationFn: (proposalId: string) => client.acceptAIProposal(activeOrgId!, projectId, modelId, proposalId),
    onSuccess: (res) => {
      setErrorMsg(null);
      setExtractResult(null);
      onProposalApplied(res);
      void queryClient.invalidateQueries({ queryKey: ["ai-analyses", activeOrgId, projectId, modelId] });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : "Approval failed."),
  });

  const whatIfMutation = useMutation({
    mutationFn: () =>
      client.runWhatIfSimulation(activeOrgId!, projectId, modelId, {
        name: `Glazing ${glazingPct >= 0 ? "+" : ""}${glazingPct}% · Wall +${wallDeltaMm}mm`,
        glazing_scale_pct: glazingPct,
        exterior_wall_thickness_delta_mm: wallDeltaMm,
        true_north_deg: northDeg,
        upgrade_windows_to_casement: toCasement,
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setWhatIfResult(res);
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : "Simulation failed."),
  });

  const addMemoryMutation = useMutation({
    mutationFn: () =>
      client.createProjectMemory(activeOrgId!, projectId, {
        kind: memKind,
        content: memContent.trim(),
        tags: memTags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        source_revision: model?.revision ?? null,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setMemContent("");
      setMemTags("");
      void queryClient.invalidateQueries({ queryKey: ["ai-memories", activeOrgId, projectId] });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : "Failed to save memory."),
  });

  const delMemoryMutation = useMutation({
    mutationFn: (id: string) => client.deleteProjectMemory(activeOrgId!, projectId, id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ai-memories", activeOrgId, projectId] });
    },
  });

  const extractMutation = useMutation({
    mutationFn: (vars: { filename: string; svg_content: string }) =>
      client.extractFloorPlan(activeOrgId!, projectId, modelId, {
        filename: vars.filename,
        svg_content: vars.svg_content,
        active_level_id: activeLevelId,
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setExtractResult(res);
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : "Plan extraction failed."),
  });

  const dark = editorTheme === "dark";
  const boxCls = dark
    ? "rounded border border-slate-700/80 bg-slate-950/75 p-2"
    : "rounded border border-slate-200 bg-slate-50 p-2";
  const inputCls = dark
    ? "mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100"
    : "mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900";

  const latest = analysesQuery.data?.[0]?.report;

  return (
    <div className="flex flex-1 flex-col space-y-3 p-3">
      <div className="flex items-center justify-between">
        <h2 className="text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
          Building Intelligence
        </h2>
        <span className="font-mono text-[10px] opacity-60">Advisory</span>
      </div>

      {/* Tabs */}
      <div className="grid grid-cols-4 gap-1 rounded bg-slate-800/50 p-0.5 text-[10px]">
        {(
          [
            { id: "performance", label: "Perf" },
            { id: "whatif", label: "What-If" },
            { id: "memory", label: "Memory" },
            { id: "import", label: "Import" },
          ] as Array<{ id: IntelTab; label: string }>
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded py-1 font-medium ${
              tab === t.id ? "bg-blue-600 text-white" : "opacity-75 hover:opacity-100"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {errorMsg && (
        <div className="rounded border border-red-500/40 bg-red-500/10 p-2 text-[11px] text-red-300">
          {errorMsg}
        </div>
      )}

      {/* TAB 1: Daylight, Ventilation, Energy & Advisory Rules */}
      {tab === "performance" && (
        <div className="space-y-2.5">
          <div className="flex gap-1.5">
            <button
              type="button"
              disabled={analyzeMutation.isPending}
              onClick={() => analyzeMutation.mutate()}
              className="flex-1 rounded bg-blue-600 py-1.5 text-[11px] font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {analyzeMutation.isPending ? "Analyzing…" : "Run Full Analysis"}
            </button>
            <button
              type="button"
              disabled={optimizeMutation.isPending}
              onClick={() => optimizeMutation.mutate()}
              className="rounded border border-emerald-500/40 px-2.5 py-1.5 text-[11px] text-emerald-300 hover:bg-emerald-500/15 disabled:opacity-50"
            >
              {optimizeMutation.isPending ? "…" : "Optimize"}
            </button>
          </div>

          {optimizeMutation.data?.proposals[0] && (
            <div className="rounded border border-emerald-500/40 bg-emerald-500/10 p-2 text-[11px]">
              <p className="font-semibold text-emerald-300">{optimizeMutation.data.proposals[0].title}</p>
              <p className="mt-1 opacity-90">{optimizeMutation.data.proposals[0].rationale}</p>
              <button
                type="button"
                disabled={acceptMutation.isPending}
                onClick={() => acceptMutation.mutate(optimizeMutation.data!.proposals[0]!.id)}
                className="mt-2 w-full rounded bg-emerald-600 py-1 font-medium text-white hover:bg-emerald-500"
              >
                Approve & Apply Optimization
              </button>
            </div>
          )}

          {latest ? (
            <>
              <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px]">
                <div className={boxCls}>
                  <span className="block text-[10px] opacity-60">Overall Score</span>
                  <span className="text-sm font-bold text-emerald-400">
                    {latest.overall_performance_score}/100
                  </span>
                </div>
                <div className={boxCls}>
                  <span className="block text-[10px] opacity-60">Avg Daylight DF</span>
                  {latest.daylight.average_daylight_factor_pct}% (WFR{" "}
                  {(latest.daylight.overall_window_to_floor_ratio * 100).toFixed(1)}%)
                </div>
                <div className={boxCls}>
                  <span className="block text-[10px] opacity-60">Cross-Vent</span>
                  {Math.round(latest.ventilation.cross_ventilated_ratio * 100)}% rooms
                </div>
                <div className={boxCls}>
                  <span className="block text-[10px] opacity-60">Energy EUI</span>
                  {latest.energy.estimated_eui_kwh_m2_yr} kWh/m²·yr
                </div>
              </div>

              <div className={boxCls}>
                <p className="mb-1 text-[10px] font-semibold uppercase opacity-70">
                  Advisory Rules ({latest.advisory_compliance.pass_count} pass ·{" "}
                  {latest.advisory_compliance.warning_count} warn ·{" "}
                  {latest.advisory_compliance.fail_count} fail)
                </p>
                <div className="max-h-44 space-y-1 overflow-y-auto">
                  {latest.advisory_compliance.findings.map((f, idx) => (
                    <button
                      key={`${f.rule_id}-${f.entity_id}-${idx}`}
                      type="button"
                      onClick={() => setSelectedIds([f.entity_id])}
                      className="block w-full rounded bg-slate-900/60 px-2 py-1 text-left text-[10px] hover:bg-slate-800"
                    >
                      <span
                        className={
                          f.status === "pass"
                            ? "font-mono text-emerald-400"
                            : f.status === "advisory_warning"
                              ? "font-mono text-amber-400"
                              : "font-mono text-red-400"
                        }
                      >
                        [{f.rule_id}] {f.measured_value}
                      </span>{" "}
                      <span className="opacity-80">{f.message}</span>
                    </button>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <p className="text-[11px] opacity-65">
              Run analysis to compute deterministic daylight, cross-ventilation, thermal EUI, and advisory
              residential code findings.
            </p>
          )}
        </div>
      )}

      {/* TAB 2: What-If Simulation */}
      {tab === "whatif" && (
        <div className="space-y-2.5">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[10px] opacity-70">Glazing Scale (%)</label>
              <input
                type="number"
                min={-40}
                max={80}
                step={5}
                value={glazingPct}
                onChange={(e) => setGlazingPct(Number(e.target.value))}
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[10px] opacity-70">Ext Wall +mm</label>
              <input
                type="number"
                min={-50}
                max={200}
                step={25}
                value={wallDeltaMm}
                onChange={(e) => setWallDeltaMm(Number(e.target.value))}
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[10px] opacity-70">True North (°)</label>
              <input
                type="number"
                min={0}
                max={355}
                step={15}
                value={northDeg}
                onChange={(e) => setNorthDeg(Number(e.target.value))}
                className={inputCls}
              />
            </div>
            <label className="flex items-end gap-1.5 pb-1 text-[11px]">
              <input
                type="checkbox"
                checked={toCasement}
                onChange={(e) => setToCasement(e.target.checked)}
                className="accent-blue-600"
              />
              <span>Casement</span>
            </label>
          </div>
          <button
            type="button"
            disabled={whatIfMutation.isPending}
            onClick={() => whatIfMutation.mutate()}
            className="w-full rounded bg-blue-600 py-1.5 text-[11px] font-medium text-white hover:bg-blue-500"
          >
            {whatIfMutation.isPending ? "Simulating…" : "Run What-If Simulation"}
          </button>

          {whatIfResult && (
            <div className={`${boxCls} space-y-1.5 text-[11px]`}>
              <p className="font-semibold text-blue-400">{whatIfResult.scenario_name}</p>
              <p className="opacity-85">{whatIfResult.summary}</p>
              <div className="grid grid-cols-2 gap-1 font-mono text-[10px]">
                <div>Score Δ: {whatIfResult.deltas.delta_performance_score >= 0 ? "+" : ""}{whatIfResult.deltas.delta_performance_score}</div>
                <div>DF Δ: {whatIfResult.deltas.delta_daylight_factor_pct >= 0 ? "+" : ""}{whatIfResult.deltas.delta_daylight_factor_pct}%</div>
                <div>EUI Δ: {whatIfResult.deltas.delta_eui_kwh_m2_yr >= 0 ? "+" : ""}{whatIfResult.deltas.delta_eui_kwh_m2_yr}</div>
                <div>Cost Δ: ${Math.round(whatIfResult.deltas.delta_estimated_cost_usd).toLocaleString()}</div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Project Design Memory */}
      {tab === "memory" && (
        <div className="space-y-2.5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (memContent.trim().length < 3) return;
              addMemoryMutation.mutate();
            }}
            className="space-y-1.5"
          >
            <select
              value={memKind}
              onChange={(e) => setMemKind(e.target.value as DesignMemoryDTO["kind"])}
              className={inputCls}
            >
              <option value="preference">Preference</option>
              <option value="constraint">Constraint</option>
              <option value="decision">Decision</option>
              <option value="material">Material</option>
              <option value="feedback">Feedback</option>
            </select>
            <textarea
              rows={2}
              value={memContent}
              onChange={(e) => setMemContent(e.target.value)}
              placeholder="e.g. Client prefers north-facing study and natural oak flooring"
              className={inputCls}
            />
            <input
              value={memTags}
              onChange={(e) => setMemTags(e.target.value)}
              placeholder="Tags (comma-separated, e.g. daylight, oak)"
              className={inputCls}
            />
            <button
              type="submit"
              disabled={addMemoryMutation.isPending || memContent.trim().length < 3}
              className="w-full rounded bg-blue-600 py-1 text-[11px] font-medium text-white hover:bg-blue-500 disabled:opacity-40"
            >
              Save Project Memory
            </button>
          </form>

          <div className="max-h-48 space-y-1.5 overflow-y-auto">
            {(memoriesQuery.data ?? []).map((m) => (
              <div key={m.id} className={`${boxCls} flex items-start justify-between gap-2 text-[11px]`}>
                <div>
                  <span className="font-mono text-[9px] uppercase text-blue-400">{m.kind}</span>
                  <p className="mt-0.5 leading-snug">{m.content}</p>
                </div>
                <button
                  type="button"
                  onClick={() => delMemoryMutation.mutate(m.id)}
                  className="text-[10px] text-red-400 hover:underline"
                >
                  Del
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: Multimodal Plan Extraction (SVG -> Human Confirmation) */}
      {tab === "import" && (
        <div className="space-y-2.5">
          <p className="text-[11px] opacity-75">
            Upload a vector SVG floor-plan sketch. ARCHON extracts rooms & walls with an explicit confidence
            score and requires human confirmation before committing.
          </p>
          <input
            type="file"
            accept=".svg,image/svg+xml"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              const reader = new FileReader();
              reader.onload = () => {
                if (typeof reader.result === "string") {
                  extractMutation.mutate({ filename: file.name, svg_content: reader.result });
                }
              };
              reader.readAsText(file);
            }}
            className="block w-full text-[11px]"
          />

          {extractResult && (
            <div className={`${boxCls} space-y-2 text-[11px]`}>
              <div className="flex justify-between font-mono text-[10px]">
                <span>{extractResult.source_filename}</span>
                <span className="text-emerald-400">
                  Confidence {Math.round(extractResult.confidence * 100)}%
                </span>
              </div>
              {extractResult.warnings.map((w, i) => (
                <p key={i} className="text-[10px] text-amber-300">
                  {w}
                </p>
              ))}
              {extractResult.run.proposals[0] && (
                <button
                  type="button"
                  disabled={acceptMutation.isPending}
                  onClick={() => acceptMutation.mutate(extractResult.run.proposals[0]!.id)}
                  className="w-full rounded bg-blue-600 py-1.5 font-medium text-white hover:bg-blue-500"
                >
                  Confirm & Apply Extracted Plan
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
