"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArchonApiError,
  type BudgetOptimizationReportDTO,
  type PriceBookSummaryDTO,
} from "@archon/api-client";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { useStudioStore } from "@/lib/studio-store";

interface StudioConstructionPanelProps {
  projectId: string;
  modelId: string;
}

type ConstructionTab = "boq" | "budget" | "schedule" | "rates";

function fmtMoney(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
  }
}

export function StudioConstructionPanel({
  projectId,
  modelId,
}: StudioConstructionPanelProps): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const [tab, setTab] = useState<ConstructionTab>("boq");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Selected price book (either "builtin:<REGION>" or "org:<UUID>")
  const [bookChoice, setBookChoice] = useState("builtin:US-NAT");
  const [overheadPct, setOverheadPct] = useState<number>(10);
  const [contingencyPct, setContingencyPct] = useState<number>(8);

  // Budget VE state
  const [targetBudget, setTargetBudget] = useState<number>(180000);
  const [veReport, setVeReport] = useState<BudgetOptimizationReportDTO | null>(null);

  // Schedule state
  const [startDate, setStartDate] = useState<string>("2026-02-02");

  // Material search & custom price book form
  const [matSearch, setMatSearch] = useState("");
  const [pbCode, setPbCode] = useState("");
  const [pbName, setPbName] = useState("");
  const [pbBaseRegion, setPbBaseRegion] = useState("US-NAT");
  const [pbCurrency, setPbCurrency] = useState("USD");
  const [pbMatMult, setPbMatMult] = useState(1.05);
  const [pbLabMult, setPbLabMult] = useState(1.1);

  const priceBooksQuery = useQuery({
    queryKey: ["construction-price-books", activeOrgId],
    queryFn: () => client.listPriceBooks(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const estimatesQuery = useQuery({
    queryKey: ["construction-estimates", activeOrgId, projectId, modelId],
    queryFn: () => client.listConstructionEstimates(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && projectId && modelId),
  });

  const schedulesQuery = useQuery({
    queryKey: ["construction-schedules", activeOrgId, projectId, modelId],
    queryFn: () => client.listConstructionSchedules(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && projectId && modelId),
  });

  const materialsQuery = useQuery({
    queryKey: ["construction-materials", activeOrgId, matSearch],
    queryFn: () => client.listMaterialsCatalog(activeOrgId!, matSearch ? { q: matSearch } : undefined),
    enabled: Boolean(activeOrgId && tab === "rates"),
  });

  const resolveSelection = (): { region_code: string; price_book_id: string | null } => {
    if (bookChoice.startsWith("org:")) {
      const id = bookChoice.slice(4);
      const found = priceBooksQuery.data?.find((b) => b.id === id);
      return { region_code: found?.region_code ?? "US-NAT", price_book_id: id };
    }
    return { region_code: bookChoice.replace(/^builtin:/, ""), price_book_id: null };
  };

  const estimateMutation = useMutation({
    mutationFn: () => {
      const sel = resolveSelection();
      return client.createConstructionEstimate(activeOrgId!, projectId, modelId, {
        region_code: sel.region_code,
        price_book_id: sel.price_book_id,
        overhead_pct: overheadPct,
        contingency_pct: contingencyPct,
      });
    },
    onSuccess: (created) => {
      setErrorMsg(null);
      if (created.estimated_mid > 0) {
        setTargetBudget(Math.round(created.estimated_mid * 0.88));
      }
      void queryClient.invalidateQueries({
        queryKey: ["construction-estimates", activeOrgId, projectId, modelId],
      });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : String(err)),
  });

  const veMutation = useMutation({
    mutationFn: () => {
      const sel = resolveSelection();
      return client.optimizeConstructionBudget(activeOrgId!, projectId, modelId, {
        target_budget: targetBudget,
        region_code: sel.region_code,
        price_book_id: sel.price_book_id,
      });
    },
    onSuccess: (res) => {
      setErrorMsg(null);
      setVeReport(res);
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : String(err)),
  });

  const scheduleMutation = useMutation({
    mutationFn: () => {
      const sel = resolveSelection();
      return client.createConstructionSchedule(activeOrgId!, projectId, modelId, {
        start_date: startDate || null,
        region_code: sel.region_code,
      });
    },
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({
        queryKey: ["construction-schedules", activeOrgId, projectId, modelId],
      });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : String(err)),
  });

  const createBookMutation = useMutation({
    mutationFn: () =>
      client.createPriceBook(activeOrgId!, {
        code: pbCode.trim().toUpperCase(),
        name: pbName.trim(),
        region_code: pbCode.trim().toUpperCase(),
        base_region_code: pbBaseRegion,
        currency: pbCurrency.trim().toUpperCase(),
        material_multiplier: pbMatMult,
        labor_multiplier: pbLabMult,
      }),
    onSuccess: (created) => {
      setErrorMsg(null);
      setPbCode("");
      setPbName("");
      if (created.id) {
        setBookChoice(`org:${created.id}`);
      }
      void queryClient.invalidateQueries({ queryKey: ["construction-price-books", activeOrgId] });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : String(err)),
  });

  const deleteBookMutation = useMutation({
    mutationFn: (id: string) => client.deletePriceBook(activeOrgId!, id),
    onSuccess: () => {
      setBookChoice("builtin:US-NAT");
      void queryClient.invalidateQueries({ queryKey: ["construction-price-books", activeOrgId] });
    },
    onError: (err) => setErrorMsg(err instanceof ArchonApiError ? err.message : String(err)),
  });

  const handleExportCsv = async (estimateId: string, filenameBase: string) => {
    if (!activeOrgId) return;
    try {
      setErrorMsg(null);
      const csvText = await client.downloadEstimateCsv(activeOrgId, projectId, modelId, estimateId);
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filenameBase}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "CSV export failed");
    }
  };

  const latestEstimate = estimatesQuery.data?.[0] ?? null;
  const latestSchedule = schedulesQuery.data?.[0] ?? null;
  const orgBooks = useMemo(
    () => (priceBooksQuery.data ?? []).filter((b): b is PriceBookSummaryDTO => b.source === "organization"),
    [priceBooksQuery.data]
  );

  const dark = editorTheme === "dark";
  const borderCls = dark ? "border-slate-800" : "border-slate-200";
  const cardCls = dark ? "border-slate-800 bg-slate-950/70" : "border-slate-200 bg-slate-50";
  const inputCls = dark
    ? "w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-100"
    : "w-full rounded border border-slate-300 bg-white px-2 py-1 text-[11px] text-slate-900";

  return (
    <div className={`flex flex-1 flex-col border-t ${borderCls}`}>
      <div className={`flex items-center justify-between border-b px-3 py-2 ${borderCls}`}>
        <span className="text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
          Construction Engine
        </span>
        <div className="flex gap-1">
          {(
            [
              ["boq", "BOQ"],
              ["budget", "Budget"],
              ["schedule", "CPM"],
              ["rates", "Rates"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                tab === id
                  ? "bg-emerald-600 text-white"
                  : dark
                    ? "bg-slate-800 text-slate-300 hover:bg-slate-700"
                    : "bg-slate-200 text-slate-700 hover:bg-slate-300"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {errorMsg && (
        <div className="mx-3 mt-2 rounded border border-red-500/40 bg-red-500/10 p-2 text-[11px] text-red-300">
          {errorMsg}
        </div>
      )}

      {/* TAB 1: BOQ & COST ESTIMATION */}
      {tab === "boq" && (
        <div className="space-y-2.5 p-3">
          <div className="space-y-1.5">
            <label className="block text-[10px] opacity-70">Regional Price Book</label>
            <select
              value={bookChoice}
              onChange={(e) => setBookChoice(e.target.value)}
              className={inputCls}
            >
              {(priceBooksQuery.data ?? []).map((pb) => {
                const val = pb.source === "organization" && pb.id ? `org:${pb.id}` : `builtin:${pb.code}`;
                return (
                  <option key={val} value={val}>
                    {pb.source === "organization" ? "[Org] " : ""}
                    {pb.code} ({pb.currency}) — {pb.name}
                  </option>
                );
              })}
            </select>

            <div className="grid grid-cols-2 gap-1.5">
              <div>
                <label className="block text-[10px] opacity-70">Overhead %</label>
                <input
                  type="number"
                  min={0}
                  max={40}
                  step={0.5}
                  value={overheadPct}
                  onChange={(e) => setOverheadPct(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[10px] opacity-70">Contingency %</label>
                <input
                  type="number"
                  min={0}
                  max={35}
                  step={0.5}
                  value={contingencyPct}
                  onChange={(e) => setContingencyPct(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="flex gap-1.5 pt-0.5">
              <button
                type="button"
                disabled={!activeOrgId || estimateMutation.isPending}
                onClick={() => estimateMutation.mutate()}
                className="flex-1 rounded bg-emerald-600 py-1.5 text-[11px] font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                {estimateMutation.isPending ? "Calculating QTO…" : "Generate BOQ & Cost"}
              </button>
              {latestEstimate && (
                <button
                  type="button"
                  onClick={() =>
                    void handleExportCsv(
                      latestEstimate.id,
                      `boq-rev${latestEstimate.model_revision}-${latestEstimate.price_book_code}`
                    )
                  }
                  className="rounded border border-emerald-500/40 px-2 py-1.5 text-[10px] font-medium text-emerald-400 hover:bg-emerald-500/15"
                  title="Download RFC-4180 CSV Bill of Quantities"
                >
                  CSV
                </button>
              )}
            </div>
          </div>

          {latestEstimate ? (
            <div className="space-y-2.5">
              <div className={`rounded border p-2 ${cardCls}`}>
                <div className="flex items-baseline justify-between">
                  <span className="text-[10px] uppercase opacity-65">Estimated Mid Cost</span>
                  <span className="font-mono text-[10px] text-emerald-400">
                    Rev {latestEstimate.model_revision} · {latestEstimate.price_book_code}
                  </span>
                </div>
                <div className="mt-0.5 font-mono text-base font-bold text-emerald-400">
                  {fmtMoney(latestEstimate.estimated_mid, latestEstimate.currency)}
                </div>
                <div className="mt-1 flex justify-between font-mono text-[10px] opacity-75">
                  <span>Low: {fmtMoney(latestEstimate.estimated_low, latestEstimate.currency)}</span>
                  <span>High: {fmtMoney(latestEstimate.estimated_high, latestEstimate.currency)}</span>
                </div>
                <div className="mt-1.5 grid grid-cols-2 gap-1.5 border-t border-slate-800/60 pt-1.5 font-mono text-[10px]">
                  <div>
                    <span className="opacity-60">Cost / m²: </span>
                    {fmtMoney(latestEstimate.cost_per_m2, latestEstimate.currency)}
                  </div>
                  <div>
                    <span className="opacity-60">Carbon: </span>
                    {(latestEstimate.report.total_embodied_carbon_kg / 1000).toFixed(1)} tCO₂e
                  </div>
                </div>
              </div>

              {/* Trade Breakdown */}
              <div className={`rounded border p-2 ${cardCls}`}>
                <div className="mb-1.5 text-[10px] font-semibold uppercase opacity-65">
                  Trade Breakdown
                </div>
                <div className="space-y-1">
                  {latestEstimate.report.trade_breakdown.map((tr) => (
                    <div key={tr.trade} className="space-y-0.5">
                      <div className="flex justify-between text-[10px]">
                        <span className="capitalize opacity-85">{tr.trade.replace("_", " ")}</span>
                        <span className="font-mono">
                          {fmtMoney(tr.total_cost, latestEstimate.currency)} ({tr.share_pct.toFixed(0)}%)
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded bg-slate-800">
                        <div
                          className="h-full bg-emerald-500"
                          style={{ width: `${Math.min(100, Math.max(2, tr.share_pct))}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Itemized BOQ Lines (clickable to select CBM entities) */}
              <div>
                <div className="mb-1 flex items-center justify-between text-[10px] opacity-65">
                  <span className="font-semibold uppercase">
                    BOQ Lines ({latestEstimate.report.lines.length})
                  </span>
                  <span>Click row to highlight</span>
                </div>
                <div className="max-h-52 space-y-1 overflow-y-auto">
                  {latestEstimate.report.lines.map((ln) => (
                    <button
                      key={`${ln.line_no}-${ln.item_code}`}
                      type="button"
                      onClick={() => {
                        if (ln.source_entity_ids.length > 0) setSelectedIds(ln.source_entity_ids);
                      }}
                      className={`block w-full rounded border p-1.5 text-left text-[10px] hover:border-emerald-500/50 ${cardCls}`}
                    >
                      <div className="flex justify-between gap-2 font-medium">
                        <span className="truncate">{ln.description}</span>
                        <span className="shrink-0 font-mono text-emerald-400">
                          {fmtMoney(ln.total_cost, latestEstimate.currency)}
                        </span>
                      </div>
                      <div className="mt-0.5 flex justify-between font-mono opacity-65">
                        <span>
                          {ln.item_code} · {ln.gross_quantity.toFixed(1)} {ln.unit}
                        </span>
                        <span>@{ln.unit_rate.toFixed(0)}/{ln.unit}</span>
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              <p className="text-[10px] italic opacity-60">{latestEstimate.report.disclaimer}</p>
            </div>
          ) : (
            <p className="text-[11px] opacity-65">
              Run QTO to derive a deterministic Bill of Quantities, material/labor breakdown, and embodied carbon directly from your CBM geometry.
            </p>
          )}
        </div>
      )}

      {/* TAB 2: BUDGET VALUE ENGINEERING */}
      {tab === "budget" && (
        <div className="space-y-2.5 p-3">
          <div>
            <label className="block text-[10px] opacity-70">
              Target Budget ({latestEstimate?.currency ?? "USD"})
            </label>
            <input
              type="number"
              min={1000}
              step={5000}
              value={targetBudget}
              onChange={(e) => setTargetBudget(Number(e.target.value))}
              className={`mt-1 ${inputCls}`}
            />
          </div>
          <button
            type="button"
            disabled={!activeOrgId || veMutation.isPending || targetBudget <= 0}
            onClick={() => veMutation.mutate()}
            className="w-full rounded bg-amber-600 py-1.5 text-[11px] font-medium text-white hover:bg-amber-500 disabled:opacity-50"
          >
            {veMutation.isPending ? "Analyzing Savings…" : "Optimize Toward Budget"}
          </button>

          {veReport && (
            <div className="space-y-2">
              <div className={`rounded border p-2 ${cardCls}`}>
                <div className="flex items-center justify-between text-[10px]">
                  <span className="uppercase opacity-65">Budget Gap</span>
                  <span
                    className={`rounded px-1.5 py-0.5 font-mono font-semibold ${
                      veReport.target_achievable
                        ? "bg-emerald-500/20 text-emerald-400"
                        : "bg-amber-500/20 text-amber-400"
                    }`}
                  >
                    {veReport.target_achievable ? "ACHIEVABLE" : "PARTIAL"}
                  </span>
                </div>
                <div className="mt-1 grid grid-cols-2 gap-1.5 font-mono text-[10px]">
                  <div>
                    <span className="block opacity-60">Current Mid</span>
                    {fmtMoney(veReport.current_mid_cost, veReport.currency)}
                  </div>
                  <div>
                    <span className="block opacity-60">Max Savings</span>
                    <span className="text-emerald-400">
                      -{fmtMoney(veReport.total_identified_savings, veReport.currency)}
                    </span>
                  </div>
                  <div className="col-span-2 border-t border-slate-800/60 pt-1">
                    <span className="opacity-60">Projected Optimized: </span>
                    <span className="font-semibold">
                      {fmtMoney(veReport.projected_optimized_cost, veReport.currency)}
                    </span>
                  </div>
                </div>
              </div>

              <div className="max-h-64 space-y-1.5 overflow-y-auto">
                {veReport.options.map((opt) => (
                  <button
                    key={opt.option_id}
                    type="button"
                    onClick={() => {
                      if (opt.affected_entity_ids.length > 0) setSelectedIds(opt.affected_entity_ids);
                    }}
                    className={`block w-full rounded border p-2 text-left text-[10px] hover:border-amber-500/50 ${cardCls}`}
                  >
                    <div className="flex justify-between gap-2 font-semibold">
                      <span>{opt.title}</span>
                      <span className="shrink-0 font-mono text-emerald-400">
                        -{fmtMoney(opt.estimated_savings, veReport.currency)} ({opt.savings_pct}%)
                      </span>
                    </div>
                    <p className="mt-1 opacity-80">{opt.description}</p>
                    <p className="mt-1 text-[9px] text-amber-400/90">Trade-off: {opt.trade_off}</p>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: CPM CONSTRUCTION SCHEDULE */}
      {tab === "schedule" && (
        <div className="space-y-2.5 p-3">
          <div>
            <label className="block text-[10px] opacity-70">Project Start Date</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className={`mt-1 ${inputCls}`}
            />
          </div>
          <button
            type="button"
            disabled={!activeOrgId || scheduleMutation.isPending}
            onClick={() => scheduleMutation.mutate()}
            className="w-full rounded bg-sky-600 py-1.5 text-[11px] font-medium text-white hover:bg-sky-500 disabled:opacity-50"
          >
            {scheduleMutation.isPending ? "Solving CPM Network…" : "Generate CPM Schedule"}
          </button>

          {latestSchedule ? (
            <div className="space-y-2">
              <div className={`grid grid-cols-2 gap-2 rounded border p-2 font-mono text-[10px] ${cardCls}`}>
                <div>
                  <span className="block opacity-60">Working Days</span>
                  <span className="text-sm font-bold text-sky-400">
                    {latestSchedule.total_working_days}d
                  </span>
                </div>
                <div>
                  <span className="block opacity-60">Completion</span>
                  <span className="text-sm font-bold">{latestSchedule.projected_end_date}</span>
                </div>
              </div>

              <div className="max-h-72 space-y-1.5 overflow-y-auto">
                {latestSchedule.schedule.tasks.map((task) => {
                  const total = Math.max(1, latestSchedule.total_working_days);
                  const leftPct = (task.early_start_day / total) * 100;
                  const widthPct = Math.max(4, (task.duration_days / total) * 100);
                  return (
                    <div key={task.task_id} className={`rounded border p-1.5 text-[10px] ${cardCls}`}>
                      <div className="flex items-center justify-between gap-1">
                        <span className="truncate font-medium">
                          {task.wbs_code} {task.name}
                        </span>
                        <span
                          className={`shrink-0 rounded px-1 font-mono text-[9px] ${
                            task.is_critical
                              ? "bg-rose-500/20 text-rose-400"
                              : "bg-sky-500/15 text-sky-400"
                          }`}
                        >
                          {task.duration_days}d {task.is_critical ? "CRIT" : `+${task.total_float_days}f`}
                        </span>
                      </div>
                      <div className="relative mt-1 h-2 w-full rounded bg-slate-800">
                        <div
                          className={`absolute top-0 h-full rounded ${
                            task.is_critical ? "bg-rose-500" : "bg-sky-500"
                          }`}
                          style={{ left: `${leftPct}%`, width: `${Math.min(100 - leftPct, widthPct)}%` }}
                        />
                      </div>
                      <div className="mt-0.5 flex justify-between font-mono text-[9px] opacity-60">
                        <span>
                          {task.start_date} → {task.end_date}
                        </span>
                        <span>{task.quantity_basis}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <p className="text-[11px] opacity-65">
              Generates a Critical Path Method (CPM) WBS timeline directly from BOQ quantities & crew productivities.
            </p>
          )}
        </div>
      )}

      {/* TAB 4: REGIONAL PRICE BOOKS & MATERIAL DATABASE */}
      {tab === "rates" && (
        <div className="space-y-3 p-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (pbCode.trim() && pbName.trim()) createBookMutation.mutate();
            }}
            className={`space-y-1.5 rounded border p-2 ${cardCls}`}
          >
            <div className="text-[10px] font-semibold uppercase opacity-70">
              Create Custom Org Price Book
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <input
                placeholder="Code (e.g. TX-AUS)"
                value={pbCode}
                onChange={(e) => setPbCode(e.target.value)}
                className={inputCls}
                required
              />
              <input
                placeholder="Currency (USD)"
                maxLength={3}
                value={pbCurrency}
                onChange={(e) => setPbCurrency(e.target.value.toUpperCase())}
                className={inputCls}
                required
              />
            </div>
            <input
              placeholder="Price book name"
              value={pbName}
              onChange={(e) => setPbName(e.target.value)}
              className={inputCls}
              required
            />
            <div className="grid grid-cols-3 gap-1.5">
              <select
                value={pbBaseRegion}
                onChange={(e) => setPbBaseRegion(e.target.value)}
                className={inputCls}
              >
                <option value="US-NAT">US-NAT</option>
                <option value="US-CA">US-CA</option>
                <option value="EU-DE">EU-DE</option>
                <option value="UK-LON">UK-LON</option>
                <option value="IN-BLR">IN-BLR</option>
                <option value="AE-DXB">AE-DXB</option>
              </select>
              <input
                type="number"
                step={0.05}
                min={0.1}
                value={pbMatMult}
                onChange={(e) => setPbMatMult(Number(e.target.value))}
                className={inputCls}
                title="Material multiplier"
              />
              <input
                type="number"
                step={0.05}
                min={0.1}
                value={pbLabMult}
                onChange={(e) => setPbLabMult(Number(e.target.value))}
                className={inputCls}
                title="Labor multiplier"
              />
            </div>
            <button
              type="submit"
              disabled={!activeOrgId || createBookMutation.isPending}
              className="w-full rounded bg-blue-600 py-1 text-[11px] font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {createBookMutation.isPending ? "Saving…" : "Save Org Price Book"}
            </button>
          </form>

          {orgBooks.length > 0 && (
            <div className="space-y-1">
              <div className="text-[10px] font-semibold uppercase opacity-65">Org Price Books</div>
              {orgBooks.map((b) => (
                <div
                  key={b.id}
                  className={`flex items-center justify-between rounded border px-2 py-1 text-[10px] ${cardCls}`}
                >
                  <div>
                    <div className="font-mono font-semibold">
                      {b.code} ({b.currency})
                    </div>
                    <div className="opacity-70">{b.name}</div>
                  </div>
                  {b.id && (
                    <button
                      type="button"
                      onClick={() => deleteBookMutation.mutate(b.id!)}
                      className="text-red-400 hover:underline"
                    >
                      Delete
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="space-y-1.5">
            <div className="text-[10px] font-semibold uppercase opacity-65">Material Database</div>
            <input
              placeholder="Filter materials (e.g. concrete, tile, glass)…"
              value={matSearch}
              onChange={(e) => setMatSearch(e.target.value)}
              className={inputCls}
            />
            <div className="max-h-44 space-y-1 overflow-y-auto">
              {(materialsQuery.data ?? []).map((mat) => (
                <div key={mat.code} className={`rounded border p-1.5 text-[10px] ${cardCls}`}>
                  <div className="flex justify-between font-medium">
                    <span className="truncate">{mat.name}</span>
                    <span className="shrink-0 font-mono text-emerald-400">
                      ${(mat.base_material_rate_usd + mat.base_labor_rate_usd).toFixed(0)}/{mat.unit}
                    </span>
                  </div>
                  <div className="mt-0.5 flex justify-between font-mono text-[9px] opacity-65">
                    <span>
                      {mat.code} · {mat.category}
                    </span>
                    <span>{mat.embodied_carbon_kg_per_unit} kgCO₂e/{mat.unit}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
