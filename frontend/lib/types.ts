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
  tenant_id: string;
  tenant_slug: string;
  role: Role;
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
