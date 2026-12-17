import type {
  AIProposalDTO,
  AIRunDTO,
  CommandExecutionResponse,
  CreateAIRunPayload,
  CreateDesignModelPayload,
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
}
