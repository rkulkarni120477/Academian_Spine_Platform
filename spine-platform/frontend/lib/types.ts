/** Response shapes from backend/app/api/routes/*.py. Keep in sync with the Pydantic models. */

export type Role = "CREATOR" | "SME_REVIEWER" | "ADMIN" | "VIEWER";

export type VersionStatus =
  | "DRAFT"
  | "GENERATING"
  | "GENERATED"
  | "IN_REVIEW"
  | "CHANGES_REQUESTED"
  | "APPROVED"
  | "PUBLISHED";

export interface MeResponse {
  user_id: string;
  email: string;
  name: string;
  role: Role;
  /** Every tenant role held in the current tenant, highest first. SUPER_ADMIN for a super administrator. */
  roles?: string[];
  is_platform_admin?: boolean;
  is_active: boolean;
}

export interface LocalTenant {
  id: string;
  slug: string;
  name: string;
  role: Role;
}

export interface LocalLoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  tenants: LocalTenant[];
}

export interface TenantDirectoryItem {
  slug: string;
  name: string;
}

export interface TenantDirectoryResponse {
  tenants: TenantDirectoryItem[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
}

export interface SpineOut {
  id: string;
  title: string;
  created_by: string;
}

/** Row of GET /spines. Only this list endpoint carries latest_status. */
export interface SpineListItem extends SpineOut {
  latest_status: VersionStatus | null;
}

export interface VersionOut {
  id: string;
  spine_id: string;
  version_number: number;
  status: VersionStatus;
  parent_version_id: string | null;
}

export interface RowOut {
  id: string;
  position: number;
  content_revision: number;
  fields: Record<string, string>;
}

export interface ValidationOut {
  row_count: number;
  total_hours: number;
  simulation_lab_count: number;
  passed: boolean;
  warnings: string[];
}

export interface AuditOut {
  action: string;
  actor: string;
  detail: string;
  created_at: string;
}

export interface SourceOut {
  id: string;
  title: string;
  source_type: string;
  source_url: string | null;
  content_sha256: string;
  created_by: string;
}

export interface DirectoryUser {
  id: string;
  name: string;
  email: string;
  role: Role;
  is_active: boolean;
}

export interface ReviewQueueItem {
  version_id: string;
  spine_id: string;
  spine_title: string;
  version_number: number;
  status: VersionStatus;
  assigned_sme_id: string | null;
  submitted_at: string | null;
}

export type GenerationJobStatus = "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";

export interface GenerationJob {
  id: string;
  spine_id: string;
  library_source_id: string;
  status: GenerationJobStatus;
  result_version_id: string | null;
  error_code: string | null;
}
