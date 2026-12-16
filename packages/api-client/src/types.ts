export type RoleCode =
  | "owner"
  | "admin"
  | "architect"
  | "engineer"
  | "designer"
  | "contractor"
  | "viewer"
  | "billing_admin";

export const ALL_ROLE_CODES: readonly RoleCode[] = [
  "owner",
  "admin",
  "architect",
  "engineer",
  "designer",
  "contractor",
  "viewer",
  "billing_admin",
] as const;

export interface ProblemIssue {
  loc?: (string | number)[];
  message: string;
  type?: string;
}

export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  code: string;
  request_id?: string;
  issues?: ProblemIssue[];
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string | null;
  default_org_id: string | null;
  is_active: boolean;
  external_provider: string | null;
  created_at: string;
  updated_at: string;
}

export interface UpdateProfilePayload {
  full_name?: string | null;
  default_org_id?: string | null;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  status: string;
  role_code: RoleCode | null;
  created_at: string;
  updated_at: string;
}

export interface CreateOrganizationPayload {
  name: string;
  slug: string;
}

export interface UpdateOrganizationPayload {
  name?: string;
  slug?: string;
}

export interface SwitchOrganizationResponse {
  active_org_id: string;
  role_code: RoleCode;
}

export interface OrganizationMember {
  id: string;
  org_id: string;
  user_id: string;
  email: string;
  full_name: string | null;
  role_code: RoleCode;
  status: string;
  created_at: string;
}

export interface Invitation {
  id: string;
  org_id: string;
  email: string;
  role_code: RoleCode;
  status: string;
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
}

export interface InvitationCreated extends Invitation {
  invitation_token: string;
}

export interface CreateInvitationPayload {
  email: string;
  role_code?: RoleCode;
  expires_in_days?: number;
}

export interface Project {
  id: string;
  org_id: string;
  name: string;
  description: string | null;
  status: "active" | "archived" | "deleted" | string;
  created_by_user_id: string | null;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectListResponse {
  items: Project[];
  next_cursor: string | null;
  total: number;
}

export interface ListProjectsParams {
  limit?: number;
  cursor?: string | null;
  q?: string;
  status?: "active" | "archived" | "all";
  sort_by?: "updated_at" | "created_at" | "name";
  sort_order?: "asc" | "desc";
}

export interface CreateProjectPayload {
  name: string;
  description?: string | null;
}

export interface UpdateProjectPayload {
  name?: string;
  description?: string | null;
}

export interface ProjectMember {
  id: string;
  org_id: string;
  project_id: string;
  user_id: string;
  email: string;
  full_name: string | null;
  role_code: RoleCode;
  created_at: string;
}
