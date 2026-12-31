# Phase E: object storage and presigned access (plan)

Status: planning only. No S3 bucket, object, IAM role or presigned URL exists in this repository, and
none was created. Nothing here is deployed (the brief's rule: no AWS resources without approval).

## Current state

- Exports (national CSV and XLSX, CRE workbook) are returned inline in the HTTP response, with a
  SHA-256 header. Nothing is stored.
- The reference app has no S3 code. Its best-effort S3 persistence and presigned URL were not
  ported (see DECISIONS-LOG.md, Phase E slice 4).
- Crawler and generation work is stored in PostgreSQL (`crawl_results`, `tenant_library_sources`).
  No binary objects are stored anywhere.

## Target design (for review, not yet built)

1. **Key layout.** `tenants/{tenant_id}/exports/{spine_id}/{version_id}/{content_sha256}.{ext}`.
   Every key starts with the tenant id, so one tenant's keys are never a prefix of another's.
2. **Bucket.** Private. Block Public Access on. Default encryption with a customer-managed KMS key
   (key ARN to be supplied). Versioning on. Access only through the API role and the worker role.
3. **Writes.** Only the worker writes exports, and only after the API has checked the caller's
   permission. Each object's metadata row (tenant, spine, version, sha256, size, created_by) goes
   in PostgreSQL, under RLS and composite foreign keys, like the other tenant tables.
4. **Reads.** The API checks the caller first. It then returns a presigned GET URL with a short
   lifetime (proposed 5 minutes), and never a bucket name or a long-lived credential.
5. **Credentials.** IAM task roles only. No access keys in code, images or config (INV-7).
6. **Legacy keys.** Existing reference objects are not moved, renamed or deleted. Any migration of
   tenant-prefix layout is a separate, reviewed cutover step (Phases.md, Phase E).
7. **Retention and deletion.** Not decided. Proposed: exports regenerate from approved rows, so
   stored copies are a cache with a retention period to be agreed.

## Open questions

- Should exports be stored at all, or regenerated on each request from approved rows?
- KMS key ownership, bucket name and retention period.
- Presigned URL lifetime.

## Exit evidence (when built)

Tenant-prefix tests (one tenant cannot list or fetch another's keys), presign-after-authorisation
tests (a denied caller gets no URL), and a check that no credential appears in the repository.
