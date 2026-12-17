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

import type { BuildingModel, ChangeSet } from "@archon/cbm-ts";

export interface DesignModelSummary {
  id: string;
  org_id: string;
  project_id: string;
  model_entity_id: string;
  name: string;
  schema_version: string;
  head_revision: number;
  content_hash: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface CreateDesignModelPayload {
  name: string;
  plot_width_mm?: number;
  plot_depth_mm?: number;
  true_north_deg?: number;
}

export interface ValidationIssueDTO {
  code: string;
  severity: "error" | "warning";
  entity_id: string;
  message: string;
  related_ids: string[];
  source_code?: string | null;
}

export interface DerivedRoomDTO {
  room_id: string;
  level_id: string;
  area_mm2: number;
  area_m2: number;
  perimeter_mm: number;
  min_width_mm: number;
  net_outer_ring: number[][];
  adjacent_room_ids: string[];
  connected_room_ids: string[];
}

export interface DerivedPlotDTO {
  area_mm2: number;
  area_m2: number;
  perimeter_mm: number;
  buildable_area_mm2: number;
  buildable_area_m2: number;
  buildable_outer_ring: number[][];
}

export interface DerivedSummaryDTO {
  plot: DerivedPlotDTO;
  rooms: Record<string, DerivedRoomDTO>;
}

export interface DesignModelStateResponse {
  summary: DesignModelSummary;
  document: BuildingModel;
  derived: DerivedSummaryDTO;
  validation_issues: ValidationIssueDTO[];
  can_undo: boolean;
  can_redo: boolean;
}

export type DesignCommandType =
  | "create_level"
  | "update_level"
  | "delete_level"
  | "create_wall"
  | "create_wall_rectangle"
  | "move_wall"
  | "move_joint"
  | "split_wall"
  | "merge_walls"
  | "delete_wall"
  | "update_wall"
  | "add_door"
  | "update_door"
  | "delete_door"
  | "add_window"
  | "update_window"
  | "delete_window"
  | "create_room"
  | "update_room"
  | "delete_room"
  | "add_dimension"
  | "delete_dimension"
  | "add_furniture"
  | "update_furniture"
  | "delete_furniture"
  | "add_roof"
  | "update_roof"
  | "delete_roof"
  | "add_slab"
  | "delete_slab"
  | "add_staircase"
  | "delete_staircase"
  | "add_material"
  | "update_material";

export interface ExecuteCommandPayload {
  command_id: string;
  type: DesignCommandType;
  base_revision: number;
  payload: Record<string, unknown>;
}

export interface CommandExecutionResponse {
  revision: number;
  content_hash: string;
  changeset: ChangeSet;
  document: BuildingModel;
  derived: DerivedSummaryDTO;
  validation_issues: ValidationIssueDTO[];
  can_undo: boolean;
  can_redo: boolean;
}

export interface RevisionRecordDTO {
  id: string;
  number: number;
  parent_number: number | null;
  command_id: string;
  command_type: string;
  summary: string;
  author_kind: string;
  content_hash: string;
  created_at: string;
}

export interface NamedVersionDTO {
  id: string;
  model_id: string;
  revision_id: string;
  label: string;
  created_at: string;
}

export interface CreateAIRunPayload {
  prompt: string;
  active_level_id?: string | null;
  num_candidates?: number;
  seed?: number;
}

export interface AIToolInvocationDTO {
  id: string;
  step_id: string;
  tool_name: string;
  tool_version: number;
  args: Record<string, unknown>;
  result_summary: Record<string, unknown>;
  status: string;
  permission_decision: string;
  latency_ms: number;
  created_at: string;
}

export interface SolvedRoomBoxDTO {
  name: string;
  function: string;
  zone: string;
  x_mm: number;
  y_mm: number;
  width_mm: number;
  depth_mm: number;
  target_area_m2: number;
}

export interface AIProposalMetricsDTO {
  geometry_valid: boolean;
  error_count: number;
  warning_count: number;
  room_count: number;
  total_net_area_m2: number;
  footprint_area_m2: number;
  compactness_ratio: number;
  area_accuracy_score: number;
  adjacency_satisfaction: number;
  daylight_access_ratio: number;
  window_to_floor_ratio: number;
  estimated_cost_usd: number;
  overall_score: number;
}

export interface AIProposalDTO {
  id: string;
  run_id: string;
  model_id: string;
  base_revision: number;
  proposal_key: string;
  title: string;
  strategy: string;
  seed: number;
  rationale: string;
  advisory_notice: string;
  metrics: AIProposalMetricsDTO;
  rooms: SolvedRoomBoxDTO[];
  validation_issues: Array<Record<string, unknown>>;
  repair_attempts: number;
  status: "pending" | "accepted" | "rejected";
  committed_revision: number | null;
  created_at: string;
  decided_at: string | null;
}

export interface AIRunDTO {
  id: string;
  org_id: string;
  project_id: string;
  model_id: string;
  prompt: string;
  intent: string;
  status: string;
  provider: string;
  model_name: string;
  summary: string;
  advisory_notice: string;
  brief: Record<string, unknown> | null;
  plan: Array<Record<string, unknown>>;
  comparison: Record<string, unknown>;
  token_usage: Record<string, number>;
  cost_usd: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  finished_at: string | null;
  proposals: AIProposalDTO[];
  tool_invocations: AIToolInvocationDTO[];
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
