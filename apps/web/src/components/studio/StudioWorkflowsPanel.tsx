"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchonApiError, type ApprovalDTO, type VisualDiffReportDTO } from "@archon/api-client";
import { useArchonClient } from "@/lib/api";
import { useOrgStore } from "@/lib/org-store";
import { useStudioStore } from "@/lib/studio-store";

interface StudioWorkflowsPanelProps {
  projectId: string;
  modelId: string;
}

type WorkflowTab = "comments" | "approvals" | "diff" | "bim" | "site";

export function StudioWorkflowsPanel({
  projectId,
  modelId,
}: StudioWorkflowsPanelProps): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const model = useStudioStore((s) => s.model);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const hydrateFromServer = useStudioStore((s) => s.hydrateFromServer);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const [tab, setTab] = useState<WorkflowTab>("comments");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  // Comment thread form
  const [threadTitle, setThreadTitle] = useState("");
  const [threadBody, setThreadBody] = useState("");
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});

  // Approval form
  const [appTitle, setAppTitle] = useState("");
  const [appStage, setAppStage] = useState<ApprovalDTO["stage"]>("schematic");
  const [appNotes, setAppNotes] = useState("");

  // Diff controls
  const headRev = model?.revision ?? 0;
  const [fromRev, setFromRev] = useState(0);
  const [toRev, setToRev] = useState(headRev);
  const [diffReport, setDiffReport] = useState<VisualDiffReportDTO | null>(null);

  // Document form
  const [docTitle, setDocTitle] = useState("");
  const [docCategory, setDocCategory] = useState("specification");
  const [docBody, setDocBody] = useState("");

  // Contractor / site forms
  const [vendorName, setVendorName] = useState("");
  const [vendorTrade, setVendorTrade] = useState("masonry_walls");
  const [rfqTitle, setRfqTitle] = useState("");
  const [rfqTrade, setRfqTrade] = useState("masonry_walls");
  const [progWbs, setProgWbs] = useState("3.1.1");
  const [progTask, setProgTask] = useState("Ground Floor Slab Pour");
  const [progPct, setProgPct] = useState(50);

  const threadsQuery = useQuery({
    queryKey: ["wf-threads", activeOrgId, projectId, modelId],
    queryFn: () => client.listCommentThreads(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && tab === "comments"),
  });

  const approvalsQuery = useQuery({
    queryKey: ["wf-approvals", activeOrgId, projectId, modelId],
    queryFn: () => client.listApprovals(activeOrgId!, projectId, modelId),
    enabled: Boolean(activeOrgId && tab === "approvals"),
  });

  const docsQuery = useQuery({
    queryKey: ["wf-docs", activeOrgId, projectId],
    queryFn: () => client.listProjectDocuments(activeOrgId!, projectId),
    enabled: Boolean(activeOrgId && tab === "bim"),
  });

  const vendorsQuery = useQuery({
    queryKey: ["wf-vendors", activeOrgId],
    queryFn: () => client.listVendors(activeOrgId!),
    enabled: Boolean(activeOrgId && tab === "site"),
  });

  const rfqsQuery = useQuery({
    queryKey: ["wf-rfqs", activeOrgId, projectId],
    queryFn: () => client.listRFQs(activeOrgId!, projectId),
    enabled: Boolean(activeOrgId && tab === "site"),
  });

  const progressQuery = useQuery({
    queryKey: ["wf-progress", activeOrgId, projectId],
    queryFn: () => client.listSiteProgress(activeOrgId!, projectId),
    enabled: Boolean(activeOrgId && tab === "site"),
  });

  const showErr = (err: unknown) => {
    setInfoMsg(null);
    setErrorMsg(err instanceof ArchonApiError ? err.message : String(err));
  };

  // --- Mutations
  const createThreadMut = useMutation({
    mutationFn: () =>
      client.createCommentThread(activeOrgId!, projectId, modelId, {
        title: threadTitle.trim(),
        body: threadBody.trim(),
        entity_id: selectedIds[0] ?? null,
        level_entity_id: activeLevelId,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setThreadTitle("");
      setThreadBody("");
      void queryClient.invalidateQueries({ queryKey: ["wf-threads", activeOrgId, projectId, modelId] });
    },
    onError: showErr,
  });

  const replyMut = useMutation({
    mutationFn: ({ threadId, body }: { threadId: string; body: string }) =>
      client.addThreadComment(activeOrgId!, projectId, modelId, threadId, body),
    onSuccess: (_res, vars) => {
      setErrorMsg(null);
      setReplyDrafts((prev) => ({ ...prev, [vars.threadId]: "" }));
      void queryClient.invalidateQueries({ queryKey: ["wf-threads", activeOrgId, projectId, modelId] });
    },
    onError: showErr,
  });

  const resolveThreadMut = useMutation({
    mutationFn: ({ threadId, status }: { threadId: string; status: "open" | "resolved" }) =>
      client.updateThreadStatus(activeOrgId!, projectId, modelId, threadId, status),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["wf-threads", activeOrgId, projectId, modelId] });
    },
    onError: showErr,
  });

  const createApprovalMut = useMutation({
    mutationFn: () =>
      client.createApproval(activeOrgId!, projectId, modelId, {
        title: appTitle.trim(),
        stage: appStage,
        request_notes: appNotes.trim(),
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setAppTitle("");
      setAppNotes("");
      void queryClient.invalidateQueries({ queryKey: ["wf-approvals", activeOrgId, projectId, modelId] });
    },
    onError: showErr,
  });

  const decideApprovalMut = useMutation({
    mutationFn: ({
      id,
      decision,
    }: {
      id: string;
      decision: "approved" | "changes_requested" | "rejected";
    }) => client.decideApproval(activeOrgId!, projectId, modelId, id, { decision }),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["wf-approvals", activeOrgId, projectId, modelId] });
    },
    onError: showErr,
  });

  const diffMut = useMutation({
    mutationFn: () => client.getVisualDiff(activeOrgId!, projectId, modelId, fromRev, toRev),
    onSuccess: (res) => {
      setErrorMsg(null);
      setDiffReport(res);
    },
    onError: showErr,
  });

  const handleExport = async (format: "dxf" | "ifc4" | "pdf-sheet") => {
    if (!activeOrgId) return;
    try {
      setErrorMsg(null);
      const blob = await client.downloadModelExport(activeOrgId, projectId, modelId, format, activeLevelId);
      const ext = format === "pdf-sheet" ? "pdf" : format === "ifc4" ? "ifc" : "dxf";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `archon-rev${headRev}.${ext}`;
      a.click();
      URL.revokeObjectURL(url);
      setInfoMsg(`Exported archon-rev${headRev}.${ext}`);
    } catch (err) {
      showErr(err);
    }
  };

  const handleIfcUpload = async (file: File) => {
    if (!activeOrgId) return;
    try {
      setErrorMsg(null);
      const text = await file.text();
      const res = await client.importModelIFC4(activeOrgId, projectId, modelId, {
        filename: file.name,
        ifc_content: text,
        level_id: activeLevelId,
      });
      const fresh = await client.getDesignModel(activeOrgId, projectId, modelId);
      hydrateFromServer({
        model: fresh.document,
        derived: fresh.derived,
        validationIssues: fresh.validation_issues,
        canUndo: fresh.can_undo,
        canRedo: fresh.can_redo,
      });
      setInfoMsg(
        `Imported IFC4: ${res.imported_walls} walls, ${res.imported_doors} doors, ${res.imported_windows} windows, ${res.imported_rooms} rooms.`
      );
    } catch (err) {
      showErr(err);
    }
  };

  const createDocMut = useMutation({
    mutationFn: () =>
      client.createProjectDocument(activeOrgId!, projectId, {
        title: docTitle.trim(),
        category: docCategory,
        filename: `${docTitle.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-")}.txt`,
        mime_type: "text/plain",
        content_text: docBody.trim(),
        model_id: modelId,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setDocTitle("");
      setDocBody("");
      void queryClient.invalidateQueries({ queryKey: ["wf-docs", activeOrgId, projectId] });
    },
    onError: showErr,
  });

  const createVendorMut = useMutation({
    mutationFn: () =>
      client.createVendor(activeOrgId!, { name: vendorName.trim(), trade: vendorTrade }),
    onSuccess: () => {
      setErrorMsg(null);
      setVendorName("");
      void queryClient.invalidateQueries({ queryKey: ["wf-vendors", activeOrgId] });
    },
    onError: showErr,
  });

  const createRfqMut = useMutation({
    mutationFn: () =>
      client.createRFQ(activeOrgId!, projectId, {
        title: rfqTitle.trim(),
        trade: rfqTrade,
        model_id: modelId,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setRfqTitle("");
      void queryClient.invalidateQueries({ queryKey: ["wf-rfqs", activeOrgId, projectId] });
    },
    onError: showErr,
  });

  const createProgressMut = useMutation({
    mutationFn: () =>
      client.createSiteProgress(activeOrgId!, projectId, {
        wbs_code: progWbs.trim(),
        task_name: progTask.trim(),
        percent_complete: progPct,
        status: progPct >= 100 ? "completed" : progPct === 0 ? "not_started" : "in_progress",
        model_id: modelId,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["wf-progress", activeOrgId, projectId] });
    },
    onError: showErr,
  });

  const dark = editorTheme === "dark";
  const borderCls = dark ? "border-slate-800" : "border-slate-200";
  const cardCls = dark ? "border-slate-800 bg-slate-950/70" : "border-slate-200 bg-slate-50";
  const inputCls = dark
    ? "w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-100"
    : "w-full rounded border border-slate-300 bg-white px-2 py-1 text-[11px] text-slate-900";

  return (
    <div className={`flex flex-1 flex-col border-t ${borderCls}`}>
      <div className={`flex items-center justify-between border-b px-3 py-2 ${borderCls}`}>
        <span className="text-[11px] font-semibold uppercase tracking-wider text-indigo-400">
          Workflows
        </span>
        <div className="flex gap-1">
          {(
            [
              ["comments", "Pin"],
              ["approvals", "Sign"],
              ["diff", "Diff"],
              ["bim", "BIM"],
              ["site", "Site"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setTab(id);
                if (id === "diff") setToRev(headRev);
              }}
              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                tab === id
                  ? "bg-indigo-600 text-white"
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
      {infoMsg && (
        <div className="mx-3 mt-2 rounded border border-emerald-500/40 bg-emerald-500/10 p-2 text-[11px] text-emerald-300">
          {infoMsg}
        </div>
      )}

      {/* TAB 1: ENTITY-PINNED COMMENTS */}
      {tab === "comments" && (
        <div className="space-y-2.5 p-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (threadTitle.trim() && threadBody.trim()) createThreadMut.mutate();
            }}
            className={`space-y-1.5 rounded border p-2 ${cardCls}`}
          >
            <div className="flex items-center justify-between text-[10px]">
              <span className="font-semibold uppercase opacity-70">New Review Pin</span>
              <span className="font-mono text-indigo-400">
                {selectedIds[0] ? `Pinned: ${selectedIds[0].slice(0, 12)}` : "Model-wide"}
              </span>
            </div>
            <input
              placeholder="Issue / comment title"
              value={threadTitle}
              onChange={(e) => setThreadTitle(e.target.value)}
              className={inputCls}
              required
            />
            <textarea
              rows={2}
              placeholder="Review note for team…"
              value={threadBody}
              onChange={(e) => setThreadBody(e.target.value)}
              className={inputCls}
              required
            />
            <button
              type="submit"
              disabled={!activeOrgId || createThreadMut.isPending}
              className="w-full rounded bg-indigo-600 py-1 text-[11px] font-medium text-white hover:bg-indigo-500"
            >
              Post Thread
            </button>
          </form>

          <div className="max-h-72 space-y-2 overflow-y-auto">
            {(threadsQuery.data ?? []).map((th) => (
              <div key={th.id} className={`rounded border p-2 text-[10px] ${cardCls}`}>
                <div className="flex items-start justify-between gap-1">
                  <button
                    type="button"
                    onClick={() => {
                      if (th.entity_id) setSelectedIds([th.entity_id]);
                    }}
                    className="text-left font-semibold hover:text-indigo-400"
                  >
                    {th.title}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      resolveThreadMut.mutate({
                        threadId: th.id,
                        status: th.status === "open" ? "resolved" : "open",
                      })
                    }
                    className={`shrink-0 rounded px-1.5 py-0.5 text-[9px] font-medium ${
                      th.status === "resolved"
                        ? "bg-emerald-500/20 text-emerald-400"
                        : "bg-amber-500/20 text-amber-400"
                    }`}
                  >
                    {th.status}
                  </button>
                </div>
                {th.entity_id && (
                  <div className="mt-0.5 font-mono text-[9px] text-indigo-400">Pin: {th.entity_id}</div>
                )}
                <div className="mt-1.5 space-y-1 border-l border-slate-700 pl-2">
                  {th.comments.map((c) => (
                    <p key={c.id} className="opacity-85">
                      {c.body}
                    </p>
                  ))}
                </div>
                <div className="mt-1.5 flex gap-1">
                  <input
                    placeholder="Reply…"
                    value={replyDrafts[th.id] ?? ""}
                    onChange={(e) => setReplyDrafts((prev) => ({ ...prev, [th.id]: e.target.value }))}
                    className={inputCls}
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const txt = (replyDrafts[th.id] ?? "").trim();
                      if (txt) replyMut.mutate({ threadId: th.id, body: txt });
                    }}
                    className="rounded bg-slate-700 px-2 text-[10px] text-white hover:bg-slate-600"
                  >
                    Send
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: FORMAL APPROVAL WORKFLOWS */}
      {tab === "approvals" && (
        <div className="space-y-2.5 p-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (appTitle.trim()) createApprovalMut.mutate();
            }}
            className={`space-y-1.5 rounded border p-2 ${cardCls}`}
          >
            <div className="text-[10px] font-semibold uppercase opacity-70">
              Request Sign-Off (Rev {headRev})
            </div>
            <input
              placeholder="Milestone title (e.g. Schematic Freeze)"
              value={appTitle}
              onChange={(e) => setAppTitle(e.target.value)}
              className={inputCls}
              required
            />
            <select
              value={appStage}
              onChange={(e) => setAppStage(e.target.value as ApprovalDTO["stage"])}
              className={inputCls}
            >
              <option value="concept">Concept Design</option>
              <option value="schematic">Schematic Design</option>
              <option value="design_dev">Design Development</option>
              <option value="construction_docs">Construction Documents</option>
            </select>
            <input
              placeholder="Reviewer notes…"
              value={appNotes}
              onChange={(e) => setAppNotes(e.target.value)}
              className={inputCls}
            />
            <button
              type="submit"
              disabled={!activeOrgId || createApprovalMut.isPending}
              className="w-full rounded bg-indigo-600 py-1 text-[11px] font-medium text-white hover:bg-indigo-500"
            >
              Submit for Approval
            </button>
          </form>

          <div className="max-h-72 space-y-1.5 overflow-y-auto">
            {(approvalsQuery.data ?? []).map((ap) => (
              <div key={ap.id} className={`rounded border p-2 text-[10px] ${cardCls}`}>
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{ap.title}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 font-mono text-[9px] uppercase ${
                      ap.status === "approved"
                        ? "bg-emerald-500/20 text-emerald-400"
                        : ap.status === "pending"
                          ? "bg-amber-500/20 text-amber-400"
                          : "bg-red-500/20 text-red-400"
                    }`}
                  >
                    {ap.status}
                  </span>
                </div>
                <div className="mt-0.5 font-mono text-[9px] opacity-65">
                  Rev {ap.model_revision} · {ap.stage}
                </div>
                {ap.status === "pending" && (
                  <div className="mt-1.5 flex gap-1">
                    <button
                      type="button"
                      onClick={() => decideApprovalMut.mutate({ id: ap.id, decision: "approved" })}
                      className="flex-1 rounded bg-emerald-600 py-1 text-[10px] font-medium text-white hover:bg-emerald-500"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        decideApprovalMut.mutate({ id: ap.id, decision: "changes_requested" })
                      }
                      className="flex-1 rounded border border-amber-500/40 py-1 text-[10px] text-amber-400 hover:bg-amber-500/15"
                    >
                      Revise
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: REVISION VISUAL DIFF */}
      {tab === "diff" && (
        <div className="space-y-2.5 p-3">
          <div className="grid grid-cols-2 gap-1.5">
            <div>
              <label className="block text-[10px] opacity-70">From Rev</label>
              <input
                type="number"
                min={0}
                max={headRev}
                value={fromRev}
                onChange={(e) => setFromRev(Number(e.target.value))}
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[10px] opacity-70">To Rev</label>
              <input
                type="number"
                min={0}
                max={headRev}
                value={toRev}
                onChange={(e) => setToRev(Number(e.target.value))}
                className={inputCls}
              />
            </div>
          </div>
          <button
            type="button"
            disabled={!activeOrgId || diffMut.isPending}
            onClick={() => diffMut.mutate()}
            className="w-full rounded bg-indigo-600 py-1.5 text-[11px] font-medium text-white hover:bg-indigo-500"
          >
            {diffMut.isPending ? "Comparing Revisions…" : "Compare Revisions"}
          </button>

          {diffReport && (
            <div className="space-y-2">
              <div className={`grid grid-cols-3 gap-1 rounded border p-2 text-center font-mono text-[10px] ${cardCls}`}>
                <div className="text-emerald-400">+{diffReport.added_count} add</div>
                <div className="text-amber-400">~{diffReport.modified_count} mod</div>
                <div className="text-rose-400">-{diffReport.removed_count} del</div>
                <div className="col-span-3 border-t border-slate-800/60 pt-1 text-[10px]">
                  Area Δ: {diffReport.net_area_delta_m2 >= 0 ? "+" : ""}
                  {diffReport.net_area_delta_m2.toFixed(1)} m² ({diffReport.net_area_before_m2.toFixed(1)} →{" "}
                  {diffReport.net_area_after_m2.toFixed(1)})
                </div>
              </div>
              <div className="max-h-60 space-y-1 overflow-y-auto">
                {diffReport.items.map((item, idx) => (
                  <button
                    key={`${item.entity_id}-${idx}`}
                    type="button"
                    onClick={() => setSelectedIds([item.entity_id])}
                    className={`block w-full rounded border p-1.5 text-left text-[10px] ${cardCls}`}
                  >
                    <span
                      className={`mr-1.5 rounded px-1 font-mono text-[9px] uppercase ${
                        item.op === "add"
                          ? "bg-emerald-500/20 text-emerald-400"
                          : item.op === "remove"
                            ? "bg-rose-500/20 text-rose-400"
                            : "bg-amber-500/20 text-amber-400"
                      }`}
                    >
                      {item.op}
                    </span>
                    <span>{item.summary}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: CAD/BIM INTEROPERABILITY & DOCUMENT VAULT */}
      {tab === "bim" && (
        <div className="space-y-2.5 p-3">
          <div className={`space-y-1.5 rounded border p-2 ${cardCls}`}>
            <div className="text-[10px] font-semibold uppercase opacity-70">CAD / BIM Exports</div>
            <div className="grid grid-cols-3 gap-1">
              <button
                type="button"
                onClick={() => void handleExport("dxf")}
                className="rounded bg-blue-600 py-1.5 text-[10px] font-medium text-white hover:bg-blue-500"
              >
                DXF
              </button>
              <button
                type="button"
                onClick={() => void handleExport("ifc4")}
                className="rounded bg-indigo-600 py-1.5 text-[10px] font-medium text-white hover:bg-indigo-500"
              >
                IFC4
              </button>
              <button
                type="button"
                onClick={() => void handleExport("pdf-sheet")}
                className="rounded bg-emerald-600 py-1.5 text-[10px] font-medium text-white hover:bg-emerald-500"
              >
                PDF A3
              </button>
            </div>
            <label className="mt-1 block cursor-pointer rounded border border-dashed border-slate-600 p-1.5 text-center text-[10px] hover:border-indigo-400">
              <span>Import IFC4 STEP (.ifc)</span>
              <input
                type="file"
                accept=".ifc"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) void handleIfcUpload(file);
                }}
              />
            </label>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (docTitle.trim() && docBody.trim()) createDocMut.mutate();
            }}
            className={`space-y-1.5 rounded border p-2 ${cardCls}`}
          >
            <div className="text-[10px] font-semibold uppercase opacity-70">Document Vault</div>
            <input
              placeholder="Document title"
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              className={inputCls}
              required
            />
            <select value={docCategory} onChange={(e) => setDocCategory(e.target.value)} className={inputCls}>
              <option value="specification">Specification</option>
              <option value="drawing">Drawing</option>
              <option value="permit">Permit</option>
              <option value="contract">Contract</option>
              <option value="boq">BOQ</option>
            </select>
            <textarea
              rows={2}
              placeholder="Document text / specification notes…"
              value={docBody}
              onChange={(e) => setDocBody(e.target.value)}
              className={inputCls}
              required
            />
            <button
              type="submit"
              disabled={!activeOrgId || createDocMut.isPending}
              className="w-full rounded bg-slate-700 py-1 text-[10px] font-medium text-white hover:bg-slate-600"
            >
              Archive to Vault
            </button>
          </form>

          <div className="max-h-36 space-y-1 overflow-y-auto">
            {(docsQuery.data ?? []).map((doc) => (
              <div key={doc.id} className={`rounded border p-1.5 text-[10px] ${cardCls}`}>
                <div className="flex justify-between font-medium">
                  <span className="truncate">{doc.title}</span>
                  <span className="font-mono text-[9px] text-indigo-400">v{doc.version_number}</span>
                </div>
                <div className="font-mono text-[9px] opacity-65">
                  {doc.category} · {doc.filename} ({doc.size_bytes} B)
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 5: CONTRACTOR PORTAL (VENDORS, RFQS, SITE PROGRESS) */}
      {tab === "site" && (
        <div className="space-y-2.5 p-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (vendorName.trim()) createVendorMut.mutate();
            }}
            className={`space-y-1 rounded border p-2 ${cardCls}`}
          >
            <div className="text-[10px] font-semibold uppercase opacity-70">
              Vendors ({vendorsQuery.data?.length ?? 0})
            </div>
            <div className="flex gap-1">
              <input
                placeholder="Contractor name"
                value={vendorName}
                onChange={(e) => setVendorName(e.target.value)}
                className={inputCls}
                required
              />
              <button type="submit" className="rounded bg-indigo-600 px-2 text-[10px] text-white">
                Add
              </button>
            </div>
            <input
              placeholder="Trade (e.g. masonry_walls)"
              value={vendorTrade}
              onChange={(e) => setVendorTrade(e.target.value)}
              className={inputCls}
            />
          </form>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (rfqTitle.trim()) createRfqMut.mutate();
            }}
            className={`space-y-1 rounded border p-2 ${cardCls}`}
          >
            <div className="text-[10px] font-semibold uppercase opacity-70">
              RFQs / Bid Packages ({rfqsQuery.data?.length ?? 0})
            </div>
            <div className="flex gap-1">
              <input
                placeholder="RFQ title (e.g. Concrete Package)"
                value={rfqTitle}
                onChange={(e) => setRfqTitle(e.target.value)}
                className={inputCls}
                required
              />
              <button type="submit" className="rounded bg-emerald-600 px-2 text-[10px] text-white">
                Create
              </button>
            </div>
            <input
              placeholder="Trade"
              value={rfqTrade}
              onChange={(e) => setRfqTrade(e.target.value)}
              className={inputCls}
            />
            {(rfqsQuery.data ?? []).slice(0, 4).map((r) => (
              <div key={r.id} className="flex justify-between pt-1 text-[10px]">
                <span className="truncate">{r.title}</span>
                <span className="font-mono text-[9px] uppercase text-emerald-400">{r.status}</span>
              </div>
            ))}
          </form>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (progTask.trim()) createProgressMut.mutate();
            }}
            className={`space-y-1 rounded border p-2 ${cardCls}`}
          >
            <div className="text-[10px] font-semibold uppercase opacity-70">Site Progress Log</div>
            <div className="grid grid-cols-3 gap-1">
              <input
                value={progWbs}
                onChange={(e) => setProgWbs(e.target.value)}
                className={inputCls}
                placeholder="WBS"
              />
              <input
                type="number"
                min={0}
                max={100}
                value={progPct}
                onChange={(e) => setProgPct(Number(e.target.value))}
                className={inputCls}
              />
              <button type="submit" className="rounded bg-sky-600 text-[10px] text-white">
                Log %
              </button>
            </div>
            <input
              value={progTask}
              onChange={(e) => setProgTask(e.target.value)}
              className={inputCls}
              placeholder="Task description"
            />
            <div className="max-h-28 space-y-1 overflow-y-auto pt-1">
              {(progressQuery.data ?? []).map((p) => (
                <div key={p.id} className="space-y-0.5 text-[9px]">
                  <div className="flex justify-between">
                    <span className="truncate">
                      {p.wbs_code} {p.task_name}
                    </span>
                    <span className="font-mono">{p.percent_complete}%</span>
                  </div>
                  <div className="h-1 w-full rounded bg-slate-800">
                    <div className="h-full rounded bg-sky-500" style={{ width: `${p.percent_complete}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
