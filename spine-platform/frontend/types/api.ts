/** Backend-aligned API types for Phase 1H. Canonical 14-column Spine schema only. */

export type UserRole = "CREATOR" | "SME_REVIEWER" | "ADMIN" | "VIEWER";

export type SpineStatus =
  | "DRAFT"
  | "GENERATING"
  | "GENERATED"
  | "IN_REVIEW"
  | "CHANGES_REQUESTED"
  | "APPROVED"
  | "PUBLISHED";

export type ReviewStatus =
  "PENDING" | "IN_PROGRESS" | "SUBMITTED" | "COMPLETED" | "CANCELLED";

export type GenerationJobStatus =
  "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}

export interface MeResponse {
  user_id: string;
  email: string;
  name: string;
  role: UserRole;
  is_active: boolean;
}

export type EnrichmentStatus = "running" | "completed";

export interface SpineListItem {
  id: string;
  name: string;
  cluster: string;
  cluster_code: string;
  pathway: string;
  pathway_code: string;
  status: SpineStatus;
  current_version_id: string | null;
  created_by: string;
  created_by_name?: string | null;
  assigned_sme_id: string | null;
  assigned_sme_name?: string | null;
  review_due_date: string | null;
  /** K12: "running" while standards are being mapped onto the rows (shown on page load). */
  enrichment_status?: EnrichmentStatus | null;
  /** ChatGPT unpack: "open" while batches are still being saved, then "completed". */
  unpack_status?: "open" | "completed" | null;
  unpack_committed_batches?: number | null;
  unpack_total_batches?: number | null;
  unpack_subject?: string | null;
  created_at: string;
  updated_at: string;
}

export interface UnpackActivityItem {
  spine_id: string;
  spine_name: string;
  unpack_status: "open" | "completed";
  unpack_committed_batches: number;
  unpack_total_batches: number;
  unpack_subject?: string | null;
}

export interface UnpackActivityResponse {
  items: UnpackActivityItem[];
}

export interface SpineListResponse {
  items: SpineListItem[];
  total: number;
}

/** GET /api/v1/dashboard/metrics — server-side counts; frontend must not re-aggregate. */
export interface DashboardStatusCounts {
  DRAFT: number;
  GENERATING: number;
  GENERATED: number;
  IN_REVIEW: number;
  CHANGES_REQUESTED: number;
  APPROVED: number;
  PUBLISHED: number;
}

export interface DashboardRecentSpine {
  id: string;
  name: string;
  cluster: string;
  pathway: string;
  status: SpineStatus;
  updated_at: string;
}

export interface DashboardMetricsResponse {
  total: number;
  by_status: DashboardStatusCounts;
  recent: DashboardRecentSpine[];
}

export interface SpineResponse {
  id: string;
  name: string;
  cluster: string;
  cluster_code: string;
  sub_cluster: string | null;
  pathway: string;
  pathway_code: string;
  course_levels: string[];
  foundation_standards: string | null;
  target_credentials: string | null;
  credential_blueprint: string | null;
  secondary_sources: string | null;
  special_constraints: string | null;
  /** Standards & Credentials groups; each has its own certificate columns. */
  credential_sets?: CredentialSet[];
  output_profile?: OutputProfile;
  source_links?: Partial<Record<SourceLinkKey, string>>;
  source_inputs?: Partial<Record<SourceLinkKey, SourceInputKeyPayload>>;
  status: SpineStatus;
  current_version_id: string | null;
  created_by: string;
  created_by_name?: string | null;
  assigned_sme_id: string | null;
  assigned_sme_name?: string | null;
  review_due_date: string | null;
  published_at: string | null;
  enrichment_status?: EnrichmentStatus | null;
  created_at: string;
  updated_at: string;
}

/** Inputs currently saved on an editable Spine. */
export interface SpineEditLibrarySelection extends LibrarySelectionInput {
  revision_id: string;
  generation_key: string;
  source_key: string;
  category: LibrarySourceCategory;
}

export interface SpineEditInputsResponse {
  spine: SpineResponse;
  library_selections: SpineEditLibrarySelection[];
  source_files: Partial<Record<SourceLinkKey, SourceInputFileRef[]>>;
}

/** Update setup on the SAME Spine ID (does not call POST /spines). */
export interface EditSpineRequest {
  expected_version_id: string;
  spine: CreateSpineRequest;
  existing_files: Partial<Record<SourceLinkKey, string[]>>;
}

export interface SourceInputFileRef {
  source_id: string;
  filename: string;
}

export interface SourceInputKeyPayload {
  urls?: string[];
  files?: SourceInputFileRef[];
}

export interface CreateSpineRequest {
  name: string;
  cluster: string;
  cluster_code: string;
  pathway: string;
  pathway_code: string;
  course_levels?: string[];
  sub_cluster?: string | null;
  foundation_standards?: string | null;
  target_credentials?: string | null;
  credential_blueprint?: string | null;
  secondary_sources?: string | null;
  special_constraints?: string | null;
  credential_sets?: CredentialSetInput[];
  output_profile?: OutputProfile;
  source_links?: Partial<Record<SourceLinkKey, string>>;
  source_inputs?: Partial<Record<SourceLinkKey, SourceInputKeyPayload>>;
  /** Pre-crawled Source Library records. Omitted when the spine still uses typed URLs. */
  library_selections?: LibrarySelectionInput[];
}

export interface LibrarySelectionInput {
  library_source_id: string;
  revision_id?: string | null;
}

export type LibrarySourceCategory =
  "STATE_STANDARD" | "ADVANCE_CTE" | "CERTIFICATE";

export type LibraryCrawlStatus =
  | "DRAFT"
  | "PENDING"
  | "QUEUED"
  | "CRAWLING"
  | "COMPLETED"
  | "PARTIALLY_COMPLETED"
  | "FAILED";

export interface LibrarySourceRecord {
  id: string;
  category: LibrarySourceCategory;
  name: string;
  description: string | null;
  source_key: string;
  state_code: string | null;
  url: string | null;
  original_filename: string | null;
  crawl_status: LibraryCrawlStatus;
  is_active: boolean;
  latest_revision_number: number;
  successful_revision_id: string | null;
  item_count: number | null;
  error_detail: string | null;
  crawled_at: string | null;
  metadata: Record<string, string | null | undefined>;
  usable: boolean;
  created_at: string;
  updated_at: string;
}

export interface LibraryExtractItem {
  id: string;
  text: string;
  group: string;
  relevance: string;
}

export interface LibraryRevisionRecord {
  id: string;
  revision_number: number;
  crawl_status: LibraryCrawlStatus;
  focus_text: string;
  started_at: string;
  completed_at: string | null;
  pages_discovered: number;
  item_count: number;
  error_detail: string | null;
  items?: LibraryExtractItem[];
}

export interface LibraryUsageRecord {
  spine_id: string;
  spine_name: string;
  spine_version_id: string;
  version_number: number;
  revision_id: string;
  revision_number: number;
  generation_key: string;
}

export interface LibrarySourceDetail extends LibrarySourceRecord {
  revisions: LibraryRevisionRecord[];
  usages: LibraryUsageRecord[];
}

export interface LibrarySourceListResponse {
  items: LibrarySourceRecord[];
  total: number;
}

export interface CredentialSetInput {
  foundation_standards: string | null;
  target_credentials: string | null;
  credential_blueprint: string | null;
}

export interface CredentialSet {
  foundation_standards: string;
  target_credentials: string;
  credential_blueprint: string;
  /** Column key: values sit in k12_fields as cert__<key>_id / _text / _uri. */
  key: string;
  /** The user's own name for the columns: "<label> ID", "<label> Standard Text", "<label> URI". */
  label: string;
}

export interface CertificateColumn {
  key: string;
  label: string;
}

/** legacy-v1 is the 14-column spine; k12-usmo-v2 is the K12 USMO spine. */
export type OutputProfile = "legacy-v1" | "k12-usmo-v2";

export const SOURCE_LINK_KEYS = [
  "advance_cte",
  "california",
  "colorado",
  "florida",
  "indiana",
  "ohio",
  "texas",
] as const;
export type SourceLinkKey = (typeof SOURCE_LINK_KEYS)[number];

/** Source link key -> [display label, k12_fields prefix], matching backend STANDARD_SOURCES. */
export const SOURCE_LINK_INFO: Record<
  SourceLinkKey,
  readonly [string, string]
> = {
  advance_cte: ["Advance CTE", "advance_cte"],
  california: ["California", "ca"],
  colorado: ["Colorado", "co"],
  florida: ["Florida", "fl"],
  indiana: ["Indiana", "in"],
  ohio: ["Ohio", "oh"],
  texas: ["Texas", "tx"],
};

export interface CrawlItem {
  id: string;
  text: string;
  group: string;
  relevance: string;
  uri?: string;
}

export interface CrawlExtract {
  origin: "spine" | "cache" | string;
  status: string;
  method: string;
  notes: string;
  document_id: string;
  document_code: string;
  url: string;
  read_url: string;
  failed_parts: number;
  cut_off_parts: number;
  problems?: string[];
  created_at: string | null;
  model_id: string;
  items: CrawlItem[];
}

export interface CrawlPageText {
  origin: "cache" | "reading" | string;
  fetched_url: string;
  method: string;
  fetched_at: string | null;
  expires_at: string | null;
  expired: boolean;
  page_text: string;
}

export interface SourceCrawlResponse {
  source_key: string;
  label: string;
  url: string;
  kind?: "standards" | "certificate" | string;
  ref_code?: string;
  problems?: string[];
  page: CrawlPageText | null;
  extracts: CrawlExtract[];
}

export type CrawlUiStatus =
  | "Pending"
  | "Queued"
  | "Crawling"
  | "Completed"
  | "Partially completed"
  | "Failed"
  | "Skipped";

export interface CrawlSummaryInput {
  kind: string;
  original?: string;
  normalized?: string;
  source_id?: string;
  filename?: string;
  status?: string;
  started_at?: string | null;
  completed_at?: string | null;
  item_count?: number | null;
  document_count?: number | null;
  notes?: string;
  method?: string;
  failed_parts?: number | null;
  cut_off_parts?: number | null;
  from_cache?: boolean | null;
}

export interface CrawlSummaryGroup {
  kind: string;
  source_key: string;
  label: string;
  ref_code?: string;
  primary_url?: string;
  status: CrawlUiStatus | string;
  extract_status?: string;
  item_count?: number | null;
  failed_parts?: number | null;
  cut_off_parts?: number | null;
  problems?: string[];
  inputs: CrawlSummaryInput[];
  generation_note?: GenerationSourceNote | null;
}

export interface CrawlSummaryResponse {
  spine_id: string;
  batch_status?: string | null;
  groups: CrawlSummaryGroup[];
}

export interface GenerationSourceNote {
  source?: string;
  label?: string;
  url?: string;
  kind?: string;
  message?: string;
}

export interface SpineVersionResponse {
  id: string;
  spine_id: string;
  version_number: number;
  status: SpineStatus;
  content_revision: number;
  created_by: string;
  created_by_name?: string | null;
  created_at: string;
  change_summary: string | null;
  reasoning?: string | null;
  /** Source gaps, plus a computed completion summary (kind "summary"). */
  generation_errors?: GenerationSourceNote[];
  evidence_ids: string[];
  row_count: number;
  approved_by_name?: string | null;
  approved_at?: string | null;
  duration_seconds?: number | null;
}

export interface SpineVersionListItem {
  id: string;
  version_number: number;
  status: SpineStatus;
  created_at: string;
  generated_at?: string | null;
  is_current: boolean;
  duration_seconds?: number | null;
}

export interface SpineVersionListResponse {
  current_version_id: string | null;
  items: SpineVersionListItem[];
}

/** Canonical 14-column Spine row (backend snake_case). */
export interface SpineRow {
  id: string;
  spine_version_id: string;
  row_order: number;
  course_id_national: string;
  national_cluster: string;
  national_pathway: string;
  course_level: string;
  competency_domain: string;
  national_skill_statement: string;
  target_credential: string;
  exam_objective_id: string;
  workplace_skill_code: string;
  required_tool_category: string;
  foundation_standard_ref: string;
  blooms_level: string;
  suggested_instr_hours: number;
  assessment_method: string;
  /** K12 USMO spines only: USMO ID and per-source standard mappings, plus each
   *  credential set's certificate values as cert__<key>_id / _text / _uri. */
  k12_fields?: Record<string, string> | null;
  /** K12 USMO spines only: the spine's credential sets, in column order. */
  certificate_columns?: CertificateColumn[];
  /** K12 USMO spines only: the separate objectives the USMO covers. */
  usmo_objectives?: string[] | null;
  /** K12 enrichment progress for this row: pending_advance_cte ... completed. */
  enrichment_status?: string | null;
  /** True for a row made with the row clone action. */
  is_clone?: boolean;
  created_at: string;
  edit_count?: number;
}

export const CANONICAL_ROW_FIELDS = [
  "course_id_national",
  "national_cluster",
  "national_pathway",
  "course_level",
  "competency_domain",
  "national_skill_statement",
  "target_credential",
  "exam_objective_id",
  "workplace_skill_code",
  "required_tool_category",
  "foundation_standard_ref",
  "blooms_level",
  "suggested_instr_hours",
  "assessment_method",
] as const;

export const MUTABLE_ROW_FIELDS = [
  "course_level",
  "competency_domain",
  "national_skill_statement",
  "required_tool_category",
  "blooms_level",
  "suggested_instr_hours",
] as const;

export const IMMUTABLE_ROW_FIELDS = [
  "course_id_national",
  "national_cluster",
  "national_pathway",
] as const;

export type MutableRowField = (typeof MUTABLE_ROW_FIELDS)[number];

/** Row edit payload; K12 USMO rows send their mapped columns in k12_fields. */
export type RowChanges = Partial<Record<MutableRowField, string | number>> & {
  k12_fields?: Record<string, string>;
};

export interface VersionRowsResponse {
  version_id: string;
  content_revision: number;
  status: SpineStatus;
  rows: SpineRow[];
}

export interface RowMutationResponse {
  row: SpineRow;
  content_revision: number;
}

export interface RowDeleteResponse {
  deleted_row_id: string;
  content_revision: number;
}

export interface DeleteSubjectsResponse {
  deleted_subjects: string[];
  deleted_row_count: number;
  content_revision: number;
}

export interface RowHistoryChange {
  field: string;
  before: unknown;
  after: unknown;
}

export interface RowHistoryItem {
  id: string;
  action: string;
  actor_id: string | null;
  actor_name?: string | null;
  created_at: string;
  edit_number: number | null;
  channel?: string | null;
  changed_fields: string[];
  changes: RowHistoryChange[];
}

export interface RowHistoryResponse {
  row_id: string;
  course_id_national: string;
  edit_count: number;
  items: RowHistoryItem[];
}

export interface ValidateVersionResponse {
  pass: boolean;
  row_count: number;
  total_hours: number;
  simulation_lab_count: number;
  warnings: string[];
}

export interface ReviewSummary {
  id: string;
  review_type: string | null;
  status: ReviewStatus;
  reviewer_id: string;
  reviewer_name?: string | null;
  version_id: string;
  submitted_at: string | null;
}

export interface SubmitReviewRequest {
  expected_revision: number;
  sme_user_id?: string;
  due_date?: string;
}

export interface SubmitReviewResponse {
  spine_id: string;
  version_id: string;
  status: SpineStatus;
  content_revision: number;
  review: ReviewSummary;
}

export interface ReviewDetail {
  id: string;
  spine_id: string;
  version_id: string;
  reviewer_id: string;
  reviewer_name?: string | null;
  status: ReviewStatus;
  review_type: string | null;
  comments: string | null;
  submitted_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  version_status: SpineStatus;
  content_revision: number;
  review_due_date: string | null;
}

export interface ReviewListResponse {
  items: ReviewDetail[];
}

export interface ReviewComment {
  id: string;
  review_id: string;
  spine_row_id: string | null;
  author_id: string;
  author_name?: string | null;
  comment_text: string;
  review_status: string | null;
  created_at: string;
}

export interface CommentListResponse {
  items: ReviewComment[];
}

export interface ReviewActionResponse {
  review: ReviewDetail;
  spine_status: SpineStatus;
  version_status: SpineStatus;
  content_revision: number;
}

export interface ApproveResponse {
  review: ReviewDetail;
  approval_id: string;
  spine_status: SpineStatus;
  version_status: SpineStatus;
  content_revision: number;
  approved_at: string;
}

export interface PublishResponse {
  publication_id: string;
  spine_id: string;
  version_id: string;
  spine_status: SpineStatus;
  version_status: SpineStatus;
  published_at: string;
  content_revision: number;
}

export interface UserListItem {
  user_id: string;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
}

export interface UserListResponse {
  items: UserListItem[];
}

export interface AdminUser {
  user_id: string;
  email: string;
  name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  custom_role_id?: string | null;
}

export interface AdminUserListResponse {
  items: AdminUser[];
  total: number;
}

export type CustomRoleBase = "CREATOR" | "SME_REVIEWER" | "VIEWER";

export interface RoleCatalogueItem {
  value: UserRole;
  label: string;
  description: string;
  capabilities: string[];
  kind?: "system";
  id?: string | null;
  name?: string | null;
  is_active?: boolean;
  assigned_user_count?: number;
  base_system_role?: string | null;
  permissions?: string[] | null;
}

export interface CustomRoleItem {
  id: string;
  name: string;
  description: string | null;
  base_system_role: CustomRoleBase;
  is_active: boolean;
  permissions: string[];
  assigned_user_count: number;
  kind: "custom";
  created_at: string;
  updated_at: string;
}

export interface RoleCatalogueResponse {
  items: RoleCatalogueItem[];
  custom_roles: CustomRoleItem[];
}

export interface CustomRoleCreateRequest {
  name: string;
  description?: string | null;
  base_system_role: CustomRoleBase;
  permissions: string[];
}

export interface CustomRolePatchRequest {
  name?: string;
  description?: string | null;
  permissions?: string[];
  is_active?: boolean;
}

export interface PermissionCatalogueItem {
  code: string;
  description: string;
  roles: UserRole[];
}

export interface PermissionCatalogueResponse {
  items: PermissionCatalogueItem[];
  note: string;
}

export interface AdminAIUsageJobItem {
  generation_job_id: string;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  status: string;
  model_id?: string | null;
  prompt_version?: string | null;
  course_levels: string[];
  retry_count: number;
  spine_id: string;
  spine_name?: string | null;
  user_id: string;
  user_name?: string | null;
  user_email?: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cache_read_input_tokens: number;
  cache_write_input_tokens: number;
  call_count: number;
}

export interface AdminAIUsageSummary {
  job_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cache_read_input_tokens: number;
  cache_write_input_tokens: number;
  call_count: number;
}

export interface AdminAIUsageListResponse {
  items: AdminAIUsageJobItem[];
  total: number;
  summary: AdminAIUsageSummary;
}

export interface AdminAIUsageCall {
  id: string;
  created_at: string;
  provider: string;
  model_id?: string | null;
  operation?: string | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  metadata: Record<string, unknown>;
}

export interface AdminAIUsageDetailResponse {
  job: AdminAIUsageJobItem;
  calls: AdminAIUsageCall[];
}

export interface SourceResponse {
  id: string;
  spine_id: string;
  source_type: string;
  title: string;
  status: string;
  upload_status?: string | null;
  extraction_status?: string | null;
  created_at: string;
  updated_at?: string;
  [key: string]: unknown;
}

export interface EvidenceResponse {
  id: string;
  source_id: string;
  spine_id: string;
  excerpt: string;
  page_ref?: string | null;
  created_at: string;
  spine_row_id?: string | null;
  content_text?: string | null;
  [key: string]: unknown;
}

export interface GenerationEnqueueResponse {
  generation_id: string;
  status: string;
}

export interface EnrichmentRerunResponse {
  spine_id: string;
  status: string;
  batches: number;
}

export interface SpineImportAcceptedItem {
  row: number;
  spine_id: string;
  name: string;
  generation_id: string;
}

export interface SpineImportSkippedItem {
  row: number;
  name_hint: string;
  missing_fields: string[];
  detail?: string | null;
}

export interface SpineImportSummary {
  total_rows: number;
  accepted: number;
  skipped: number;
}

export interface SpineImportResponse {
  accepted: SpineImportAcceptedItem[];
  skipped: SpineImportSkippedItem[];
  summary: SpineImportSummary;
}

export interface GenerationStatusResponse {
  generation_id: string;
  spine_id: string;
  status: GenerationJobStatus;
  requested_by: string;
  requested_by_name?: string | null;
  progress_percent: number;
  stage: string | null;
  course_levels: string[];
  prompt_version: string | null;
  model_id: string | null;
  version_id: string | null;
  row_count: number | null;
  warnings: unknown[];
  validation: Record<string, unknown> | null;
  error: { code: string | null; message: string | null } | null;
  retry_count: number;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds?: number | null;
  recrawl_standards?: boolean;
  request_id: string | null;
}

export interface ObservabilityLogItem {
  id: string;
  request_id: string;
  occurred_at: string;
  user_id: string | null;
  user_name: string | null;
  user_email: string | null;
  user_role: string | null;
  http_method: string;
  path: string;
  route: string | null;
  status_code: number;
  latency_ms: number;
  error_code: string | null;
  error_message: string | null;
  metadata: Record<string, unknown>;
}

export interface ObservabilityListResponse {
  items: ObservabilityLogItem[];
  total: number;
}

export interface InputGeneratorResult {
  input: Record<string, string>;
  field_descriptions: Record<string, string>;
  notes: string;
  empty_fields: string[];
  ignored_fields: string[];
  metadata: {
    generated_at: string;
    provider: string;
    model_id: string;
  };
}

export const EDITABLE_SPINE_STATUSES: SpineStatus[] = [
  "DRAFT",
  "GENERATED",
  "CHANGES_REQUESTED",
];

export const READ_ONLY_SPINE_STATUSES: SpineStatus[] = [
  "GENERATING",
  "IN_REVIEW",
  "APPROVED",
  "PUBLISHED",
];

// ---------------------------------------------------------------------------
// P3 — authoritative USMO registry (master plan 0a.6–0a.9, 0c.5, 0c.8, 0c.10)
// ---------------------------------------------------------------------------

export type UsmoLifecycleStatus = "ACTIVE" | "DEPRECATED" | "RETIRED";
export type UsmoCognitiveLevel =
  "REMEMBER" | "UNDERSTAND" | "APPLY" | "ANALYZE" | "EVALUATE" | "CREATE";
export type UsmoLifecycleAction = "DEPRECATE" | "RETIRE" | "REINSTATE";

export const USMO_COGNITIVE_LEVELS: UsmoCognitiveLevel[] = [
  "REMEMBER",
  "UNDERSTAND",
  "APPLY",
  "ANALYZE",
  "EVALUATE",
  "CREATE",
];

export interface UsmoRegistryItem {
  id: string;
  usmo_id: string;
  usmo_text: string;
  k12_subject_code: string | null;
  cognitive_level: UsmoCognitiveLevel | null;
  uri: string | null;
  source_name: string;
  source_version: string;
  lifecycle_status: UsmoLifecycleStatus;
  revision: number;
  lifecycle_changed_by: string | null;
  lifecycle_changed_at: string | null;
  imported_by: string;
  imported_at: string;
  updated_at: string;
}

export interface UsmoRegistryListResponse {
  items: UsmoRegistryItem[];
  total: number;
}

export interface UsmoRevisionItem {
  id: string;
  revision: number;
  action: "IMPORTED" | "CORRECTED" | "DEPRECATED" | "RETIRED" | "REINSTATED";
  prior_usmo_text: string | null;
  new_usmo_text: string;
  prior_uri: string | null;
  new_uri: string | null;
  prior_k12_subject_code: string | null;
  new_k12_subject_code: string | null;
  prior_cognitive_level: UsmoCognitiveLevel | null;
  new_cognitive_level: UsmoCognitiveLevel | null;
  prior_lifecycle_status: UsmoLifecycleStatus | null;
  new_lifecycle_status: UsmoLifecycleStatus;
  impact_attestation: string | null;
  lifecycle_attestation: string | null;
  reason: string | null;
  tracking_note: string | null;
  changed_by: string;
  changed_at: string;
}

export interface UsmoReplacementItem {
  id: string;
  source_usmo_registry_id: string;
  replacement_usmo_registry_id: string;
  relationship_note: string | null;
  created_by: string;
  created_at: string;
}

export interface UsmoReplacementLink extends UsmoReplacementItem {
  record: {
    id: string;
    usmo_id: string;
    lifecycle_status: UsmoLifecycleStatus;
  };
}

export interface UsmoRegistryDetail extends UsmoRegistryItem {
  revisions: UsmoRevisionItem[];
  replaced_by: UsmoReplacementLink[];
  replaces: UsmoReplacementLink[];
}

export interface UsmoRegistryImportResponse {
  import_id: string;
  imported: number;
  source_name: string;
  source_version: string;
  file_sha256: string;
}

/** Concepts referencing a registry record, by spine-version status (0c.13 item 1). */
export interface UsmoInternalUsage {
  total: number;
  blocking: number;
  by_version_status: Record<string, number>;
}

export interface UsmoCorrectionRequest {
  usmo_text?: string;
  uri?: string | null;
  k12_subject_code?: string | null;
  cognitive_level?: UsmoCognitiveLevel | null;
  impact_attestation: "NOT_IMPACTING";
  reason: string;
  tracking_note: string;
}

export interface UsmoCorrectionResponse extends UsmoRegistryItem {
  internal_usage: UsmoInternalUsage;
}

export interface UsmoLifecycleRequest {
  action: UsmoLifecycleAction;
  lifecycle_attestation: "IN_USE_DEPRECATION" | "NO_EXTERNAL_USES" | null;
  reason: string;
  tracking_note: string;
  replacement_ids: string[];
}

export interface UsmoLifecycleResponse {
  record: UsmoRegistryItem;
  replacements_created: UsmoReplacementItem[];
  internal_usage: UsmoInternalUsage;
}

export interface K12SubjectItem {
  code: string;
  name: string;
}

export interface K12SubjectListResponse {
  items: K12SubjectItem[];
  total: number;
}

// ---------------------------------------------------------------------------
// P3 — version concepts and findings (master plan E4, E5, 0c.3, 0c.4)
// ---------------------------------------------------------------------------

export type ConceptResolutionStatus = "UNRESOLVED" | "PROVISIONAL" | "RESOLVED";
export type ConceptReviewStatus = "PROPOSED" | "APPROVED" | "REJECTED";
export type FindingSeverity = "WARNING" | "SME_REVIEW" | "INFO";

export interface ConceptFinding {
  code: string;
  severity: FindingSeverity;
  message: string;
  rule_version: string | null;
  rule_id: string | null;
  source: "WRITING_RULES" | "DUPLICATE" | "LIFECYCLE" | "ALIGNMENT";
  field:
    | "proposed_text"
    | "cognitive_level"
    | "cognitive_verb"
    | "usmo_registry_id"
    | "catalog_item_id";
  span: { start: number; end: number } | null;
  details: Record<string, unknown>;
}

export interface WritingRulesVersion {
  rule_version: string;
  version: number;
  sha256: string;
}

export interface ConceptMemberItem {
  spine_row_id: string;
  course_id_national: string | null;
  national_skill_statement: string | null;
  course_level: string | null;
  row_order: number;
}

export interface ConceptRegistrySummary {
  id: string;
  usmo_id: string;
  usmo_text: string;
  k12_subject_code: string | null;
  cognitive_level: UsmoCognitiveLevel | null;
  uri: string | null;
  lifecycle_status: UsmoLifecycleStatus;
  revision: number;
  replacement_ids: string[];
}

/** Registry values win for a RESOLVED concept; otherwise the proposal (E4). */
export interface ConceptEffectiveValues {
  usmo_id: string | null;
  text: string;
  text_source: "REGISTRY" | "PROPOSAL";
  k12_subject_code: string | null;
  k12_subject_source: "REGISTRY" | "PROPOSAL" | null;
  cognitive_level: UsmoCognitiveLevel | null;
  cognitive_level_source: "REGISTRY" | "PROPOSAL" | null;
}

export interface VersionConcept {
  id: string;
  spine_version_id: string;
  resolution_status: ConceptResolutionStatus;
  review_status: ConceptReviewStatus;
  origin: "AI" | "MANUAL" | "LEGACY_BACKFILL" | "CLONED";
  proposed_text: string;
  k12_subject_code: string | null;
  cognitive_level: UsmoCognitiveLevel | null;
  cognitive_verb: string | null;
  usmo_registry_id: string | null;
  usmo: ConceptRegistrySummary | null;
  effective: ConceptEffectiveValues;
  members: ConceptMemberItem[];
  lineage_concept_id: string | null;
  introduced_in_version_id: string | null;
  crosswalk_job_id: string | null;
  model_id: string | null;
  prompt_version: string | null;
  rationale: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  sort_order: number;
  created_at: string;
  updated_at: string;
  findings: ConceptFinding[];
  writing_rules_version: WritingRulesVersion;
}

export interface ConceptListResponse {
  items: VersionConcept[];
  total: number;
  content_revision: number;
  writing_rules_version: WritingRulesVersion;
}

/** P7 Stage-2 USMO normalize job (proposal only until SME review). */
export type CrosswalkJobStatus =
  "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
export type CrosswalkJobType = "USMO_NORMALIZE" | "STANDARDS_CROSSWALK";

export interface CrosswalkCatalogOption {
  catalog_id: string;
  code: string;
  name: string;
  catalog_key: string | null;
  catalog_type: string;
  version_id: string | null;
  version_label: string | null;
  version_status: string | null;
}

export interface CrosswalkJobEnqueueResponse {
  job_id: string;
  status: CrosswalkJobStatus;
}

export interface CrosswalkJobStatusResponse {
  job_id: string;
  spine_id: string;
  spine_version_id: string;
  job_type: CrosswalkJobType;
  status: CrosswalkJobStatus;
  progress_percent: number;
  stage: string | null;
  model_id: string | null;
  prompt_name: string | null;
  prompt_version: string | null;
  prompt_sha256: string | null;
  writing_rules_version: string | null;
  error_message: string | null;
  error_code: string | null;
  retry_count: number;
  metadata_json: Record<string, unknown> | null;
  requested_by: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ConceptMutationResponse {
  concept: VersionConcept;
  content_revision: number;
}

export interface ConceptDeleteResponse {
  deleted: string;
  content_revision: number;
}

/** PATCH semantics: omitted fields are unchanged; null clears a field or the registry link. */
export interface ConceptWriteRequest {
  expected_revision: number;
  proposed_text?: string;
  k12_subject_code?: string | null;
  cognitive_level?: UsmoCognitiveLevel | null;
  cognitive_verb?: string | null;
  usmo_registry_id?: string | null;
  resolution_status?: ConceptResolutionStatus | null;
  member_row_ids?: string[];
  sort_order?: number | null;
  rationale?: string | null;
}

// ---------------------------------------------------------------------------
// P4 — concept alignments and SME review (master plan E6, 0c.15)
// ---------------------------------------------------------------------------

export type AlignmentType = "STANDARD" | "CREDENTIAL_OBJECTIVE" | "OTHER";
export const ALIGNMENT_TYPES: AlignmentType[] = [
  "STANDARD",
  "CREDENTIAL_OBJECTIVE",
  "OTHER",
];

export interface CatalogSummary {
  id: string;
  code: string;
  name: string;
  catalog_type:
    "STANDARD" | "CERTIFICATION" | "CREDENTIAL" | "FRAMEWORK" | "OTHER";
  authority_name: string;
  jurisdiction_code: string | null;
  credential_name: string | null;
}

export interface CatalogVersionSummary {
  id: string;
  version_label: string;
  status:
    "DRAFT" | "READY" | "ACTIVE" | "SUPERSEDED" | "WITHDRAWN" | "DISCARDED";
}

export interface CatalogItemSummary {
  id: string;
  external_id: string;
  text: string;
  uri: string | null;
  item_type: string | null;
  parent_item_id: string | null;
  parent_external_id: string | null;
  is_alignable: boolean;
}

export interface ConceptAlignment {
  id: string;
  version_concept_id: string;
  alignment_type: AlignmentType;
  review_status: ConceptReviewStatus;
  origin: VersionConcept["origin"];
  confidence: "HIGH" | "MEDIUM" | "LOW" | null;
  rationale: string | null;
  evidence_id: string | null;
  crosswalk_job_id: string | null;
  model_id: string | null;
  prompt_version: string | null;
  lineage_alignment_id: string | null;
  introduced_in_version_id: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
  item: CatalogItemSummary;
  catalog: CatalogSummary;
  catalog_version: CatalogVersionSummary;
  findings: ConceptFinding[];
}

export interface AlignmentListResponse {
  items: ConceptAlignment[];
  total: number;
  content_revision: number;
}

export interface AlignmentMutationResponse {
  alignment: ConceptAlignment;
  content_revision: number;
}

export interface AlignmentBulkResponse {
  items: ConceptAlignment[];
  content_revision: number;
}

export interface AlignmentCandidate {
  item: CatalogItemSummary;
  catalog: CatalogSummary;
  catalog_version: CatalogVersionSummary;
}

export interface AlignmentCandidateListResponse {
  items: AlignmentCandidate[];
  total: number;
}

export interface AlignmentCreateRequest {
  expected_revision: number;
  catalog_item_id: string;
  alignment_type: AlignmentType;
  rationale?: string | null;
  evidence_id?: string | null;
}

// ---------------------------------------------------------------------------
// P5 — version clone (plan 0c.16, decision P5-D1)
// ---------------------------------------------------------------------------

/**
 * The clone is GENERATED: ready for the existing review workflow, NOT approved.
 * Every cloned concept and alignment is PROPOSED with no reviewer.
 */
export interface VersionCloneResponse {
  version: SpineVersionResponse;
  source_version_id: string;
  source_version_number: number;
  copied: {
    rows: number;
    concepts: number;
    members: number;
    alignments: number;
  };
  source_review: Record<
    "concepts" | "alignments",
    Record<ConceptReviewStatus, number>
  >;
  non_active_usmo_links: Array<{
    concept_id: string;
    usmo_id: string;
    lifecycle_status: UsmoLifecycleStatus;
  }>;
  non_active_catalog_versions: Array<{
    alignment_id: string;
    external_id: string;
    status: string;
  }>;
}

// P6 — CRE readiness (plan 0c.17)
export interface CreCondition {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export type CatalogType =
  "STANDARD" | "CERTIFICATION" | "CREDENTIAL" | "FRAMEWORK" | "OTHER";
export type CatalogStatus = "ACTIVE" | "RETIRED";
export type CatalogVersionStatus =
  "DRAFT" | "READY" | "ACTIVE" | "SUPERSEDED" | "WITHDRAWN" | "DISCARDED";
export type CatalogImportFormat = "CSV" | "XLSX" | "JSON";

export interface CatalogRecord {
  id: string;
  code: string;
  name: string;
  catalog_type: CatalogType;
  authority_name: string;
  jurisdiction_code: string | null;
  credential_name: string | null;
  credential_code: string | null;
  catalog_key: string | null;
  description: string | null;
  homepage_uri: string | null;
  status: CatalogStatus;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface CatalogListResponse {
  items: CatalogRecord[];
  total: number;
}

export interface CatalogVersionRecord {
  id: string;
  catalog_id: string;
  version_label: string;
  version_seq: number;
  status: CatalogVersionStatus;
  source_title: string;
  source_uri: string | null;
  item_count: number | null;
  content_sha256: string | null;
  activated_at: string | null;
  withdrawn_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface CatalogVersionListResponse {
  items: CatalogVersionRecord[];
  total: number;
}

export interface CatalogItemRecord {
  id: string;
  catalog_version_id: string;
  external_id: string;
  text: string;
  uri: string | null;
  item_type: string | null;
  parent_external_id: string | null;
  sort_order: number;
  is_alignable: boolean;
}

export interface CatalogItemListResponse {
  items: CatalogItemRecord[];
  total: number;
}

export interface CatalogArtifactCreateResponse {
  artifact: {
    id: string;
    content_sha256: string | null;
    upload_status: string;
  };
  upload: {
    upload_url: string;
    method: string;
    headers: Record<string, string>;
    expires_in: number;
    max_bytes: number;
  };
}

export interface CatalogImportIssue {
  id: string;
  severity: string;
  code: string;
  external_id: string | null;
  message: string;
}

export interface CatalogImportIssueListResponse {
  items: CatalogImportIssue[];
  total: number;
}

export interface CatalogImportJob {
  id: string;
  catalog_version_id: string;
  status: string;
  artifact_sha256: string;
  record_count: number;
  error_count: number;
  warning_count: number;
  error_message: string | null;
}

export interface CreReadinessResponse {
  eligible: boolean;
  version_id: string;
  version_number: number;
  version_status: SpineStatus;
  profile_id: string;
  profile_version: number;
  blocking: CreCondition[];
  warnings: CreCondition[];
  counts: Record<string, number>;
}
