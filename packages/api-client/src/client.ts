import type {
  AdminOverviewDTO,
  AIProposalDTO,
  AIRunDTO,
  AnalysisRecordDTO,
  ApprovalDTO,
  AuditEventDTO,
  BudgetOptimizationReportDTO,
  CommandExecutionResponse,
  CommentDTO,
  CommentThreadDTO,
  CreateAIRunPayload,
  CreateDesignModelPayload,
  CreateEstimatePayload,
  CreateMemoryPayload,
  CreatePriceBookPayload,
  DesignMemoryDTO,
  DocumentDTO,
  EnterpriseSettingsDTO,
  EstimateRecordDTO,
  ExtractPlanResponseDTO,
  ImportIFC4ResponseDTO,
  InvoiceDTO,
  MaterialSpecDTO,
  NotificationDTO,
  PlanDTO,
  PriceBookSummaryDTO,
  ProgressUpdateDTO,
  RFQDTO,
  ScheduleRecordDTO,
  SubscriptionDTO,
  UsageSummaryDTO,
  VendorDTO,
  VisualDiffReportDTO,
  WhatIfRequestPayload,
  WhatIfResultDTO,
  CreateInvitationPayload,
  CreateOrganizationPayload,
  CreateProjectPayload,
  DesignModelStateResponse,
  DesignModelSummary,
  ExecuteCommandPayload,
  Invitation,
  InvitationCreated,
  ListProjectsParams,
  NamedVersionDTO,
  Organization,
  OrganizationMember,
  ProblemDetails,
  ProblemIssue,
  Project,
  ProjectListResponse,
  ProjectMember,
  RevisionRecordDTO,
  RoleCode,
  SwitchOrganizationResponse,
  UpdateOrganizationPayload,
  UpdateProfilePayload,
  UpdateProjectPayload,
  UserProfile,
} from "./types";

export class ArchonApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly title: string;
  readonly requestId?: string;
  readonly issues: ProblemIssue[];

  constructor(problem: ProblemDetails) {
    super(problem.detail || problem.title);
    this.name = "ArchonApiError";
    this.status = problem.status;
    this.code = problem.code;
    this.title = problem.title;
    this.requestId = problem.request_id;
    this.issues = problem.issues ?? [];
  }
}

export type TokenProvider = () => Promise<string | null>;

export interface ArchonClientOptions {
  baseUrl: string;
  getToken?: TokenProvider;
  fetchImpl?: typeof fetch;
}

export class ArchonApiClient {
  private readonly baseUrl: string;
  private readonly getToken?: TokenProvider;
  private readonly fetchImpl: typeof fetch;

  constructor(options: ArchonClientOptions) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, "");
    this.getToken = options.getToken;
    this.fetchImpl = options.fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  private async request<T>(
    method: string,
    path: string,
    options?: { body?: unknown; query?: Record<string, string | number | boolean | undefined | null> }
  ): Promise<T> {
    const url = new URL(`${this.baseUrl}${path}`);
    if (options?.query) {
      for (const [k, v] of Object.entries(options.query)) {
        if (v !== undefined && v !== null && v !== "") {
          url.searchParams.set(k, String(v));
        }
      }
    }

    const headers: Record<string, string> = {
      Accept: "application/json, application/problem+json",
    };
    if (options?.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (this.getToken) {
      const token = await this.getToken();
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
    }

    const resp = await this.fetchImpl(url.toString(), {
      method,
      headers,
      body: options?.body !== undefined ? JSON.stringify(options.body) : undefined,
    });

    if (!resp.ok) {
      let problem: ProblemDetails = {
        type: "about:blank",
        title: resp.statusText || "Request Failed",
        status: resp.status,
        detail: `Request failed with status ${resp.status}.`,
        code: `HTTP_${resp.status}`,
      };
      try {
        const parsed = (await resp.json()) as Partial<ProblemDetails>;
        if (parsed && typeof parsed === "object" && typeof parsed.code === "string") {
          problem = {
            type: parsed.type ?? problem.type,
            title: parsed.title ?? problem.title,
            status: parsed.status ?? resp.status,
            detail: parsed.detail ?? problem.detail,
            code: parsed.code,
            request_id: parsed.request_id,
            issues: parsed.issues,
          };
        }
      } catch {
        // Non-JSON error body
      }
      throw new ArchonApiError(problem);
    }

    if (resp.status === 204) {
      return undefined as T;
    }
    return (await resp.json()) as T;
  }

  // --- Identity
  getMe(): Promise<UserProfile> {
    return this.request<UserProfile>("GET", "/v1/me");
  }

  updateMe(payload: UpdateProfilePayload): Promise<UserProfile> {
    return this.request<UserProfile>("PATCH", "/v1/me", { body: payload });
  }

  // --- Organizations
  listOrganizations(): Promise<Organization[]> {
    return this.request<Organization[]>("GET", "/v1/orgs");
  }

  createOrganization(payload: CreateOrganizationPayload): Promise<Organization> {
    return this.request<Organization>("POST", "/v1/orgs", { body: payload });
  }

  getOrganization(orgId: string): Promise<Organization> {
    return this.request<Organization>("GET", `/v1/orgs/${orgId}`);
  }

  updateOrganization(orgId: string, payload: UpdateOrganizationPayload): Promise<Organization> {
    return this.request<Organization>("PATCH", `/v1/orgs/${orgId}`, { body: payload });
  }

  switchOrganization(orgId: string): Promise<SwitchOrganizationResponse> {
    return this.request<SwitchOrganizationResponse>("POST", `/v1/orgs/${orgId}/switch`);
  }

  // --- Members & Invitations
  listMembers(orgId: string): Promise<OrganizationMember[]> {
    return this.request<OrganizationMember[]>("GET", `/v1/orgs/${orgId}/members`);
  }

  updateMemberRole(orgId: string, userId: string, roleCode: RoleCode): Promise<OrganizationMember> {
    return this.request<OrganizationMember>("PATCH", `/v1/orgs/${orgId}/members/${userId}`, {
      body: { role_code: roleCode },
    });
  }

  removeMember(orgId: string, userId: string): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/members/${userId}`);
  }

  createInvitation(orgId: string, payload: CreateInvitationPayload): Promise<InvitationCreated> {
    return this.request<InvitationCreated>("POST", `/v1/orgs/${orgId}/invitations`, { body: payload });
  }

  listInvitations(orgId: string): Promise<Invitation[]> {
    return this.request<Invitation[]>("GET", `/v1/orgs/${orgId}/invitations`);
  }

  revokeInvitation(orgId: string, invitationId: string): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/invitations/${invitationId}`);
  }

  acceptInvitation(token: string): Promise<Organization> {
    return this.request<Organization>("POST", "/v1/invitations/accept", { body: { token } });
  }

  // --- Projects
  listProjects(orgId: string, params?: ListProjectsParams): Promise<ProjectListResponse> {
    return this.request<ProjectListResponse>("GET", `/v1/orgs/${orgId}/projects`, {
      query: params ? { ...params } : undefined,
    });
  }

  createProject(orgId: string, payload: CreateProjectPayload): Promise<Project> {
    return this.request<Project>("POST", `/v1/orgs/${orgId}/projects`, { body: payload });
  }

  getProject(orgId: string, projectId: string): Promise<Project> {
    return this.request<Project>("GET", `/v1/orgs/${orgId}/projects/${projectId}`);
  }

  updateProject(orgId: string, projectId: string, payload: UpdateProjectPayload): Promise<Project> {
    return this.request<Project>("PATCH", `/v1/orgs/${orgId}/projects/${projectId}`, { body: payload });
  }

  archiveProject(orgId: string, projectId: string): Promise<Project> {
    return this.request<Project>("POST", `/v1/orgs/${orgId}/projects/${projectId}/archive`);
  }

  restoreProject(orgId: string, projectId: string): Promise<Project> {
    return this.request<Project>("POST", `/v1/orgs/${orgId}/projects/${projectId}/restore`);
  }

  deleteProject(orgId: string, projectId: string, confirm = false): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/projects/${projectId}`, {
      query: { confirm },
    });
  }

  listProjectMembers(orgId: string, projectId: string): Promise<ProjectMember[]> {
    return this.request<ProjectMember[]>("GET", `/v1/orgs/${orgId}/projects/${projectId}/members`);
  }

  addProjectMember(orgId: string, projectId: string, userId: string, roleCode: RoleCode): Promise<ProjectMember> {
    return this.request<ProjectMember>("POST", `/v1/orgs/${orgId}/projects/${projectId}/members`, {
      body: { user_id: userId, role_code: roleCode },
    });
  }

  updateProjectMemberRole(
    orgId: string,
    projectId: string,
    userId: string,
    roleCode: RoleCode
  ): Promise<ProjectMember> {
    return this.request<ProjectMember>("PATCH", `/v1/orgs/${orgId}/projects/${projectId}/members/${userId}`, {
      body: { role_code: roleCode },
    });
  }

  removeProjectMember(orgId: string, projectId: string, userId: string): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/projects/${projectId}/members/${userId}`);
  }

  // --- Design Models, CAD Commands & Revisions
  listDesignModels(orgId: string, projectId: string): Promise<DesignModelSummary[]> {
    return this.request<DesignModelSummary[]>("GET", `/v1/orgs/${orgId}/projects/${projectId}/models`);
  }

  createDesignModel(
    orgId: string,
    projectId: string,
    payload: CreateDesignModelPayload
  ): Promise<DesignModelStateResponse> {
    return this.request<DesignModelStateResponse>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models`,
      { body: payload }
    );
  }

  getDesignModel(orgId: string, projectId: string, modelId: string): Promise<DesignModelStateResponse> {
    return this.request<DesignModelStateResponse>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}`
    );
  }

  executeDesignCommand(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: ExecuteCommandPayload
  ): Promise<CommandExecutionResponse> {
    return this.request<CommandExecutionResponse>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/commands`,
      { body: payload }
    );
  }

  undoDesignRevision(orgId: string, projectId: string, modelId: string): Promise<CommandExecutionResponse> {
    return this.request<CommandExecutionResponse>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/undo`
    );
  }

  redoDesignRevision(orgId: string, projectId: string, modelId: string): Promise<CommandExecutionResponse> {
    return this.request<CommandExecutionResponse>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/redo`
    );
  }

  listDesignRevisions(orgId: string, projectId: string, modelId: string): Promise<RevisionRecordDTO[]> {
    return this.request<RevisionRecordDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/revisions`
    );
  }

  createNamedVersion(
    orgId: string,
    projectId: string,
    modelId: string,
    label: string
  ): Promise<NamedVersionDTO> {
    return this.request<NamedVersionDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/named-versions`,
      { body: { label } }
    );
  }

  // --- AI Architect Runs, Candidate Proposals & Approval
  createAIRun(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: CreateAIRunPayload
  ): Promise<AIRunDTO> {
    return this.request<AIRunDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/runs`,
      { body: payload }
    );
  }

  listAIRuns(orgId: string, projectId: string, modelId: string): Promise<AIRunDTO[]> {
    return this.request<AIRunDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/runs`
    );
  }

  acceptAIProposal(
    orgId: string,
    projectId: string,
    modelId: string,
    proposalId: string
  ): Promise<CommandExecutionResponse> {
    return this.request<CommandExecutionResponse>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/proposals/${proposalId}/accept`
    );
  }

  rejectAIProposal(
    orgId: string,
    projectId: string,
    modelId: string,
    proposalId: string
  ): Promise<AIProposalDTO> {
    return this.request<AIProposalDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/proposals/${proposalId}/reject`
    );
  }

  // --- Phase 6: Performance Analysis, What-If, Optimization, Extraction & Project Design Memory
  analyzeDesignModel(orgId: string, projectId: string, modelId: string): Promise<AnalysisRecordDTO> {
    return this.request<AnalysisRecordDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/analyze`
    );
  }

  listDesignAnalyses(orgId: string, projectId: string, modelId: string): Promise<AnalysisRecordDTO[]> {
    return this.request<AnalysisRecordDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/analyses`
    );
  }

  runWhatIfSimulation(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: WhatIfRequestPayload
  ): Promise<WhatIfResultDTO> {
    return this.request<WhatIfResultDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/what-if`,
      { body: payload }
    );
  }

  optimizeDesignModel(
    orgId: string,
    projectId: string,
    modelId: string,
    activeLevelId?: string | null
  ): Promise<AIRunDTO> {
    return this.request<AIRunDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/optimize`,
      { body: { active_level_id: activeLevelId ?? null } }
    );
  }

  extractFloorPlan(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: { filename: string; svg_content: string; active_level_id?: string | null }
  ): Promise<ExtractPlanResponseDTO> {
    return this.request<ExtractPlanResponseDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/ai/extract-plan`,
      { body: payload }
    );
  }

  listProjectMemories(orgId: string, projectId: string): Promise<DesignMemoryDTO[]> {
    return this.request<DesignMemoryDTO[]>("GET", `/v1/orgs/${orgId}/projects/${projectId}/ai/memories`);
  }

  createProjectMemory(
    orgId: string,
    projectId: string,
    payload: CreateMemoryPayload
  ): Promise<DesignMemoryDTO> {
    return this.request<DesignMemoryDTO>("POST", `/v1/orgs/${orgId}/projects/${projectId}/ai/memories`, {
      body: payload,
    });
  }

  deleteProjectMemory(orgId: string, projectId: string, memoryId: string): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/projects/${projectId}/ai/memories/${memoryId}`);
  }

  // --- Phase 7: Construction Engine (Materials, Price Books, BOQ, Estimates, VE & CPM Schedules)
  listMaterialsCatalog(
    orgId: string,
    params?: { category?: string; trade?: string; q?: string }
  ): Promise<MaterialSpecDTO[]> {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.trade) qs.set("trade", params.trade);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<MaterialSpecDTO[]>("GET", `/v1/orgs/${orgId}/construction/materials${suffix}`);
  }

  listPriceBooks(orgId: string): Promise<PriceBookSummaryDTO[]> {
    return this.request<PriceBookSummaryDTO[]>("GET", `/v1/orgs/${orgId}/construction/price-books`);
  }

  createPriceBook(orgId: string, payload: CreatePriceBookPayload): Promise<PriceBookSummaryDTO> {
    return this.request<PriceBookSummaryDTO>("POST", `/v1/orgs/${orgId}/construction/price-books`, {
      body: payload,
    });
  }

  deletePriceBook(orgId: string, priceBookId: string): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/construction/price-books/${priceBookId}`);
  }

  createConstructionEstimate(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: CreateEstimatePayload = {}
  ): Promise<EstimateRecordDTO> {
    return this.request<EstimateRecordDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/construction/estimate`,
      { body: payload }
    );
  }

  listConstructionEstimates(
    orgId: string,
    projectId: string,
    modelId: string
  ): Promise<EstimateRecordDTO[]> {
    return this.request<EstimateRecordDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/construction/estimates`
    );
  }

  async downloadEstimateCsv(
    orgId: string,
    projectId: string,
    modelId: string,
    estimateId: string
  ): Promise<string> {
    const token = this.getToken ? await this.getToken() : null;
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await this.fetchImpl(
      `${this.baseUrl}/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/construction/estimates/${estimateId}/export.csv`,
      { method: "GET", headers }
    );
    if (!res.ok) {
      throw new Error(`CSV export failed with HTTP ${res.status}`);
    }
    return res.text();
  }

  optimizeConstructionBudget(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: { target_budget: number; region_code?: string; price_book_id?: string | null }
  ): Promise<BudgetOptimizationReportDTO> {
    return this.request<BudgetOptimizationReportDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/construction/budget-optimize`,
      { body: payload }
    );
  }

  createConstructionSchedule(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: { start_date?: string | null; region_code?: string } = {}
  ): Promise<ScheduleRecordDTO> {
    return this.request<ScheduleRecordDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/construction/schedule`,
      { body: payload }
    );
  }

  listConstructionSchedules(
    orgId: string,
    projectId: string,
    modelId: string
  ): Promise<ScheduleRecordDTO[]> {
    return this.request<ScheduleRecordDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/construction/schedules`
    );
  }

  // --- Phase 8: Collaboration, Approvals, Visual Diff, DXF/IFC4/PDF, Documents & Contractors
  listCommentThreads(orgId: string, projectId: string, modelId: string): Promise<CommentThreadDTO[]> {
    return this.request<CommentThreadDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/threads`
    );
  }

  createCommentThread(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: {
      title: string;
      body: string;
      entity_id?: string | null;
      level_entity_id?: string | null;
      anchor_x_mm?: number | null;
      anchor_y_mm?: number | null;
    }
  ): Promise<CommentThreadDTO> {
    return this.request<CommentThreadDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/threads`,
      { body: payload }
    );
  }

  addThreadComment(
    orgId: string,
    projectId: string,
    modelId: string,
    threadId: string,
    body: string
  ): Promise<CommentDTO> {
    return this.request<CommentDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/threads/${threadId}/comments`,
      { body: { body } }
    );
  }

  updateThreadStatus(
    orgId: string,
    projectId: string,
    modelId: string,
    threadId: string,
    status: "open" | "resolved"
  ): Promise<CommentThreadDTO> {
    return this.request<CommentThreadDTO>(
      "PATCH",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/threads/${threadId}`,
      { body: { status } }
    );
  }

  listApprovals(orgId: string, projectId: string, modelId: string): Promise<ApprovalDTO[]> {
    return this.request<ApprovalDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/approvals`
    );
  }

  createApproval(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: {
      title: string;
      stage: ApprovalDTO["stage"];
      request_notes?: string;
    }
  ): Promise<ApprovalDTO> {
    return this.request<ApprovalDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/approvals`,
      { body: payload }
    );
  }

  decideApproval(
    orgId: string,
    projectId: string,
    modelId: string,
    approvalId: string,
    payload: { decision: "approved" | "changes_requested" | "rejected"; decision_notes?: string }
  ): Promise<ApprovalDTO> {
    return this.request<ApprovalDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/approvals/${approvalId}/decide`,
      { body: payload }
    );
  }

  getVisualDiff(
    orgId: string,
    projectId: string,
    modelId: string,
    fromRev: number,
    toRev: number
  ): Promise<VisualDiffReportDTO> {
    return this.request<VisualDiffReportDTO>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/diff?from_rev=${fromRev}&to_rev=${toRev}`
    );
  }

  async downloadModelExport(
    orgId: string,
    projectId: string,
    modelId: string,
    format: "dxf" | "ifc4" | "pdf-sheet",
    levelId?: string | null
  ): Promise<Blob> {
    const token = this.getToken ? await this.getToken() : null;
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const qs = levelId && format !== "ifc4" ? `?level_id=${encodeURIComponent(levelId)}` : "";
    const res = await this.fetchImpl(
      `${this.baseUrl}/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/exports/${format}${qs}`,
      { method: "GET", headers }
    );
    if (!res.ok) {
      throw new Error(`Export ${format} failed with HTTP ${res.status}`);
    }
    return res.blob();
  }

  importModelIFC4(
    orgId: string,
    projectId: string,
    modelId: string,
    payload: { filename: string; ifc_content: string; level_id?: string | null }
  ): Promise<ImportIFC4ResponseDTO> {
    return this.request<ImportIFC4ResponseDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/models/${modelId}/imports/ifc4`,
      { body: payload }
    );
  }

  listProjectDocuments(orgId: string, projectId: string): Promise<DocumentDTO[]> {
    return this.request<DocumentDTO[]>("GET", `/v1/orgs/${orgId}/projects/${projectId}/documents`);
  }

  createProjectDocument(
    orgId: string,
    projectId: string,
    payload: {
      title: string;
      category: string;
      filename: string;
      mime_type?: string;
      content_text: string;
      model_id?: string | null;
    }
  ): Promise<DocumentDTO> {
    return this.request<DocumentDTO>("POST", `/v1/orgs/${orgId}/projects/${projectId}/documents`, {
      body: payload,
    });
  }

  deleteProjectDocument(orgId: string, projectId: string, documentId: string): Promise<void> {
    return this.request<void>("DELETE", `/v1/orgs/${orgId}/projects/${projectId}/documents/${documentId}`);
  }

  listVendors(orgId: string): Promise<VendorDTO[]> {
    return this.request<VendorDTO[]>("GET", `/v1/orgs/${orgId}/construction/vendors`);
  }

  createVendor(
    orgId: string,
    payload: {
      name: string;
      trade: string;
      contact_name?: string;
      contact_email?: string;
      phone?: string;
      region_code?: string;
    }
  ): Promise<VendorDTO> {
    return this.request<VendorDTO>("POST", `/v1/orgs/${orgId}/construction/vendors`, { body: payload });
  }

  listRFQs(orgId: string, projectId: string): Promise<RFQDTO[]> {
    return this.request<RFQDTO[]>("GET", `/v1/orgs/${orgId}/projects/${projectId}/construction/rfqs`);
  }

  createRFQ(
    orgId: string,
    projectId: string,
    payload: { title: string; trade: string; vendor_id?: string | null; model_id?: string | null; notes?: string }
  ): Promise<RFQDTO> {
    return this.request<RFQDTO>("POST", `/v1/orgs/${orgId}/projects/${projectId}/construction/rfqs`, {
      body: payload,
    });
  }

  updateRFQ(
    orgId: string,
    projectId: string,
    rfqId: string,
    payload: { status?: RFQDTO["status"]; quoted_amount?: number | null; notes?: string }
  ): Promise<RFQDTO> {
    return this.request<RFQDTO>(
      "PATCH",
      `/v1/orgs/${orgId}/projects/${projectId}/construction/rfqs/${rfqId}`,
      { body: payload }
    );
  }

  listSiteProgress(orgId: string, projectId: string): Promise<ProgressUpdateDTO[]> {
    return this.request<ProgressUpdateDTO[]>(
      "GET",
      `/v1/orgs/${orgId}/projects/${projectId}/construction/progress`
    );
  }

  createSiteProgress(
    orgId: string,
    projectId: string,
    payload: {
      wbs_code: string;
      task_name: string;
      percent_complete: number;
      status: ProgressUpdateDTO["status"];
      notes?: string;
      model_id?: string | null;
    }
  ): Promise<ProgressUpdateDTO> {
    return this.request<ProgressUpdateDTO>(
      "POST",
      `/v1/orgs/${orgId}/projects/${projectId}/construction/progress`,
      { body: payload }
    );
  }

  // --- Phase 9: Commercial SaaS (Plans, Billing, Usage, Notifications, Admin & Enterprise)
  listBillingPlans(): Promise<PlanDTO[]> {
    return this.request<PlanDTO[]>("GET", "/v1/billing/plans");
  }

  getOrgSubscription(orgId: string): Promise<SubscriptionDTO> {
    return this.request<SubscriptionDTO>("GET", `/v1/orgs/${orgId}/billing/subscription`);
  }

  changeOrgSubscription(
    orgId: string,
    payload: { plan_code: PlanDTO["code"]; billing_interval: "monthly" | "annual" }
  ): Promise<SubscriptionDTO> {
    return this.request<SubscriptionDTO>("POST", `/v1/orgs/${orgId}/billing/subscription`, {
      body: payload,
    });
  }

  getOrgUsage(orgId: string): Promise<UsageSummaryDTO> {
    return this.request<UsageSummaryDTO>("GET", `/v1/orgs/${orgId}/billing/usage`);
  }

  listOrgInvoices(orgId: string): Promise<InvoiceDTO[]> {
    return this.request<InvoiceDTO[]>("GET", `/v1/orgs/${orgId}/billing/invoices`);
  }

  listNotifications(orgId: string): Promise<NotificationDTO[]> {
    return this.request<NotificationDTO[]>("GET", `/v1/orgs/${orgId}/notifications`);
  }

  markNotificationRead(orgId: string, notificationId: string): Promise<NotificationDTO> {
    return this.request<NotificationDTO>(
      "POST",
      `/v1/orgs/${orgId}/notifications/${notificationId}/read`
    );
  }

  markAllNotificationsRead(orgId: string): Promise<{ marked_read: number }> {
    return this.request<{ marked_read: number }>("POST", `/v1/orgs/${orgId}/notifications/read-all`);
  }

  getAdminOverview(orgId: string): Promise<AdminOverviewDTO> {
    return this.request<AdminOverviewDTO>("GET", `/v1/orgs/${orgId}/admin/overview`);
  }

  getEnterpriseSettings(orgId: string): Promise<EnterpriseSettingsDTO> {
    return this.request<EnterpriseSettingsDTO>("GET", `/v1/orgs/${orgId}/enterprise`);
  }

  updateEnterpriseSettings(
    orgId: string,
    payload: Partial<Omit<EnterpriseSettingsDTO, "org_id" | "updated_at">>
  ): Promise<EnterpriseSettingsDTO> {
    return this.request<EnterpriseSettingsDTO>("PATCH", `/v1/orgs/${orgId}/enterprise`, {
      body: payload,
    });
  }

  listAuditEvents(orgId: string, limit = 100): Promise<AuditEventDTO[]> {
    return this.request<AuditEventDTO[]>("GET", `/v1/orgs/${orgId}/audit/events?limit=${limit}`);
  }

  async downloadAuditCsv(orgId: string): Promise<string> {
    const token = this.getToken ? await this.getToken() : null;
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await this.fetchImpl(`${this.baseUrl}/v1/orgs/${orgId}/audit/export.csv`, {
      method: "GET",
      headers,
    });
    if (!res.ok) throw new Error(`Audit CSV export failed with HTTP ${res.status}`);
    return res.text();
  }
}
