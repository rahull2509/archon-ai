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

export interface AdvisoryRuleFindingDTO {
  rule_id: string;
  ruleset: string;
  citation: string;
  entity_id: string;
  status: "pass" | "advisory_warning" | "advisory_fail";
  measured_value: string;
  threshold: string;
  message: string;
  remediation?: string | null;
}

export interface FullPerformanceReportDTO {
  advisory_notice: string;
  overall_performance_score: number;
  daylight: {
    average_daylight_factor_pct: number;
    overall_window_to_floor_ratio: number;
    facade_wwr: Record<string, number>;
    rooms: Array<{
      room_id: string;
      room_name: string;
      window_to_floor_ratio: number;
      daylight_factor_pct: number;
      rating: string;
      recommendation?: string | null;
    }>;
  };
  ventilation: {
    cross_ventilated_ratio: number;
    average_ventilation_ratio: number;
    rooms: Array<{
      room_id: string;
      room_name: string;
      ventilation_ratio: number;
      ventilation_mode: string;
      rating: string;
    }>;
  };
  energy: {
    total_conditioned_area_m2: number;
    overall_wwr: number;
    envelope_u_value_w_m2k: number;
    estimated_eui_kwh_m2_yr: number;
    rating: string;
    assumptions: string[];
  };
  advisory_compliance: {
    ruleset_name: string;
    pass_count: number;
    warning_count: number;
    fail_count: number;
    findings: AdvisoryRuleFindingDTO[];
  };
}

export interface AnalysisRecordDTO {
  id: string;
  model_id: string;
  model_revision: number;
  content_hash: string;
  overall_score: number;
  report: FullPerformanceReportDTO;
  created_at: string;
}

export interface WhatIfRequestPayload {
  name: string;
  glazing_scale_pct?: number;
  exterior_wall_thickness_delta_mm?: number;
  ceiling_height_mm?: number | null;
  true_north_deg?: number | null;
  upgrade_windows_to_casement?: boolean;
}

export interface WhatIfResultDTO {
  scenario_name: string;
  geometry_valid: boolean;
  advisory_notice: string;
  summary: string;
  before: FullPerformanceReportDTO;
  after: FullPerformanceReportDTO;
  deltas: {
    delta_performance_score: number;
    delta_daylight_factor_pct: number;
    delta_cross_vent_ratio: number;
    delta_eui_kwh_m2_yr: number;
    delta_advisory_fails: number;
    delta_estimated_cost_usd: number;
  };
}

export interface ExtractPlanResponseDTO {
  source_filename: string;
  extractor: string;
  confidence: number;
  requires_human_confirmation: boolean;
  warnings: string[];
  run: AIRunDTO;
}

export interface DesignMemoryDTO {
  id: string;
  org_id: string;
  project_id: string;
  kind: "preference" | "constraint" | "decision" | "material" | "feedback";
  content: string;
  tags: string[];
  source_revision: number | null;
  created_at: string;
}

export interface CreateMemoryPayload {
  kind: DesignMemoryDTO["kind"];
  content: string;
  tags?: string[];
  source_revision?: number | null;
}

// --- Phase 7: Construction Engine (Materials, Regional Price Books, BOQ, VE & CPM Schedule)

export interface MaterialSpecDTO {
  code: string;
  name: string;
  category: string;
  trade: string;
  unit: string;
  density_kg_m3: number | null;
  thermal_conductivity_w_mk: number | null;
  embodied_carbon_kg_per_unit: number;
  default_waste_factor_pct: number;
  base_material_rate_usd: number;
  base_labor_rate_usd: number;
  notes: string;
}

export interface PriceBookSummaryDTO {
  id: string | null;
  source: "builtin" | "organization";
  code: string;
  name: string;
  region_code: string;
  base_region_code: string;
  currency: string;
  version: string;
  material_multiplier: number;
  labor_multiplier: number;
  overhead_pct: number;
  contingency_pct: number;
  is_default: boolean;
  override_count: number;
  created_at: string | null;
}

export interface CreatePriceBookPayload {
  code: string;
  name: string;
  region_code: string;
  base_region_code?: string;
  currency: string;
  version?: string;
  material_multiplier?: number;
  labor_multiplier?: number;
  overhead_pct?: number;
  contingency_pct?: number;
  is_default?: boolean;
  overrides?: Array<{
    item_code: string;
    trade: string;
    description: string;
    unit: "m2" | "m3" | "m" | "kg" | "ea" | "point" | "ls";
    material_rate: number;
    labor_rate: number;
    waste_factor_pct?: number;
    embodied_carbon_kg_per_unit?: number;
  }>;
}

export interface BOQLineItemDTO {
  line_no: number;
  item_code: string;
  trade: string;
  description: string;
  unit: string;
  net_quantity: number;
  waste_factor_pct: number;
  gross_quantity: number;
  material_rate: number;
  labor_rate: number;
  unit_rate: number;
  material_cost: number;
  labor_cost: number;
  total_cost: number;
  embodied_carbon_kg: number;
  level_id: string | null;
  source_entity_ids: string[];
  formula_note: string;
}

export interface TradeSubtotalDTO {
  trade: string;
  material_cost: number;
  labor_cost: number;
  total_cost: number;
  share_pct: number;
}

export interface CostEstimateReportDTO {
  advisory_only: true;
  disclaimer: string;
  model_id: string;
  model_revision: number;
  content_hash: string;
  price_book_code: string;
  price_book_name: string;
  region_code: string;
  currency: string;
  qto: {
    level_count: number;
    gross_floor_area_m2: number;
    net_room_area_m2: number;
    footprint_area_m2: number;
    footprint_perimeter_m: number;
    exterior_wall_net_area_m2: number;
    interior_wall_net_area_m2: number;
    structural_concrete_m3: number;
    roof_area_m2: number;
    door_count: number;
    window_count: number;
    wet_room_count: number;
    assumptions: string[];
  };
  lines: BOQLineItemDTO[];
  trade_breakdown: TradeSubtotalDTO[];
  level_breakdown: Array<{
    level_id: string;
    level_name: string;
    net_area_m2: number;
    direct_cost: number;
  }>;
  direct_material_cost: number;
  direct_labor_cost: number;
  direct_subtotal: number;
  overhead_pct: number;
  overhead_amount: number;
  contingency_pct: number;
  contingency_amount: number;
  tax_pct: number;
  tax_amount: number;
  estimated_low: number;
  estimated_mid: number;
  estimated_high: number;
  cost_per_m2: number;
  total_embodied_carbon_kg: number;
  assumptions: string[];
}

export interface EstimateRecordDTO {
  id: string;
  model_id: string;
  model_revision: number;
  content_hash: string;
  price_book_code: string;
  region_code: string;
  currency: string;
  net_area_m2: number;
  direct_subtotal: number;
  estimated_low: number;
  estimated_mid: number;
  estimated_high: number;
  cost_per_m2: number;
  report: CostEstimateReportDTO;
  created_at: string;
}

export interface CreateEstimatePayload {
  region_code?: string;
  price_book_id?: string | null;
  overhead_pct?: number | null;
  contingency_pct?: number | null;
  tax_pct?: number;
}

export interface BudgetOptionDTO {
  option_id: string;
  category: string;
  title: string;
  description: string;
  estimated_savings: number;
  savings_pct: number;
  trade_off: string;
  affected_entity_ids: string[];
}

export interface BudgetOptimizationReportDTO {
  advisory_only: true;
  currency: string;
  current_mid_cost: number;
  target_budget: number;
  budget_gap: number;
  total_identified_savings: number;
  projected_optimized_cost: number;
  target_achievable: boolean;
  options: BudgetOptionDTO[];
}

export interface ScheduleTaskDTO {
  task_id: string;
  wbs_code: string;
  name: string;
  trade: string;
  level_id: string | null;
  predecessors: string[];
  duration_days: number;
  early_start_day: number;
  early_finish_day: number;
  late_start_day: number;
  late_finish_day: number;
  total_float_days: number;
  is_critical: boolean;
  start_date: string;
  end_date: string;
  crew_size: number;
  quantity_basis: string;
}

export interface ConstructionScheduleDTO {
  advisory_only: true;
  disclaimer: string;
  model_id: string;
  model_revision: number;
  start_date: string;
  projected_end_date: string;
  total_working_days: number;
  total_calendar_days: number;
  critical_path_task_ids: string[];
  tasks: ScheduleTaskDTO[];
}

export interface ScheduleRecordDTO {
  id: string;
  model_id: string;
  model_revision: number;
  start_date: string;
  projected_end_date: string;
  total_working_days: number;
  total_calendar_days: number;
  schedule: ConstructionScheduleDTO;
  created_at: string;
}

// --- Phase 8: Professional Workflows (Collab, Approvals, Diff, BIM/CAD Interop, Docs & Site)

export interface CommentDTO {
  id: string;
  thread_id: string;
  author_user_id: string | null;
  body: string;
  created_at: string;
}

export interface CommentThreadDTO {
  id: string;
  model_id: string;
  entity_id: string | null;
  level_entity_id: string | null;
  anchor_x_mm: number | null;
  anchor_y_mm: number | null;
  title: string;
  status: "open" | "resolved";
  created_by_user_id: string | null;
  resolved_by_user_id: string | null;
  resolved_at: string | null;
  created_at: string;
  comments: CommentDTO[];
}

export interface ApprovalDTO {
  id: string;
  model_id: string;
  model_revision: number;
  title: string;
  stage: "concept" | "schematic" | "design_dev" | "construction_docs";
  status: "pending" | "approved" | "changes_requested" | "rejected";
  request_notes: string;
  decision_notes: string | null;
  requested_by_user_id: string | null;
  decided_by_user_id: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface DiffEntityItemDTO {
  op: "add" | "remove" | "update";
  section: string;
  entity_id: string;
  summary: string;
  changed_fields: string[];
  geometry_hint: Record<string, unknown>;
}

export interface VisualDiffReportDTO {
  from_revision: number;
  to_revision: number;
  added_count: number;
  removed_count: number;
  modified_count: number;
  net_area_before_m2: number;
  net_area_after_m2: number;
  net_area_delta_m2: number;
  wall_count_delta: number;
  room_count_delta: number;
  items: DiffEntityItemDTO[];
}

export interface ImportIFC4ResponseDTO {
  imported_walls: number;
  imported_doors: number;
  imported_windows: number;
  imported_rooms: number;
  warnings: string[];
  model_revision: number;
  content_hash: string;
  document: Record<string, unknown>;
}

export interface DocumentDTO {
  id: string;
  project_id: string;
  model_id: string | null;
  title: string;
  category: string;
  filename: string;
  mime_type: string;
  content_sha256: string;
  size_bytes: number;
  version_number: number;
  uploaded_by_user_id: string | null;
  created_at: string;
}

export interface VendorDTO {
  id: string;
  name: string;
  trade: string;
  contact_name: string;
  contact_email: string;
  phone: string;
  region_code: string;
  rating: number;
  status: string;
  created_at: string;
}

export interface RFQDTO {
  id: string;
  project_id: string;
  model_id: string | null;
  vendor_id: string | null;
  title: string;
  trade: string;
  status: "draft" | "sent" | "quoted" | "awarded" | "closed";
  quoted_amount: number | null;
  currency: string;
  due_date: string | null;
  notes: string;
  created_at: string;
}

export interface ProgressUpdateDTO {
  id: string;
  project_id: string;
  model_id: string | null;
  wbs_code: string;
  task_name: string;
  percent_complete: number;
  status: "not_started" | "in_progress" | "delayed" | "completed";
  notes: string;
  reported_by_user_id: string | null;
  reported_at: string;
}

// --- Phase 9: Commercial SaaS (Plans, Billing, Usage, Notifications, Admin & Enterprise)

export interface PlanDTO {
  code: "free" | "pro" | "studio" | "enterprise";
  name: string;
  description: string;
  monthly_price_cents: number;
  annual_price_cents: number;
  currency: string;
  seat_limit: number;
  project_limit: number;
  ai_runs_per_month: number;
  exports_per_month: number;
  features: Record<string, boolean>;
}

export interface SubscriptionDTO {
  id: string;
  org_id: string;
  plan_code: PlanDTO["code"];
  plan_name: string;
  status: string;
  billing_interval: "monthly" | "annual";
  provider: string;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  entitlements: PlanDTO;
}

export interface UsageMeterItemDTO {
  metric: string;
  used: number;
  limit: number;
  utilization_pct: number;
  over_quota: boolean;
}

export interface UsageSummaryDTO {
  org_id: string;
  plan_code: string;
  period_start: string;
  period_end: string;
  meters: UsageMeterItemDTO[];
}

export interface InvoiceDTO {
  id: string;
  invoice_number: string;
  plan_code: string;
  status: string;
  currency: string;
  amount_due_cents: number;
  amount_paid_cents: number;
  issued_at: string;
  paid_at: string | null;
}

export interface NotificationDTO {
  id: string;
  kind: string;
  title: string;
  body: string;
  link_path: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface EnterpriseSettingsDTO {
  org_id: string;
  sso_enabled: boolean;
  sso_provider: "none" | "saml" | "oidc";
  sso_issuer_url: string | null;
  sso_domain: string | null;
  scim_enabled: boolean;
  data_residency_region: "us-east" | "eu-central" | "ap-south";
  audit_retention_days: number;
  enforce_mfa: boolean;
  ip_allowlist: string[];
  updated_at: string;
}

export interface AuditEventDTO {
  id: string;
  actor_user_id: string | null;
  actor_kind: string;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminOverviewDTO {
  org_id: string;
  plan_code: string;
  plan_name: string;
  subscription_status: string;
  active_members: number;
  total_projects: number;
  total_models: number;
  total_ai_runs: number;
  total_estimates: number;
  unread_notifications: number;
  recent_audit_events: AuditEventDTO[];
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
