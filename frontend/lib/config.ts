/**
 * Public browser configuration. Only NEXT_PUBLIC_* values are allowed here, and they
 * must never hold secrets. AWS credentials never belong in the frontend.
 */
const rawBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export const API_BASE_URL = rawBase.replace(/\/+$/, "");
export const API_PREFIX = "/api/v1";
export const DEFAULT_TENANT_SLUG = process.env.NEXT_PUBLIC_TENANT_SLUG ?? "";
