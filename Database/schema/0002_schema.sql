--
-- PostgreSQL database dump
--

\restrict mYWRRSVeICGkbXASickcpf0gmtIP28pnqLynxNP47bo7bI8zF9x9bphk4nccMWN

-- Dumped from database version 19.0
-- Dumped by pg_dump version 19.0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: alignment_confidence; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.alignment_confidence AS ENUM (
    'HIGH',
    'MEDIUM',
    'LOW'
);


--
-- Name: alignment_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.alignment_type AS ENUM (
    'STANDARD',
    'CREDENTIAL_OBJECTIVE',
    'OTHER'
);


--
-- Name: approval_decision; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.approval_decision AS ENUM (
    'APPROVED',
    'REJECTED',
    'CHANGES_REQUESTED'
);


--
-- Name: catalog_artifact_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_artifact_status AS ENUM (
    'PENDING_UPLOAD',
    'UPLOADED',
    'FAILED'
);


--
-- Name: catalog_import_format; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_import_format AS ENUM (
    'CSV',
    'XLSX',
    'JSON'
);


--
-- Name: catalog_import_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_import_status AS ENUM (
    'PENDING',
    'VALIDATING',
    'VALIDATED',
    'VALIDATION_FAILED',
    'COMMITTED',
    'CANCELLED',
    'FAILED'
);


--
-- Name: catalog_issue_severity; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_issue_severity AS ENUM (
    'ERROR',
    'WARNING',
    'INFO'
);


--
-- Name: catalog_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_status AS ENUM (
    'ACTIVE',
    'RETIRED'
);


--
-- Name: catalog_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_type AS ENUM (
    'STANDARD',
    'CERTIFICATION',
    'CREDENTIAL',
    'FRAMEWORK',
    'OTHER'
);


--
-- Name: catalog_version_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.catalog_version_status AS ENUM (
    'DRAFT',
    'READY',
    'ACTIVE',
    'SUPERSEDED',
    'WITHDRAWN',
    'DISCARDED'
);


--
-- Name: concept_origin; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.concept_origin AS ENUM (
    'AI',
    'MANUAL',
    'LEGACY_BACKFILL',
    'CLONED'
);


--
-- Name: concept_resolution_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.concept_resolution_status AS ENUM (
    'UNRESOLVED',
    'PROVISIONAL',
    'RESOLVED'
);


--
-- Name: concept_review_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.concept_review_status AS ENUM (
    'PROPOSED',
    'APPROVED',
    'REJECTED'
);


--
-- Name: crosswalk_job_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.crosswalk_job_status AS ENUM (
    'PENDING',
    'PROCESSING',
    'COMPLETED',
    'FAILED'
);


--
-- Name: crosswalk_job_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.crosswalk_job_type AS ENUM (
    'USMO_NORMALIZE',
    'STANDARDS_CROSSWALK'
);


--
-- Name: generation_job_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.generation_job_status AS ENUM (
    'PENDING',
    'PROCESSING',
    'COMPLETED',
    'FAILED'
);


--
-- Name: library_crawl_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.library_crawl_status AS ENUM (
    'DRAFT',
    'PENDING',
    'QUEUED',
    'CRAWLING',
    'COMPLETED',
    'PARTIALLY_COMPLETED',
    'FAILED'
);


--
-- Name: library_source_category; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.library_source_category AS ENUM (
    'STATE_STANDARD',
    'ADVANCE_CTE',
    'CERTIFICATE'
);


--
-- Name: publication_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.publication_status AS ENUM (
    'ACTIVE',
    'SUPERSEDED',
    'WITHDRAWN'
);


--
-- Name: review_comment_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.review_comment_status AS ENUM (
    'PASSED',
    'NEEDS_CHANGES'
);


--
-- Name: review_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.review_status AS ENUM (
    'PENDING',
    'IN_PROGRESS',
    'SUBMITTED',
    'COMPLETED',
    'CANCELLED'
);


--
-- Name: review_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.review_type AS ENUM (
    'CREATOR',
    'SME'
);


--
-- Name: source_extraction_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.source_extraction_status AS ENUM (
    'NOT_APPLICABLE',
    'PENDING',
    'EXTRACTED',
    'FAILED',
    'UNSUPPORTED'
);


--
-- Name: source_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.source_type AS ENUM (
    'PDF',
    'URL',
    'TEXT'
);


--
-- Name: source_upload_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.source_upload_status AS ENUM (
    'NOT_APPLICABLE',
    'PENDING_UPLOAD',
    'UPLOADED',
    'FAILED'
);


--
-- Name: spine_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.spine_status AS ENUM (
    'DRAFT',
    'GENERATING',
    'GENERATED',
    'IN_REVIEW',
    'CHANGES_REQUESTED',
    'APPROVED',
    'PUBLISHED'
);


--
-- Name: user_role; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.user_role AS ENUM (
    'CREATOR',
    'SME_REVIEWER',
    'ADMIN',
    'VIEWER'
);


--
-- Name: usmo_cognitive_level; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.usmo_cognitive_level AS ENUM (
    'REMEMBER',
    'UNDERSTAND',
    'APPLY',
    'ANALYZE',
    'EVALUATE',
    'CREATE'
);


--
-- Name: usmo_impact_attestation; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.usmo_impact_attestation AS ENUM (
    'NOT_IMPACTING'
);


--
-- Name: usmo_lifecycle_attestation; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.usmo_lifecycle_attestation AS ENUM (
    'IN_USE_DEPRECATION',
    'NO_EXTERNAL_USES'
);


--
-- Name: usmo_lifecycle_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.usmo_lifecycle_status AS ENUM (
    'ACTIVE',
    'DEPRECATED',
    'RETIRED'
);


--
-- Name: usmo_revision_action; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.usmo_revision_action AS ENUM (
    'IMPORTED',
    'CORRECTED',
    'DEPRECATED',
    'RETIRED',
    'REINSTATED'
);


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: ai_usage; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_usage (
    generation_job_id uuid,
    user_id uuid,
    spine_id uuid,
    provider character varying(64) DEFAULT 'bedrock'::character varying NOT NULL,
    model_id character varying(255),
    operation character varying(128),
    prompt_tokens integer,
    completion_tokens integer,
    total_tokens integer,
    estimated_cost numeric(12,6),
    metadata_json jsonb,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    crosswalk_job_id uuid
);


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: api_request_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.api_request_logs (
    correlation_id character varying(64) NOT NULL,
    method character varying(10) NOT NULL,
    route_template character varying(255),
    path text NOT NULL,
    status_code smallint NOT NULL,
    duration_ms integer NOT NULL,
    user_id uuid,
    error_type character varying(255),
    error_message text,
    metadata_json jsonb,
    payload_json jsonb,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: approvals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.approvals (
    spine_id uuid NOT NULL,
    version_id uuid NOT NULL,
    approved_by uuid NOT NULL,
    decision public.approval_decision NOT NULL,
    notes text,
    approved_at timestamp with time zone DEFAULT now() NOT NULL,
    id uuid NOT NULL
);


--
-- Name: audit_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_events (
    actor_id uuid,
    action character varying(128) NOT NULL,
    entity_type character varying(128) NOT NULL,
    entity_id character varying(64) NOT NULL,
    spine_id uuid,
    version_id uuid,
    request_id character varying(64),
    details jsonb,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: auth_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_sessions (
    user_id uuid NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: catalog_import_issues; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_import_issues (
    id uuid NOT NULL,
    import_job_id uuid NOT NULL,
    seq integer NOT NULL,
    severity public.catalog_issue_severity NOT NULL,
    code character varying(64) NOT NULL,
    record_ref character varying(64),
    field character varying(64),
    external_id character varying(255),
    message text NOT NULL,
    details jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_catalog_import_issues_seq_non_negative CHECK ((seq >= 0))
);


--
-- Name: catalog_import_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_import_jobs (
    id uuid NOT NULL,
    catalog_id uuid NOT NULL,
    catalog_version_id uuid NOT NULL,
    source_artifact_id uuid NOT NULL,
    format public.catalog_import_format NOT NULL,
    sheet_name character varying(255),
    column_mapping jsonb DEFAULT '{}'::jsonb NOT NULL,
    parser_version character varying(32) NOT NULL,
    artifact_sha256 character varying(64) NOT NULL,
    status public.catalog_import_status DEFAULT 'PENDING'::public.catalog_import_status NOT NULL,
    record_count integer DEFAULT 0 NOT NULL,
    valid_record_count integer DEFAULT 0 NOT NULL,
    error_count integer DEFAULT 0 NOT NULL,
    warning_count integer DEFAULT 0 NOT NULL,
    content_sha256 character varying(64),
    report_json jsonb,
    warnings_acknowledged_by uuid,
    warnings_acknowledged_at timestamp with time zone,
    requested_by uuid NOT NULL,
    committed_by uuid,
    committed_at timestamp with time zone,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    error_message text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_catalog_import_jobs_ack_pair CHECK (((warnings_acknowledged_by IS NULL) = (warnings_acknowledged_at IS NULL))),
    CONSTRAINT ck_catalog_import_jobs_artifact_sha256_format CHECK (((artifact_sha256)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT ck_catalog_import_jobs_committed_fields CHECK (((status <> 'COMMITTED'::public.catalog_import_status) OR ((committed_by IS NOT NULL) AND (committed_at IS NOT NULL) AND (content_sha256 IS NOT NULL)))),
    CONSTRAINT ck_catalog_import_jobs_committed_no_errors CHECK (((status <> 'COMMITTED'::public.catalog_import_status) OR (error_count = 0))),
    CONSTRAINT ck_catalog_import_jobs_content_sha256_format CHECK (((content_sha256 IS NULL) OR ((content_sha256)::text ~ '^[0-9a-f]{64}$'::text))),
    CONSTRAINT ck_catalog_import_jobs_counts_non_negative CHECK (((record_count >= 0) AND (valid_record_count >= 0) AND (error_count >= 0) AND (warning_count >= 0)))
);


--
-- Name: catalog_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_items (
    id uuid NOT NULL,
    catalog_id uuid NOT NULL,
    catalog_version_id uuid NOT NULL,
    import_job_id uuid NOT NULL,
    external_id character varying(255) NOT NULL,
    source_external_id character varying(255) NOT NULL,
    text text NOT NULL,
    uri character varying(2048),
    item_type character varying(64),
    parent_item_id uuid,
    parent_external_id character varying(255),
    sort_order integer NOT NULL,
    is_alignable boolean DEFAULT true NOT NULL,
    source_record_ref character varying(64) NOT NULL,
    source_record_sha256 character varying(64) NOT NULL,
    transformations jsonb,
    metadata_json jsonb,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english'::regconfig, text)) STORED,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_catalog_items_external_id_not_blank CHECK ((btrim((external_id)::text) <> ''::text)),
    CONSTRAINT ck_catalog_items_not_own_parent CHECK (((parent_item_id IS NULL) OR (parent_item_id <> id))),
    CONSTRAINT ck_catalog_items_source_record_sha256_format CHECK (((source_record_sha256)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT ck_catalog_items_text_not_blank CHECK ((btrim(text) <> ''::text)),
    CONSTRAINT ck_catalog_items_uri_http_https CHECK (((uri IS NULL) OR ((uri)::text ~* '^https?://'::text)))
);


--
-- Name: catalog_source_artifacts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_source_artifacts (
    id uuid NOT NULL,
    catalog_id uuid NOT NULL,
    original_filename character varying(512) NOT NULL,
    content_type character varying(255) NOT NULL,
    declared_format public.catalog_import_format NOT NULL,
    size_bytes bigint,
    content_sha256 character varying(64),
    s3_key character varying(1024) NOT NULL,
    upload_status public.catalog_artifact_status DEFAULT 'PENDING_UPLOAD'::public.catalog_artifact_status NOT NULL,
    declared_source_uri character varying(2048),
    declared_retrieved_on date,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_catalog_source_artifacts_sha256_format CHECK (((content_sha256 IS NULL) OR ((content_sha256)::text ~ '^[0-9a-f]{64}$'::text))),
    CONSTRAINT ck_catalog_source_artifacts_size_bytes CHECK (((size_bytes IS NULL) OR (size_bytes >= 0))),
    CONSTRAINT ck_catalog_source_artifacts_uploaded_has_hash CHECK (((upload_status <> 'UPLOADED'::public.catalog_artifact_status) OR ((content_sha256 IS NOT NULL) AND (size_bytes IS NOT NULL))))
);


--
-- Name: catalog_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_versions (
    id uuid NOT NULL,
    catalog_id uuid NOT NULL,
    version_label character varying(64) NOT NULL,
    version_seq integer NOT NULL,
    status public.catalog_version_status DEFAULT 'DRAFT'::public.catalog_version_status NOT NULL,
    source_title text NOT NULL,
    source_uri character varying(2048),
    source_published_on date,
    effective_from date,
    effective_to date,
    license_note text,
    committed_import_job_id uuid,
    item_count integer,
    content_sha256 character varying(64),
    activated_by uuid,
    activated_at timestamp with time zone,
    superseded_by_version_id uuid,
    superseded_at timestamp with time zone,
    withdrawn_by uuid,
    withdrawn_at timestamp with time zone,
    withdrawn_reason text,
    metadata_json jsonb,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_catalog_versions_activated_at CHECK (((status <> ALL (ARRAY['ACTIVE'::public.catalog_version_status, 'SUPERSEDED'::public.catalog_version_status])) OR (activated_at IS NOT NULL))),
    CONSTRAINT ck_catalog_versions_committed_requires_job CHECK (((status <> ALL (ARRAY['READY'::public.catalog_version_status, 'ACTIVE'::public.catalog_version_status, 'SUPERSEDED'::public.catalog_version_status, 'WITHDRAWN'::public.catalog_version_status])) OR (committed_import_job_id IS NOT NULL))),
    CONSTRAINT ck_catalog_versions_content_sha256_format CHECK (((content_sha256 IS NULL) OR ((content_sha256)::text ~ '^[0-9a-f]{64}$'::text))),
    CONSTRAINT ck_catalog_versions_effective_range CHECK (((effective_from IS NULL) OR (effective_to IS NULL) OR (effective_to >= effective_from))),
    CONSTRAINT ck_catalog_versions_item_count CHECK (((item_count IS NULL) OR (item_count >= 0))),
    CONSTRAINT ck_catalog_versions_label_not_blank CHECK ((btrim((version_label)::text) <> ''::text)),
    CONSTRAINT ck_catalog_versions_not_superseded_by_self CHECK (((superseded_by_version_id IS NULL) OR (superseded_by_version_id <> id))),
    CONSTRAINT ck_catalog_versions_seq_positive CHECK ((version_seq > 0)),
    CONSTRAINT ck_catalog_versions_source_title_not_blank CHECK ((btrim(source_title) <> ''::text)),
    CONSTRAINT ck_catalog_versions_superseded_at CHECK (((status <> 'SUPERSEDED'::public.catalog_version_status) OR (superseded_at IS NOT NULL))),
    CONSTRAINT ck_catalog_versions_withdrawn_at CHECK (((status <> 'WITHDRAWN'::public.catalog_version_status) OR (withdrawn_at IS NOT NULL)))
);


--
-- Name: catalogs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalogs (
    id uuid NOT NULL,
    code character varying(64) NOT NULL,
    name character varying(500) NOT NULL,
    catalog_type public.catalog_type NOT NULL,
    authority_name character varying(500) NOT NULL,
    jurisdiction_code character varying(2),
    credential_name character varying(500),
    credential_code character varying(128),
    catalog_key character varying(64),
    description text,
    homepage_uri character varying(2048),
    status public.catalog_status DEFAULT 'ACTIVE'::public.catalog_status NOT NULL,
    metadata_json jsonb,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_catalogs_authority_name_not_blank CHECK ((btrim((authority_name)::text) <> ''::text)),
    CONSTRAINT ck_catalogs_catalog_key_format CHECK (((catalog_key IS NULL) OR ((catalog_key)::text ~ '^[A-Z][A-Z0-9_]*$'::text))),
    CONSTRAINT ck_catalogs_code_format CHECK (((code)::text ~ '^[A-Z][A-Z0-9_]*$'::text)),
    CONSTRAINT ck_catalogs_jurisdiction_code_format CHECK (((jurisdiction_code IS NULL) OR ((jurisdiction_code)::text ~ '^[A-Z]{2}$'::text))),
    CONSTRAINT ck_catalogs_name_not_blank CHECK ((btrim((name)::text) <> ''::text))
);


--
-- Name: concept_alignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.concept_alignments (
    id uuid NOT NULL,
    version_concept_id uuid NOT NULL,
    catalog_item_id uuid NOT NULL,
    alignment_type public.alignment_type NOT NULL,
    review_status public.concept_review_status DEFAULT 'PROPOSED'::public.concept_review_status NOT NULL,
    origin public.concept_origin NOT NULL,
    confidence public.alignment_confidence,
    rationale text,
    evidence_id uuid,
    crosswalk_job_id uuid,
    model_id character varying(255),
    prompt_version character varying(64),
    lineage_alignment_id uuid,
    introduced_in_version_id uuid,
    reviewed_by uuid,
    reviewed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_concept_alignments_not_own_lineage CHECK (((lineage_alignment_id IS NULL) OR (lineage_alignment_id <> id))),
    CONSTRAINT ck_concept_alignments_review_pair CHECK (((reviewed_by IS NULL) = (reviewed_at IS NULL)))
);


--
-- Name: concept_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.concept_members (
    id uuid NOT NULL,
    version_concept_id uuid NOT NULL,
    spine_row_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: cre_exports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cre_exports (
    id uuid NOT NULL,
    spine_id uuid NOT NULL,
    spine_version_id uuid NOT NULL,
    profile_id character varying(64) NOT NULL,
    profile_version integer NOT NULL,
    template_sha256 character varying(64) NOT NULL,
    catalog_snapshot jsonb NOT NULL,
    usmo_snapshot jsonb NOT NULL,
    readiness_summary jsonb NOT NULL,
    row_count integer NOT NULL,
    output_sha256 character varying(64) NOT NULL,
    content_sha256 character varying(64) NOT NULL,
    s3_key character varying(1024),
    filename character varying(255) NOT NULL,
    exported_by uuid NOT NULL,
    exported_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_cre_exports_content_sha256_format CHECK (((content_sha256)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT ck_cre_exports_output_sha256_format CHECK (((output_sha256)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT ck_cre_exports_profile_version_positive CHECK ((profile_version >= 1)),
    CONSTRAINT ck_cre_exports_row_count_positive CHECK ((row_count >= 1)),
    CONSTRAINT ck_cre_exports_template_sha256_format CHECK (((template_sha256)::text ~ '^[0-9a-f]{64}$'::text))
);


--
-- Name: crosswalk_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.crosswalk_jobs (
    id uuid NOT NULL,
    spine_id uuid NOT NULL,
    spine_version_id uuid NOT NULL,
    job_type public.crosswalk_job_type NOT NULL,
    status public.crosswalk_job_status DEFAULT 'PENDING'::public.crosswalk_job_status NOT NULL,
    params_json jsonb,
    progress_percent integer DEFAULT 0 NOT NULL,
    stage character varying(128),
    model_id character varying(255),
    prompt_name character varying(128),
    prompt_version character varying(64),
    prompt_sha256 character varying(64),
    writing_rules_version character varying(64),
    error_message text,
    retry_count integer DEFAULT 0 NOT NULL,
    metadata_json jsonb,
    requested_by uuid NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_crosswalk_jobs_progress CHECK (((progress_percent >= 0) AND (progress_percent <= 100))),
    CONSTRAINT ck_crosswalk_jobs_retry_count CHECK ((retry_count >= 0))
);


--
-- Name: custom_role_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_role_assignments (
    user_id uuid NOT NULL,
    custom_role_id uuid NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: custom_role_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_role_permissions (
    custom_role_id uuid NOT NULL,
    permission_code character varying(128) NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_custom_role_permissions_code_not_admin_prefix CHECK (((permission_code)::text !~~ 'admin.%'::text))
);


--
-- Name: custom_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_roles (
    name character varying(255) NOT NULL,
    description text,
    base_system_role public.user_role NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_by uuid,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_custom_roles_base_not_admin CHECK ((base_system_role = ANY (ARRAY['CREATOR'::public.user_role, 'SME_REVIEWER'::public.user_role, 'VIEWER'::public.user_role]))),
    CONSTRAINT ck_custom_roles_name_not_system CHECK ((lower((name)::text) <> ALL (ARRAY['creator'::text, 'sme_reviewer'::text, 'admin'::text, 'viewer'::text])))
);


--
-- Name: evidence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.evidence (
    spine_id uuid NOT NULL,
    spine_version_id uuid,
    source_id uuid NOT NULL,
    spine_row_id uuid,
    content_text text,
    excerpt text,
    page_ref character varying(255),
    location_ref character varying(512),
    metadata_json jsonb,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at timestamp with time zone
);


--
-- Name: generation_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.generation_jobs (
    spine_id uuid NOT NULL,
    version_id uuid,
    status public.generation_job_status DEFAULT 'PENDING'::public.generation_job_status NOT NULL,
    requested_by uuid NOT NULL,
    progress_percent integer DEFAULT 0 NOT NULL,
    stage character varying(128),
    model_id character varying(255),
    prompt_version character varying(64),
    course_levels jsonb DEFAULT '[]'::jsonb NOT NULL,
    level_progress jsonb,
    error_message text,
    retry_count integer DEFAULT 0 NOT NULL,
    metadata_json jsonb,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: generation_reasoning_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.generation_reasoning_chunks (
    generation_job_id uuid NOT NULL,
    seq integer NOT NULL,
    course_level character varying(64),
    delta text NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: library_source_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.library_source_revisions (
    id uuid NOT NULL,
    library_source_id uuid NOT NULL,
    revision_number integer NOT NULL,
    crawl_status public.library_crawl_status NOT NULL,
    focus_text text DEFAULT ''::text NOT NULL,
    focus_sha256 character varying(64) NOT NULL,
    focus_fields jsonb,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    pages_discovered integer DEFAULT 0 NOT NULL,
    item_count integer DEFAULT 0 NOT NULL,
    error_detail text,
    extract_json jsonb,
    page_text text,
    attempt_log jsonb DEFAULT '[]'::jsonb NOT NULL,
    content_sha256 character varying(64),
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: library_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.library_sources (
    id uuid NOT NULL,
    category public.library_source_category NOT NULL,
    name character varying(500) NOT NULL,
    description text,
    source_key character varying(64) NOT NULL,
    state_code character varying(8),
    url text,
    normalized_url text,
    original_filename character varying(512),
    content_type character varying(255),
    s3_key character varying(1024),
    size_bytes bigint,
    content_sha256 character varying(64),
    crawl_status public.library_crawl_status DEFAULT 'DRAFT'::public.library_crawl_status NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    latest_revision_number integer DEFAULT 0 NOT NULL,
    successful_revision_id uuid,
    successful_focus_text text,
    item_count integer,
    error_detail text,
    crawled_at timestamp with time zone,
    metadata_json jsonb,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: mcp_oauth_clients; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mcp_oauth_clients (
    id uuid NOT NULL,
    client_id character varying(64) NOT NULL,
    redirect_uris jsonb NOT NULL,
    token_endpoint_auth_method character varying(32) DEFAULT 'none'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: mcp_oauth_codes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mcp_oauth_codes (
    id uuid NOT NULL,
    code character varying(128) NOT NULL,
    client_id character varying(64) NOT NULL,
    user_id uuid NOT NULL,
    redirect_uri text NOT NULL,
    code_challenge character varying(128) NOT NULL,
    scope character varying(255) NOT NULL,
    resource text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: mcp_oauth_refresh_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mcp_oauth_refresh_tokens (
    id uuid NOT NULL,
    token_hash character varying(64) NOT NULL,
    user_id uuid NOT NULL,
    client_id character varying(64) NOT NULL,
    scope character varying(255) NOT NULL,
    resource text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: mcp_oauth_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mcp_oauth_tokens (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    client_id character varying(64) NOT NULL,
    scope character varying(255) NOT NULL,
    resource text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: publication_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.publication_records (
    spine_id uuid NOT NULL,
    version_id uuid NOT NULL,
    published_by uuid NOT NULL,
    published_at timestamp with time zone DEFAULT now() NOT NULL,
    status public.publication_status DEFAULT 'ACTIVE'::public.publication_status NOT NULL,
    metadata_json jsonb,
    id uuid NOT NULL
);


--
-- Name: review_comments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.review_comments (
    review_id uuid NOT NULL,
    spine_row_id uuid,
    author_id uuid NOT NULL,
    comment_text text NOT NULL,
    review_status public.review_comment_status,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    id uuid NOT NULL
);


--
-- Name: reviews; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reviews (
    spine_id uuid NOT NULL,
    version_id uuid NOT NULL,
    reviewer_id uuid NOT NULL,
    status public.review_status DEFAULT 'PENDING'::public.review_status NOT NULL,
    review_type public.review_type,
    comments text,
    submitted_at timestamp with time zone,
    completed_at timestamp with time zone,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sources (
    spine_id uuid NOT NULL,
    spine_version_id uuid,
    name character varying(500) NOT NULL,
    source_type public.source_type NOT NULL,
    original_filename character varying(512),
    content_type character varying(255),
    s3_key character varying(1024),
    url text,
    size_bytes bigint,
    metadata_json jsonb,
    created_by uuid NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    normalized_url text,
    content_sha256 character varying(64),
    upload_status public.source_upload_status DEFAULT 'NOT_APPLICABLE'::public.source_upload_status NOT NULL,
    extraction_status public.source_extraction_status DEFAULT 'NOT_APPLICABLE'::public.source_extraction_status NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at timestamp with time zone
);


--
-- Name: spine_enrichment_batch; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_enrichment_batch (
    id uuid NOT NULL,
    spine_id uuid NOT NULL,
    flow_type character varying(64) NOT NULL,
    batch_number integer NOT NULL,
    batches_total integer NOT NULL,
    spine_row_ids uuid[] NOT NULL,
    item_count integer NOT NULL,
    status character varying(64) DEFAULT 'pending'::character varying NOT NULL,
    tokens_used integer DEFAULT 0 NOT NULL,
    llm_calls_count integer DEFAULT 0 NOT NULL,
    items_completed integer DEFAULT 0 NOT NULL,
    items_failed integer DEFAULT 0 NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    metadata_json jsonb
);


--
-- Name: spine_enrichment_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_enrichment_log (
    id uuid NOT NULL,
    spine_id uuid NOT NULL,
    spine_row_id uuid,
    enrichment_batch_id uuid,
    flow_type character varying(64) NOT NULL,
    step_name character varying(128) NOT NULL,
    status character varying(64) NOT NULL,
    tokens_used integer DEFAULT 0 NOT NULL,
    items_processed integer DEFAULT 0 NOT NULL,
    items_failed integer DEFAULT 0 NOT NULL,
    data_extracted jsonb,
    error_details jsonb,
    metadata_json jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: spine_library_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_library_bindings (
    id uuid NOT NULL,
    spine_id uuid NOT NULL,
    spine_version_id uuid NOT NULL,
    library_source_id uuid NOT NULL,
    revision_id uuid NOT NULL,
    generation_key character varying(64) NOT NULL,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: spine_rows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_rows (
    spine_version_id uuid NOT NULL,
    row_order integer NOT NULL,
    course_id_national character varying(64) NOT NULL,
    national_cluster character varying(255) NOT NULL,
    national_pathway character varying(255) NOT NULL,
    course_level character varying(64) NOT NULL,
    competency_domain character varying(255) NOT NULL,
    national_skill_statement text NOT NULL,
    target_credential text NOT NULL,
    exam_objective_id character varying(255) NOT NULL,
    workplace_skill_code character varying(64) NOT NULL,
    required_tool_category character varying(255) NOT NULL,
    foundation_standard_ref character varying(255) NOT NULL,
    blooms_level character varying(64) NOT NULL,
    suggested_instr_hours integer NOT NULL,
    assessment_method character varying(128) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    id uuid NOT NULL,
    k12_fields jsonb,
    usmo_objectives jsonb,
    advance_cte_data jsonb,
    state_standards_data jsonb,
    certificate_data jsonb,
    enrichment_status character varying(64),
    enrichment_completed_at timestamp with time zone,
    enrichment_updated_at timestamp with time zone,
    certificates jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT ck_spine_rows_usmo_objectives_array CHECK (((usmo_objectives IS NULL) OR (jsonb_typeof(usmo_objectives) = 'array'::text)))
);


--
-- Name: spine_unpack_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_unpack_sessions (
    id uuid NOT NULL,
    spine_id uuid NOT NULL,
    version_id uuid NOT NULL,
    user_id uuid NOT NULL,
    subject character varying(255),
    status character varying(16) DEFAULT 'open'::character varying NOT NULL,
    source_row_ids jsonb NOT NULL,
    next_index integer DEFAULT 0 NOT NULL,
    open_batch_id uuid,
    content_revision integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: spine_version_evidence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_version_evidence (
    spine_version_id uuid NOT NULL,
    evidence_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    id uuid NOT NULL
);


--
-- Name: spine_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spine_versions (
    spine_id uuid NOT NULL,
    version_number integer NOT NULL,
    status public.spine_status DEFAULT 'DRAFT'::public.spine_status NOT NULL,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    change_summary text,
    approved_at timestamp with time zone,
    published_at timestamp with time zone,
    id uuid NOT NULL,
    content_revision integer DEFAULT 0 NOT NULL,
    reasoning text,
    generation_errors jsonb,
    CONSTRAINT ck_spine_versions_generation_errors_array CHECK (((generation_errors IS NULL) OR (jsonb_typeof(generation_errors) = 'array'::text)))
);


--
-- Name: spines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.spines (
    name character varying(500) NOT NULL,
    cluster character varying(255) NOT NULL,
    cluster_code character varying(16) NOT NULL,
    sub_cluster character varying(255),
    pathway character varying(255) NOT NULL,
    pathway_code character varying(32) NOT NULL,
    course_levels jsonb DEFAULT '[]'::jsonb NOT NULL,
    foundation_standards text,
    target_credentials text,
    credential_blueprint text,
    secondary_sources text,
    special_constraints text,
    status public.spine_status DEFAULT 'DRAFT'::public.spine_status NOT NULL,
    current_version_id uuid,
    created_by uuid NOT NULL,
    assigned_sme_id uuid,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    review_due_date date,
    output_profile character varying(32) DEFAULT 'legacy-v1'::character varying NOT NULL,
    source_links jsonb DEFAULT '{}'::jsonb NOT NULL,
    credential_sets jsonb DEFAULT '[]'::jsonb NOT NULL,
    source_inputs jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT ck_spines_output_profile CHECK (((output_profile)::text = ANY ((ARRAY['legacy-v1'::character varying, 'k12-usmo-v2'::character varying])::text[])))
);


--
-- Name: standards_extract_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.standards_extract_cache (
    id uuid NOT NULL,
    page_cache_id uuid NOT NULL,
    focus_sha256 character varying(64) NOT NULL,
    prompt_sha256 character varying(64) NOT NULL,
    model_id character varying(255) NOT NULL,
    pdf_sha256 character varying(64) NOT NULL,
    extract_json jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: standards_page_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.standards_page_cache (
    id uuid NOT NULL,
    url_key text NOT NULL,
    fetched_url text NOT NULL,
    method character varying(32) NOT NULL,
    content_sha256 character varying(64) NOT NULL,
    page_text text NOT NULL,
    fetched_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL
);


--
-- Name: taxonomy; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.taxonomy (
    taxonomy_type character varying(64) NOT NULL,
    code character varying(64) NOT NULL,
    name character varying(255) NOT NULL,
    parent_id uuid,
    description text,
    is_active boolean DEFAULT true NOT NULL,
    metadata_json jsonb,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    email character varying(320) NOT NULL,
    name character varying(255) NOT NULL,
    password_hash character varying(255),
    role public.user_role NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    cognito_sub character varying(36)
);


--
-- Name: usmo_registry; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.usmo_registry (
    id uuid NOT NULL,
    usmo_id character varying(64) NOT NULL,
    usmo_text text NOT NULL,
    k12_subject_code character varying(64),
    cognitive_level public.usmo_cognitive_level,
    uri character varying(2048),
    source_name character varying(255) NOT NULL,
    source_version character varying(64) NOT NULL,
    lifecycle_status public.usmo_lifecycle_status DEFAULT 'ACTIVE'::public.usmo_lifecycle_status NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    lifecycle_changed_by uuid,
    lifecycle_changed_at timestamp with time zone,
    imported_by uuid NOT NULL,
    imported_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_usmo_registry_lifecycle_change_pair CHECK (((lifecycle_changed_by IS NULL) = (lifecycle_changed_at IS NULL))),
    CONSTRAINT ck_usmo_registry_revision_positive CHECK ((revision >= 1)),
    CONSTRAINT ck_usmo_registry_source_name_not_blank CHECK ((btrim((source_name)::text) <> ''::text)),
    CONSTRAINT ck_usmo_registry_source_version_not_blank CHECK ((btrim((source_version)::text) <> ''::text)),
    CONSTRAINT ck_usmo_registry_uri_http_https CHECK (((uri IS NULL) OR ((uri)::text ~* '^https?://'::text))),
    CONSTRAINT ck_usmo_registry_usmo_id_not_blank CHECK ((btrim((usmo_id)::text) <> ''::text)),
    CONSTRAINT ck_usmo_registry_usmo_text_not_blank CHECK ((btrim(usmo_text) <> ''::text))
);


--
-- Name: usmo_registry_replacements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.usmo_registry_replacements (
    id uuid NOT NULL,
    source_usmo_registry_id uuid NOT NULL,
    replacement_usmo_registry_id uuid CONSTRAINT usmo_registry_replacements_replacement_usmo_registry_i_not_null NOT NULL,
    relationship_note text,
    created_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_usmo_registry_replacements_not_self CHECK ((source_usmo_registry_id <> replacement_usmo_registry_id))
);


--
-- Name: usmo_registry_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.usmo_registry_revisions (
    id uuid NOT NULL,
    usmo_registry_id uuid NOT NULL,
    revision integer NOT NULL,
    action public.usmo_revision_action NOT NULL,
    prior_usmo_text text,
    new_usmo_text text NOT NULL,
    prior_uri character varying(2048),
    new_uri character varying(2048),
    prior_k12_subject_code character varying(64),
    new_k12_subject_code character varying(64),
    prior_cognitive_level public.usmo_cognitive_level,
    new_cognitive_level public.usmo_cognitive_level,
    prior_lifecycle_status public.usmo_lifecycle_status,
    new_lifecycle_status public.usmo_lifecycle_status NOT NULL,
    impact_attestation public.usmo_impact_attestation,
    lifecycle_attestation public.usmo_lifecycle_attestation,
    reason text,
    tracking_note text,
    changed_by uuid NOT NULL,
    changed_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_usmo_registry_revisions_impact_attestation CHECK (((impact_attestation IS NOT NULL) = (action = 'CORRECTED'::public.usmo_revision_action))),
    CONSTRAINT ck_usmo_registry_revisions_imported_is_first CHECK (((action <> 'IMPORTED'::public.usmo_revision_action) OR ((revision = 1) AND (prior_lifecycle_status IS NULL)))),
    CONSTRAINT ck_usmo_registry_revisions_lifecycle_attestation CHECK ((((action = 'DEPRECATED'::public.usmo_revision_action) AND (lifecycle_attestation IS NOT NULL) AND (lifecycle_attestation = 'IN_USE_DEPRECATION'::public.usmo_lifecycle_attestation)) OR ((action = 'RETIRED'::public.usmo_revision_action) AND (lifecycle_attestation IS NOT NULL) AND (lifecycle_attestation = 'NO_EXTERNAL_USES'::public.usmo_lifecycle_attestation)) OR ((action <> ALL (ARRAY['DEPRECATED'::public.usmo_revision_action, 'RETIRED'::public.usmo_revision_action])) AND (lifecycle_attestation IS NULL)))),
    CONSTRAINT ck_usmo_registry_revisions_reason_required CHECK (((action = 'IMPORTED'::public.usmo_revision_action) OR ((reason IS NOT NULL) AND (btrim(reason) <> ''::text)))),
    CONSTRAINT ck_usmo_registry_revisions_revision_positive CHECK ((revision >= 1))
);


--
-- Name: version_concepts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.version_concepts (
    id uuid NOT NULL,
    spine_version_id uuid NOT NULL,
    usmo_registry_id uuid,
    resolution_status public.concept_resolution_status DEFAULT 'UNRESOLVED'::public.concept_resolution_status NOT NULL,
    proposed_text text NOT NULL,
    k12_subject_code character varying(64),
    cognitive_level public.usmo_cognitive_level,
    cognitive_verb character varying(64),
    review_status public.concept_review_status DEFAULT 'PROPOSED'::public.concept_review_status NOT NULL,
    origin public.concept_origin NOT NULL,
    lineage_concept_id uuid,
    introduced_in_version_id uuid,
    crosswalk_job_id uuid,
    model_id character varying(255),
    prompt_version character varying(64),
    rationale text,
    reviewed_by uuid,
    reviewed_at timestamp with time zone,
    sort_order integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_version_concepts_not_own_lineage CHECK (((lineage_concept_id IS NULL) OR (lineage_concept_id <> id))),
    CONSTRAINT ck_version_concepts_proposed_text_not_blank CHECK ((btrim(proposed_text) <> ''::text)),
    CONSTRAINT ck_version_concepts_resolved_iff_registry CHECK (((resolution_status = 'RESOLVED'::public.concept_resolution_status) = (usmo_registry_id IS NOT NULL))),
    CONSTRAINT ck_version_concepts_review_pair CHECK (((reviewed_by IS NULL) = (reviewed_at IS NULL)))
);


--
-- Name: ai_usage ai_usage_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage
    ADD CONSTRAINT ai_usage_pkey PRIMARY KEY (id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: api_request_logs api_request_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_request_logs
    ADD CONSTRAINT api_request_logs_pkey PRIMARY KEY (id);


--
-- Name: approvals approvals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT approvals_pkey PRIMARY KEY (id);


--
-- Name: audit_events audit_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT audit_events_pkey PRIMARY KEY (id);


--
-- Name: auth_sessions auth_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_pkey PRIMARY KEY (id);


--
-- Name: catalog_import_issues catalog_import_issues_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_issues
    ADD CONSTRAINT catalog_import_issues_pkey PRIMARY KEY (id);


--
-- Name: catalog_import_jobs catalog_import_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT catalog_import_jobs_pkey PRIMARY KEY (id);


--
-- Name: catalog_items catalog_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT catalog_items_pkey PRIMARY KEY (id);


--
-- Name: catalog_source_artifacts catalog_source_artifacts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_source_artifacts
    ADD CONSTRAINT catalog_source_artifacts_pkey PRIMARY KEY (id);


--
-- Name: catalog_versions catalog_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT catalog_versions_pkey PRIMARY KEY (id);


--
-- Name: catalogs catalogs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalogs
    ADD CONSTRAINT catalogs_pkey PRIMARY KEY (id);


--
-- Name: concept_alignments concept_alignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT concept_alignments_pkey PRIMARY KEY (id);


--
-- Name: concept_members concept_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_members
    ADD CONSTRAINT concept_members_pkey PRIMARY KEY (id);


--
-- Name: cre_exports cre_exports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cre_exports
    ADD CONSTRAINT cre_exports_pkey PRIMARY KEY (id);


--
-- Name: crosswalk_jobs crosswalk_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crosswalk_jobs
    ADD CONSTRAINT crosswalk_jobs_pkey PRIMARY KEY (id);


--
-- Name: custom_role_assignments custom_role_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_assignments
    ADD CONSTRAINT custom_role_assignments_pkey PRIMARY KEY (id);


--
-- Name: custom_role_permissions custom_role_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_permissions
    ADD CONSTRAINT custom_role_permissions_pkey PRIMARY KEY (id);


--
-- Name: custom_roles custom_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_roles
    ADD CONSTRAINT custom_roles_pkey PRIMARY KEY (id);


--
-- Name: evidence evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evidence
    ADD CONSTRAINT evidence_pkey PRIMARY KEY (id);


--
-- Name: generation_jobs generation_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_pkey PRIMARY KEY (id);


--
-- Name: generation_reasoning_chunks generation_reasoning_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_reasoning_chunks
    ADD CONSTRAINT generation_reasoning_chunks_pkey PRIMARY KEY (id);


--
-- Name: library_source_revisions library_source_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.library_source_revisions
    ADD CONSTRAINT library_source_revisions_pkey PRIMARY KEY (id);


--
-- Name: library_sources library_sources_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.library_sources
    ADD CONSTRAINT library_sources_pkey PRIMARY KEY (id);


--
-- Name: mcp_oauth_clients mcp_oauth_clients_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_clients
    ADD CONSTRAINT mcp_oauth_clients_pkey PRIMARY KEY (id);


--
-- Name: mcp_oauth_codes mcp_oauth_codes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_codes
    ADD CONSTRAINT mcp_oauth_codes_pkey PRIMARY KEY (id);


--
-- Name: mcp_oauth_refresh_tokens mcp_oauth_refresh_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_refresh_tokens
    ADD CONSTRAINT mcp_oauth_refresh_tokens_pkey PRIMARY KEY (id);


--
-- Name: mcp_oauth_tokens mcp_oauth_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_tokens
    ADD CONSTRAINT mcp_oauth_tokens_pkey PRIMARY KEY (id);


--
-- Name: publication_records publication_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_records
    ADD CONSTRAINT publication_records_pkey PRIMARY KEY (id);


--
-- Name: review_comments review_comments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.review_comments
    ADD CONSTRAINT review_comments_pkey PRIMARY KEY (id);


--
-- Name: reviews reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_pkey PRIMARY KEY (id);


--
-- Name: sources sources_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sources
    ADD CONSTRAINT sources_pkey PRIMARY KEY (id);


--
-- Name: spine_enrichment_batch spine_enrichment_batch_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_batch
    ADD CONSTRAINT spine_enrichment_batch_pkey PRIMARY KEY (id);


--
-- Name: spine_enrichment_log spine_enrichment_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_log
    ADD CONSTRAINT spine_enrichment_log_pkey PRIMARY KEY (id);


--
-- Name: spine_library_bindings spine_library_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT spine_library_bindings_pkey PRIMARY KEY (id);


--
-- Name: spine_rows spine_rows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_rows
    ADD CONSTRAINT spine_rows_pkey PRIMARY KEY (id);


--
-- Name: spine_unpack_sessions spine_unpack_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_unpack_sessions
    ADD CONSTRAINT spine_unpack_sessions_pkey PRIMARY KEY (id);


--
-- Name: spine_version_evidence spine_version_evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_version_evidence
    ADD CONSTRAINT spine_version_evidence_pkey PRIMARY KEY (id);


--
-- Name: spine_versions spine_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_versions
    ADD CONSTRAINT spine_versions_pkey PRIMARY KEY (id);


--
-- Name: spines spines_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spines
    ADD CONSTRAINT spines_pkey PRIMARY KEY (id);


--
-- Name: standards_extract_cache standards_extract_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standards_extract_cache
    ADD CONSTRAINT standards_extract_cache_pkey PRIMARY KEY (id);


--
-- Name: standards_page_cache standards_page_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standards_page_cache
    ADD CONSTRAINT standards_page_cache_pkey PRIMARY KEY (id);


--
-- Name: taxonomy taxonomy_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.taxonomy
    ADD CONSTRAINT taxonomy_pkey PRIMARY KEY (id);


--
-- Name: catalog_import_issues uq_catalog_import_issues_job_seq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_issues
    ADD CONSTRAINT uq_catalog_import_issues_job_seq UNIQUE (import_job_id, seq);


--
-- Name: catalog_import_jobs uq_catalog_import_jobs_id_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT uq_catalog_import_jobs_id_version UNIQUE (id, catalog_version_id);


--
-- Name: catalog_items uq_catalog_items_id_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT uq_catalog_items_id_version UNIQUE (id, catalog_version_id);


--
-- Name: catalog_items uq_catalog_items_version_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT uq_catalog_items_version_external_id UNIQUE (catalog_version_id, external_id);


--
-- Name: catalog_items uq_catalog_items_version_sort_order; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT uq_catalog_items_version_sort_order UNIQUE (catalog_version_id, sort_order);


--
-- Name: catalog_source_artifacts uq_catalog_source_artifacts_id_catalog; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_source_artifacts
    ADD CONSTRAINT uq_catalog_source_artifacts_id_catalog UNIQUE (id, catalog_id);


--
-- Name: catalog_source_artifacts uq_catalog_source_artifacts_s3_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_source_artifacts
    ADD CONSTRAINT uq_catalog_source_artifacts_s3_key UNIQUE (s3_key);


--
-- Name: catalog_versions uq_catalog_versions_catalog_seq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT uq_catalog_versions_catalog_seq UNIQUE (catalog_id, version_seq);


--
-- Name: catalog_versions uq_catalog_versions_id_catalog; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT uq_catalog_versions_id_catalog UNIQUE (id, catalog_id);


--
-- Name: catalogs uq_catalogs_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalogs
    ADD CONSTRAINT uq_catalogs_code UNIQUE (code);


--
-- Name: concept_alignments uq_concept_alignments_concept_item_type; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT uq_concept_alignments_concept_item_type UNIQUE (version_concept_id, catalog_item_id, alignment_type);


--
-- Name: concept_members uq_concept_members_spine_row_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_members
    ADD CONSTRAINT uq_concept_members_spine_row_id UNIQUE (spine_row_id);


--
-- Name: custom_role_assignments uq_custom_role_assignments_user_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_assignments
    ADD CONSTRAINT uq_custom_role_assignments_user_id UNIQUE (user_id);


--
-- Name: custom_role_permissions uq_custom_role_permissions_role_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_permissions
    ADD CONSTRAINT uq_custom_role_permissions_role_code UNIQUE (custom_role_id, permission_code);


--
-- Name: generation_reasoning_chunks uq_generation_reasoning_chunks_job_seq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_reasoning_chunks
    ADD CONSTRAINT uq_generation_reasoning_chunks_job_seq UNIQUE (generation_job_id, seq);


--
-- Name: library_source_revisions uq_library_revisions_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.library_source_revisions
    ADD CONSTRAINT uq_library_revisions_number UNIQUE (library_source_id, revision_number);


--
-- Name: mcp_oauth_clients uq_mcp_oauth_clients_client_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_clients
    ADD CONSTRAINT uq_mcp_oauth_clients_client_id UNIQUE (client_id);


--
-- Name: mcp_oauth_codes uq_mcp_oauth_codes_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_codes
    ADD CONSTRAINT uq_mcp_oauth_codes_code UNIQUE (code);


--
-- Name: mcp_oauth_refresh_tokens uq_mcp_oauth_refresh_tokens_token_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_refresh_tokens
    ADD CONSTRAINT uq_mcp_oauth_refresh_tokens_token_hash UNIQUE (token_hash);


--
-- Name: spine_enrichment_batch uq_spine_enrichment_batch_flow_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_batch
    ADD CONSTRAINT uq_spine_enrichment_batch_flow_number UNIQUE (spine_id, flow_type, batch_number);


--
-- Name: spine_library_bindings uq_spine_library_binding; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT uq_spine_library_binding UNIQUE (spine_version_id, library_source_id);


--
-- Name: spine_rows uq_spine_rows_version_row_order; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_rows
    ADD CONSTRAINT uq_spine_rows_version_row_order UNIQUE (spine_version_id, row_order);


--
-- Name: spine_version_evidence uq_spine_version_evidence_version_evidence; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_version_evidence
    ADD CONSTRAINT uq_spine_version_evidence_version_evidence UNIQUE (spine_version_id, evidence_id);


--
-- Name: spine_versions uq_spine_versions_spine_id_version_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_versions
    ADD CONSTRAINT uq_spine_versions_spine_id_version_number UNIQUE (spine_id, version_number);


--
-- Name: standards_extract_cache uq_standards_extract_cache_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standards_extract_cache
    ADD CONSTRAINT uq_standards_extract_cache_key UNIQUE (page_cache_id, focus_sha256, prompt_sha256, model_id, pdf_sha256);


--
-- Name: standards_page_cache uq_standards_page_cache_url_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standards_page_cache
    ADD CONSTRAINT uq_standards_page_cache_url_key UNIQUE (url_key);


--
-- Name: taxonomy uq_taxonomy_type_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.taxonomy
    ADD CONSTRAINT uq_taxonomy_type_code UNIQUE (taxonomy_type, code);


--
-- Name: usmo_registry_replacements uq_usmo_registry_replacements_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_replacements
    ADD CONSTRAINT uq_usmo_registry_replacements_pair UNIQUE (source_usmo_registry_id, replacement_usmo_registry_id);


--
-- Name: usmo_registry_revisions uq_usmo_registry_revisions_registry_revision; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_revisions
    ADD CONSTRAINT uq_usmo_registry_revisions_registry_revision UNIQUE (usmo_registry_id, revision);


--
-- Name: usmo_registry uq_usmo_registry_usmo_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry
    ADD CONSTRAINT uq_usmo_registry_usmo_id UNIQUE (usmo_id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: usmo_registry usmo_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry
    ADD CONSTRAINT usmo_registry_pkey PRIMARY KEY (id);


--
-- Name: usmo_registry_replacements usmo_registry_replacements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_replacements
    ADD CONSTRAINT usmo_registry_replacements_pkey PRIMARY KEY (id);


--
-- Name: usmo_registry_revisions usmo_registry_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_revisions
    ADD CONSTRAINT usmo_registry_revisions_pkey PRIMARY KEY (id);


--
-- Name: version_concepts version_concepts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT version_concepts_pkey PRIMARY KEY (id);


--
-- Name: ix_ai_usage_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_created_at ON public.ai_usage USING btree (created_at);


--
-- Name: ix_ai_usage_crosswalk_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_crosswalk_job_id ON public.ai_usage USING btree (crosswalk_job_id);


--
-- Name: ix_ai_usage_generation_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_generation_job_id ON public.ai_usage USING btree (generation_job_id);


--
-- Name: ix_ai_usage_metadata_json; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_metadata_json ON public.ai_usage USING gin (metadata_json jsonb_path_ops);


--
-- Name: ix_ai_usage_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_spine_id ON public.ai_usage USING btree (spine_id);


--
-- Name: ix_ai_usage_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_user_id ON public.ai_usage USING btree (user_id);


--
-- Name: ix_api_request_logs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_request_logs_created_at ON public.api_request_logs USING btree (created_at);


--
-- Name: ix_api_request_logs_metadata_json; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_request_logs_metadata_json ON public.api_request_logs USING gin (metadata_json jsonb_path_ops);


--
-- Name: ix_api_request_logs_payload_json; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_request_logs_payload_json ON public.api_request_logs USING gin (payload_json jsonb_path_ops);


--
-- Name: ix_approvals_approved_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_approvals_approved_by ON public.approvals USING btree (approved_by);


--
-- Name: ix_approvals_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_approvals_spine_id ON public.approvals USING btree (spine_id);


--
-- Name: ix_approvals_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_approvals_version_id ON public.approvals USING btree (version_id);


--
-- Name: ix_audit_events_action; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_events_action ON public.audit_events USING btree (action);


--
-- Name: ix_audit_events_actor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_events_actor_id ON public.audit_events USING btree (actor_id);


--
-- Name: ix_audit_events_entity_type_entity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_events_entity_type_entity_id ON public.audit_events USING btree (entity_type, entity_id);


--
-- Name: ix_audit_events_request_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_events_request_id ON public.audit_events USING btree (request_id);


--
-- Name: ix_audit_events_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_events_spine_id ON public.audit_events USING btree (spine_id);


--
-- Name: ix_auth_sessions_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_sessions_expires_at ON public.auth_sessions USING btree (expires_at);


--
-- Name: ix_auth_sessions_revoked_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_sessions_revoked_at ON public.auth_sessions USING btree (revoked_at);


--
-- Name: ix_auth_sessions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_sessions_user_id ON public.auth_sessions USING btree (user_id);


--
-- Name: ix_catalog_import_issues_job_severity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_import_issues_job_severity ON public.catalog_import_issues USING btree (import_job_id, severity);


--
-- Name: ix_catalog_import_jobs_catalog_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_import_jobs_catalog_id ON public.catalog_import_jobs USING btree (catalog_id);


--
-- Name: ix_catalog_import_jobs_catalog_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_import_jobs_catalog_version_id ON public.catalog_import_jobs USING btree (catalog_version_id);


--
-- Name: ix_catalog_import_jobs_source_artifact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_import_jobs_source_artifact_id ON public.catalog_import_jobs USING btree (source_artifact_id);


--
-- Name: ix_catalog_import_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_import_jobs_status ON public.catalog_import_jobs USING btree (status);


--
-- Name: ix_catalog_items_catalog_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_items_catalog_id ON public.catalog_items USING btree (catalog_id);


--
-- Name: ix_catalog_items_external_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_items_external_id ON public.catalog_items USING btree (external_id);


--
-- Name: ix_catalog_items_import_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_items_import_job_id ON public.catalog_items USING btree (import_job_id);


--
-- Name: ix_catalog_items_parent_item_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_items_parent_item_id ON public.catalog_items USING btree (parent_item_id);


--
-- Name: ix_catalog_items_search_vector; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_items_search_vector ON public.catalog_items USING gin (search_vector);


--
-- Name: ix_catalog_items_uri; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_items_uri ON public.catalog_items USING btree (uri) WHERE (uri IS NOT NULL);


--
-- Name: ix_catalog_source_artifacts_catalog_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_source_artifacts_catalog_id ON public.catalog_source_artifacts USING btree (catalog_id);


--
-- Name: ix_catalog_versions_catalog_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_versions_catalog_id ON public.catalog_versions USING btree (catalog_id);


--
-- Name: ix_catalog_versions_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_versions_status ON public.catalog_versions USING btree (status);


--
-- Name: ix_catalogs_catalog_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalogs_catalog_key ON public.catalogs USING btree (catalog_key);


--
-- Name: ix_catalogs_catalog_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalogs_catalog_type ON public.catalogs USING btree (catalog_type);


--
-- Name: ix_catalogs_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalogs_created_by ON public.catalogs USING btree (created_by);


--
-- Name: ix_catalogs_jurisdiction_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalogs_jurisdiction_code ON public.catalogs USING btree (jurisdiction_code);


--
-- Name: ix_concept_alignments_catalog_item_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_concept_alignments_catalog_item_id ON public.concept_alignments USING btree (catalog_item_id);


--
-- Name: ix_concept_alignments_concept_review_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_concept_alignments_concept_review_status ON public.concept_alignments USING btree (version_concept_id, review_status);


--
-- Name: ix_concept_members_version_concept_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_concept_members_version_concept_id ON public.concept_members USING btree (version_concept_id);


--
-- Name: ix_cre_exports_version_exported_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_cre_exports_version_exported_at ON public.cre_exports USING btree (spine_version_id, exported_at);


--
-- Name: ix_crosswalk_jobs_spine_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_crosswalk_jobs_spine_version_id ON public.crosswalk_jobs USING btree (spine_version_id);


--
-- Name: ix_crosswalk_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_crosswalk_jobs_status ON public.crosswalk_jobs USING btree (status);


--
-- Name: ix_custom_role_assignments_custom_role_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_role_assignments_custom_role_id ON public.custom_role_assignments USING btree (custom_role_id);


--
-- Name: ix_custom_role_permissions_custom_role_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_role_permissions_custom_role_id ON public.custom_role_permissions USING btree (custom_role_id);


--
-- Name: ix_custom_roles_base_system_role; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_roles_base_system_role ON public.custom_roles USING btree (base_system_role);


--
-- Name: ix_custom_roles_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_roles_created_by ON public.custom_roles USING btree (created_by);


--
-- Name: ix_custom_roles_is_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_roles_is_active ON public.custom_roles USING btree (is_active);


--
-- Name: ix_evidence_source_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evidence_source_id ON public.evidence USING btree (source_id);


--
-- Name: ix_evidence_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evidence_spine_id ON public.evidence USING btree (spine_id);


--
-- Name: ix_evidence_spine_row_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evidence_spine_row_id ON public.evidence USING btree (spine_row_id);


--
-- Name: ix_evidence_spine_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_evidence_spine_version_id ON public.evidence USING btree (spine_version_id);


--
-- Name: ix_generation_jobs_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_generation_jobs_spine_id ON public.generation_jobs USING btree (spine_id);


--
-- Name: ix_generation_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_generation_jobs_status ON public.generation_jobs USING btree (status);


--
-- Name: ix_generation_jobs_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_generation_jobs_version_id ON public.generation_jobs USING btree (version_id);


--
-- Name: ix_library_revisions_focus; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_library_revisions_focus ON public.library_source_revisions USING btree (library_source_id, focus_sha256);


--
-- Name: ix_library_revisions_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_library_revisions_source ON public.library_source_revisions USING btree (library_source_id);


--
-- Name: ix_library_sources_category_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_library_sources_category_status ON public.library_sources USING btree (category, crawl_status);


--
-- Name: ix_library_sources_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_library_sources_created_by ON public.library_sources USING btree (created_by);


--
-- Name: ix_mcp_oauth_codes_client_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_mcp_oauth_codes_client_id ON public.mcp_oauth_codes USING btree (client_id);


--
-- Name: ix_mcp_oauth_refresh_tokens_client_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_mcp_oauth_refresh_tokens_client_id ON public.mcp_oauth_refresh_tokens USING btree (client_id);


--
-- Name: ix_mcp_oauth_refresh_tokens_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_mcp_oauth_refresh_tokens_user_id ON public.mcp_oauth_refresh_tokens USING btree (user_id);


--
-- Name: ix_mcp_oauth_tokens_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_mcp_oauth_tokens_user_id ON public.mcp_oauth_tokens USING btree (user_id);


--
-- Name: ix_publication_records_published_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_publication_records_published_by ON public.publication_records USING btree (published_by);


--
-- Name: ix_publication_records_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_publication_records_spine_id ON public.publication_records USING btree (spine_id);


--
-- Name: ix_publication_records_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_publication_records_version_id ON public.publication_records USING btree (version_id);


--
-- Name: ix_review_comments_review_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_review_comments_review_id ON public.review_comments USING btree (review_id);


--
-- Name: ix_review_comments_spine_row_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_review_comments_spine_row_id ON public.review_comments USING btree (spine_row_id);


--
-- Name: ix_reviews_reviewer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_reviews_reviewer_id ON public.reviews USING btree (reviewer_id);


--
-- Name: ix_reviews_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_reviews_spine_id ON public.reviews USING btree (spine_id);


--
-- Name: ix_reviews_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_reviews_version_id ON public.reviews USING btree (version_id);


--
-- Name: ix_sources_content_sha256; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sources_content_sha256 ON public.sources USING btree (content_sha256);


--
-- Name: ix_sources_normalized_url; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sources_normalized_url ON public.sources USING btree (normalized_url);


--
-- Name: ix_sources_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sources_spine_id ON public.sources USING btree (spine_id);


--
-- Name: ix_sources_spine_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sources_spine_version_id ON public.sources USING btree (spine_version_id);


--
-- Name: ix_spine_enrichment_batch_flow_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_batch_flow_type ON public.spine_enrichment_batch USING btree (flow_type);


--
-- Name: ix_spine_enrichment_batch_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_batch_spine_id ON public.spine_enrichment_batch USING btree (spine_id);


--
-- Name: ix_spine_enrichment_batch_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_batch_status ON public.spine_enrichment_batch USING btree (status);


--
-- Name: ix_spine_enrichment_log_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_log_created_at ON public.spine_enrichment_log USING btree (created_at);


--
-- Name: ix_spine_enrichment_log_flow_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_log_flow_type ON public.spine_enrichment_log USING btree (flow_type);


--
-- Name: ix_spine_enrichment_log_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_log_spine_id ON public.spine_enrichment_log USING btree (spine_id);


--
-- Name: ix_spine_enrichment_log_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_enrichment_log_status ON public.spine_enrichment_log USING btree (status);


--
-- Name: ix_spine_library_bindings_revision; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_library_bindings_revision ON public.spine_library_bindings USING btree (revision_id);


--
-- Name: ix_spine_library_bindings_spine; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_library_bindings_spine ON public.spine_library_bindings USING btree (spine_id);


--
-- Name: ix_spine_rows_certificates_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_rows_certificates_gin ON public.spine_rows USING gin (certificates jsonb_path_ops);


--
-- Name: ix_spine_rows_k12_fields_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_rows_k12_fields_gin ON public.spine_rows USING gin (k12_fields jsonb_path_ops) WHERE (k12_fields IS NOT NULL);


--
-- Name: ix_spine_rows_k12_usmo_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_rows_k12_usmo_id ON public.spine_rows USING btree (((k12_fields ->> 'usmo_id'::text))) WHERE (k12_fields IS NOT NULL);


--
-- Name: ix_spine_rows_spine_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_rows_spine_version_id ON public.spine_rows USING btree (spine_version_id);


--
-- Name: ix_spine_rows_usmo_objectives_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_rows_usmo_objectives_gin ON public.spine_rows USING gin (usmo_objectives jsonb_path_ops) WHERE (usmo_objectives IS NOT NULL);


--
-- Name: ix_spine_version_evidence_evidence_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_version_evidence_evidence_id ON public.spine_version_evidence USING btree (evidence_id);


--
-- Name: ix_spine_version_evidence_spine_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_version_evidence_spine_version_id ON public.spine_version_evidence USING btree (spine_version_id);


--
-- Name: ix_spine_versions_spine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spine_versions_spine_id ON public.spine_versions USING btree (spine_id);


--
-- Name: ix_spines_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spines_created_by ON public.spines USING btree (created_by);


--
-- Name: ix_spines_credential_sets_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spines_credential_sets_gin ON public.spines USING gin (credential_sets jsonb_path_ops);


--
-- Name: ix_spines_output_profile; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spines_output_profile ON public.spines USING btree (output_profile);


--
-- Name: ix_spines_source_links_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spines_source_links_gin ON public.spines USING gin (source_links);


--
-- Name: ix_spines_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_spines_status ON public.spines USING btree (status);


--
-- Name: ix_standards_extract_cache_page_cache_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_standards_extract_cache_page_cache_id ON public.standards_extract_cache USING btree (page_cache_id);


--
-- Name: ix_standards_page_cache_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_standards_page_cache_expires_at ON public.standards_page_cache USING btree (expires_at);


--
-- Name: ix_taxonomy_parent_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_taxonomy_parent_id ON public.taxonomy USING btree (parent_id);


--
-- Name: ix_taxonomy_taxonomy_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_taxonomy_taxonomy_type ON public.taxonomy USING btree (taxonomy_type);


--
-- Name: ix_users_cognito_sub; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_users_cognito_sub ON public.users USING btree (cognito_sub);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: ix_usmo_registry_cognitive_level; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_usmo_registry_cognitive_level ON public.usmo_registry USING btree (cognitive_level);


--
-- Name: ix_usmo_registry_lifecycle_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_usmo_registry_lifecycle_status ON public.usmo_registry USING btree (lifecycle_status);


--
-- Name: ix_usmo_registry_replacements_replacement; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_usmo_registry_replacements_replacement ON public.usmo_registry_replacements USING btree (replacement_usmo_registry_id);


--
-- Name: ix_usmo_registry_usmo_text_fts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_usmo_registry_usmo_text_fts ON public.usmo_registry USING gin (to_tsvector('english'::regconfig, usmo_text));


--
-- Name: ix_usmo_registry_usmo_text_norm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_usmo_registry_usmo_text_norm ON public.usmo_registry USING btree (lower(btrim(usmo_text))) WHERE (lifecycle_status = 'ACTIVE'::public.usmo_lifecycle_status);


--
-- Name: ix_version_concepts_spine_version_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_version_concepts_spine_version_id ON public.version_concepts USING btree (spine_version_id);


--
-- Name: ix_version_concepts_usmo_registry_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_version_concepts_usmo_registry_id ON public.version_concepts USING btree (usmo_registry_id);


--
-- Name: uq_api_request_logs_correlation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_api_request_logs_correlation_id ON public.api_request_logs USING btree (correlation_id);


--
-- Name: uq_catalog_import_jobs_version_committed; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_catalog_import_jobs_version_committed ON public.catalog_import_jobs USING btree (catalog_version_id) WHERE (status = 'COMMITTED'::public.catalog_import_status);


--
-- Name: uq_catalog_import_jobs_version_in_progress; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_catalog_import_jobs_version_in_progress ON public.catalog_import_jobs USING btree (catalog_version_id) WHERE (status = ANY (ARRAY['PENDING'::public.catalog_import_status, 'VALIDATING'::public.catalog_import_status]));


--
-- Name: uq_catalog_source_artifacts_catalog_sha256; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_catalog_source_artifacts_catalog_sha256 ON public.catalog_source_artifacts USING btree (catalog_id, content_sha256) WHERE (content_sha256 IS NOT NULL);


--
-- Name: uq_catalog_versions_catalog_label_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_catalog_versions_catalog_label_lower ON public.catalog_versions USING btree (catalog_id, lower((version_label)::text));


--
-- Name: uq_catalog_versions_one_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_catalog_versions_one_active ON public.catalog_versions USING btree (catalog_id) WHERE (status = 'ACTIVE'::public.catalog_version_status);


--
-- Name: uq_crosswalk_jobs_version_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_crosswalk_jobs_version_active ON public.crosswalk_jobs USING btree (spine_version_id) WHERE (status = ANY (ARRAY['PENDING'::public.crosswalk_job_status, 'PROCESSING'::public.crosswalk_job_status]));


--
-- Name: uq_custom_roles_name_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_custom_roles_name_lower ON public.custom_roles USING btree (lower((name)::text));


--
-- Name: uq_generation_jobs_spine_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_generation_jobs_spine_active ON public.generation_jobs USING btree (spine_id) WHERE (status = ANY (ARRAY['PENDING'::public.generation_job_status, 'PROCESSING'::public.generation_job_status]));


--
-- Name: uq_library_sources_sha; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_library_sources_sha ON public.library_sources USING btree (category, source_key, content_sha256) WHERE (content_sha256 IS NOT NULL);


--
-- Name: uq_library_sources_url; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_library_sources_url ON public.library_sources USING btree (category, source_key, normalized_url) WHERE (normalized_url IS NOT NULL);


--
-- Name: uq_sources_spine_normalized_url_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_sources_spine_normalized_url_active ON public.sources USING btree (spine_id, normalized_url) WHERE ((deleted_at IS NULL) AND (source_type = 'URL'::public.source_type) AND (normalized_url IS NOT NULL));


--
-- Name: uq_sources_spine_sha256_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_sources_spine_sha256_active ON public.sources USING btree (spine_id, content_sha256) WHERE ((deleted_at IS NULL) AND (source_type = 'PDF'::public.source_type) AND (content_sha256 IS NOT NULL));


--
-- Name: uq_spine_unpack_sessions_open_spine; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_spine_unpack_sessions_open_spine ON public.spine_unpack_sessions USING btree (spine_id) WHERE ((status)::text = 'open'::text);


--
-- Name: ai_usage ai_usage_generation_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage
    ADD CONSTRAINT ai_usage_generation_job_id_fkey FOREIGN KEY (generation_job_id) REFERENCES public.generation_jobs(id) ON DELETE RESTRICT;


--
-- Name: ai_usage ai_usage_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage
    ADD CONSTRAINT ai_usage_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE SET NULL;


--
-- Name: ai_usage ai_usage_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage
    ADD CONSTRAINT ai_usage_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: approvals approvals_approved_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT approvals_approved_by_fkey FOREIGN KEY (approved_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: approvals approvals_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT approvals_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE RESTRICT;


--
-- Name: approvals approvals_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT approvals_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.spine_versions(id) ON DELETE RESTRICT;


--
-- Name: audit_events audit_events_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT audit_events_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: audit_events audit_events_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT audit_events_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE SET NULL;


--
-- Name: audit_events audit_events_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT audit_events_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: auth_sessions auth_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: custom_role_assignments custom_role_assignments_custom_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_assignments
    ADD CONSTRAINT custom_role_assignments_custom_role_id_fkey FOREIGN KEY (custom_role_id) REFERENCES public.custom_roles(id) ON DELETE RESTRICT;


--
-- Name: custom_role_assignments custom_role_assignments_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_assignments
    ADD CONSTRAINT custom_role_assignments_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: custom_role_permissions custom_role_permissions_custom_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_role_permissions
    ADD CONSTRAINT custom_role_permissions_custom_role_id_fkey FOREIGN KEY (custom_role_id) REFERENCES public.custom_roles(id) ON DELETE RESTRICT;


--
-- Name: custom_roles custom_roles_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_roles
    ADD CONSTRAINT custom_roles_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: evidence evidence_source_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evidence
    ADD CONSTRAINT evidence_source_id_fkey FOREIGN KEY (source_id) REFERENCES public.sources(id) ON DELETE RESTRICT;


--
-- Name: evidence evidence_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evidence
    ADD CONSTRAINT evidence_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE RESTRICT;


--
-- Name: evidence evidence_spine_row_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evidence
    ADD CONSTRAINT evidence_spine_row_id_fkey FOREIGN KEY (spine_row_id) REFERENCES public.spine_rows(id) ON DELETE SET NULL;


--
-- Name: evidence evidence_spine_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evidence
    ADD CONSTRAINT evidence_spine_version_id_fkey FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: ai_usage fk_ai_usage_crosswalk_job_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage
    ADD CONSTRAINT fk_ai_usage_crosswalk_job_id FOREIGN KEY (crosswalk_job_id) REFERENCES public.crosswalk_jobs(id) ON DELETE SET NULL;


--
-- Name: catalog_import_issues fk_catalog_import_issues_job_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_issues
    ADD CONSTRAINT fk_catalog_import_issues_job_id FOREIGN KEY (import_job_id) REFERENCES public.catalog_import_jobs(id) ON DELETE CASCADE;


--
-- Name: catalog_import_jobs fk_catalog_import_jobs_ack_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT fk_catalog_import_jobs_ack_by FOREIGN KEY (warnings_acknowledged_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalog_import_jobs fk_catalog_import_jobs_artifact; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT fk_catalog_import_jobs_artifact FOREIGN KEY (source_artifact_id, catalog_id) REFERENCES public.catalog_source_artifacts(id, catalog_id) ON DELETE RESTRICT;


--
-- Name: catalog_import_jobs fk_catalog_import_jobs_catalog_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT fk_catalog_import_jobs_catalog_id FOREIGN KEY (catalog_id) REFERENCES public.catalogs(id) ON DELETE RESTRICT;


--
-- Name: catalog_import_jobs fk_catalog_import_jobs_committed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT fk_catalog_import_jobs_committed_by FOREIGN KEY (committed_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalog_import_jobs fk_catalog_import_jobs_requested_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT fk_catalog_import_jobs_requested_by FOREIGN KEY (requested_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalog_import_jobs fk_catalog_import_jobs_version; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_import_jobs
    ADD CONSTRAINT fk_catalog_import_jobs_version FOREIGN KEY (catalog_version_id, catalog_id) REFERENCES public.catalog_versions(id, catalog_id) ON DELETE RESTRICT;


--
-- Name: catalog_items fk_catalog_items_import_job; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT fk_catalog_items_import_job FOREIGN KEY (import_job_id, catalog_version_id) REFERENCES public.catalog_import_jobs(id, catalog_version_id) ON DELETE RESTRICT;


--
-- Name: catalog_items fk_catalog_items_parent; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT fk_catalog_items_parent FOREIGN KEY (parent_item_id, catalog_version_id) REFERENCES public.catalog_items(id, catalog_version_id) ON DELETE RESTRICT;


--
-- Name: catalog_items fk_catalog_items_version; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT fk_catalog_items_version FOREIGN KEY (catalog_version_id, catalog_id) REFERENCES public.catalog_versions(id, catalog_id) ON DELETE RESTRICT;


--
-- Name: catalog_source_artifacts fk_catalog_source_artifacts_catalog_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_source_artifacts
    ADD CONSTRAINT fk_catalog_source_artifacts_catalog_id FOREIGN KEY (catalog_id) REFERENCES public.catalogs(id) ON DELETE RESTRICT;


--
-- Name: catalog_source_artifacts fk_catalog_source_artifacts_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_source_artifacts
    ADD CONSTRAINT fk_catalog_source_artifacts_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalog_versions fk_catalog_versions_activated_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT fk_catalog_versions_activated_by FOREIGN KEY (activated_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalog_versions fk_catalog_versions_catalog_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT fk_catalog_versions_catalog_id FOREIGN KEY (catalog_id) REFERENCES public.catalogs(id) ON DELETE RESTRICT;


--
-- Name: catalog_versions fk_catalog_versions_committed_import_job; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT fk_catalog_versions_committed_import_job FOREIGN KEY (committed_import_job_id, id) REFERENCES public.catalog_import_jobs(id, catalog_version_id) ON DELETE RESTRICT;


--
-- Name: catalog_versions fk_catalog_versions_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT fk_catalog_versions_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalog_versions fk_catalog_versions_superseded_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT fk_catalog_versions_superseded_by FOREIGN KEY (superseded_by_version_id, catalog_id) REFERENCES public.catalog_versions(id, catalog_id) ON DELETE RESTRICT;


--
-- Name: catalog_versions fk_catalog_versions_withdrawn_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_versions
    ADD CONSTRAINT fk_catalog_versions_withdrawn_by FOREIGN KEY (withdrawn_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: catalogs fk_catalogs_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalogs
    ADD CONSTRAINT fk_catalogs_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: concept_alignments fk_concept_alignments_catalog_item_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_catalog_item_id FOREIGN KEY (catalog_item_id) REFERENCES public.catalog_items(id) ON DELETE RESTRICT;


--
-- Name: concept_alignments fk_concept_alignments_crosswalk_job_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_crosswalk_job_id FOREIGN KEY (crosswalk_job_id) REFERENCES public.crosswalk_jobs(id) ON DELETE SET NULL;


--
-- Name: concept_alignments fk_concept_alignments_evidence_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_evidence_id FOREIGN KEY (evidence_id) REFERENCES public.evidence(id) ON DELETE SET NULL;


--
-- Name: concept_alignments fk_concept_alignments_introduced_in_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_introduced_in_version_id FOREIGN KEY (introduced_in_version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: concept_alignments fk_concept_alignments_lineage_alignment_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_lineage_alignment_id FOREIGN KEY (lineage_alignment_id) REFERENCES public.concept_alignments(id) ON DELETE SET NULL;


--
-- Name: concept_alignments fk_concept_alignments_reviewed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_reviewed_by FOREIGN KEY (reviewed_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: concept_alignments fk_concept_alignments_version_concept_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_alignments
    ADD CONSTRAINT fk_concept_alignments_version_concept_id FOREIGN KEY (version_concept_id) REFERENCES public.version_concepts(id) ON DELETE CASCADE;


--
-- Name: concept_members fk_concept_members_spine_row_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_members
    ADD CONSTRAINT fk_concept_members_spine_row_id FOREIGN KEY (spine_row_id) REFERENCES public.spine_rows(id) ON DELETE CASCADE;


--
-- Name: concept_members fk_concept_members_version_concept_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.concept_members
    ADD CONSTRAINT fk_concept_members_version_concept_id FOREIGN KEY (version_concept_id) REFERENCES public.version_concepts(id) ON DELETE CASCADE;


--
-- Name: cre_exports fk_cre_exports_exported_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cre_exports
    ADD CONSTRAINT fk_cre_exports_exported_by FOREIGN KEY (exported_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: cre_exports fk_cre_exports_spine_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cre_exports
    ADD CONSTRAINT fk_cre_exports_spine_id FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: cre_exports fk_cre_exports_spine_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cre_exports
    ADD CONSTRAINT fk_cre_exports_spine_version_id FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE CASCADE;


--
-- Name: crosswalk_jobs fk_crosswalk_jobs_requested_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crosswalk_jobs
    ADD CONSTRAINT fk_crosswalk_jobs_requested_by FOREIGN KEY (requested_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: crosswalk_jobs fk_crosswalk_jobs_spine_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crosswalk_jobs
    ADD CONSTRAINT fk_crosswalk_jobs_spine_id FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: crosswalk_jobs fk_crosswalk_jobs_spine_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.crosswalk_jobs
    ADD CONSTRAINT fk_crosswalk_jobs_spine_version_id FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE CASCADE;


--
-- Name: evidence fk_evidence_created_by_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.evidence
    ADD CONSTRAINT fk_evidence_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: generation_reasoning_chunks fk_generation_reasoning_chunks_job_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_reasoning_chunks
    ADD CONSTRAINT fk_generation_reasoning_chunks_job_id FOREIGN KEY (generation_job_id) REFERENCES public.generation_jobs(id) ON DELETE CASCADE;


--
-- Name: library_source_revisions fk_library_revisions_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.library_source_revisions
    ADD CONSTRAINT fk_library_revisions_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: library_source_revisions fk_library_revisions_source_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.library_source_revisions
    ADD CONSTRAINT fk_library_revisions_source_id FOREIGN KEY (library_source_id) REFERENCES public.library_sources(id) ON DELETE CASCADE;


--
-- Name: library_sources fk_library_sources_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.library_sources
    ADD CONSTRAINT fk_library_sources_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: spine_library_bindings fk_spine_library_bindings_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT fk_spine_library_bindings_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: spine_library_bindings fk_spine_library_bindings_revision_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT fk_spine_library_bindings_revision_id FOREIGN KEY (revision_id) REFERENCES public.library_source_revisions(id) ON DELETE RESTRICT;


--
-- Name: spine_library_bindings fk_spine_library_bindings_source_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT fk_spine_library_bindings_source_id FOREIGN KEY (library_source_id) REFERENCES public.library_sources(id) ON DELETE RESTRICT;


--
-- Name: spine_library_bindings fk_spine_library_bindings_spine_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT fk_spine_library_bindings_spine_id FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: spine_library_bindings fk_spine_library_bindings_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_library_bindings
    ADD CONSTRAINT fk_spine_library_bindings_version_id FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE CASCADE;


--
-- Name: spines fk_spines_current_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spines
    ADD CONSTRAINT fk_spines_current_version_id FOREIGN KEY (current_version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: usmo_registry fk_usmo_registry_imported_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry
    ADD CONSTRAINT fk_usmo_registry_imported_by FOREIGN KEY (imported_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: usmo_registry fk_usmo_registry_lifecycle_changed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry
    ADD CONSTRAINT fk_usmo_registry_lifecycle_changed_by FOREIGN KEY (lifecycle_changed_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: usmo_registry_replacements fk_usmo_registry_replacements_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_replacements
    ADD CONSTRAINT fk_usmo_registry_replacements_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: usmo_registry_replacements fk_usmo_registry_replacements_replacement; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_replacements
    ADD CONSTRAINT fk_usmo_registry_replacements_replacement FOREIGN KEY (replacement_usmo_registry_id) REFERENCES public.usmo_registry(id) ON DELETE RESTRICT;


--
-- Name: usmo_registry_replacements fk_usmo_registry_replacements_source; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_replacements
    ADD CONSTRAINT fk_usmo_registry_replacements_source FOREIGN KEY (source_usmo_registry_id) REFERENCES public.usmo_registry(id) ON DELETE RESTRICT;


--
-- Name: usmo_registry_revisions fk_usmo_registry_revisions_changed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_revisions
    ADD CONSTRAINT fk_usmo_registry_revisions_changed_by FOREIGN KEY (changed_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: usmo_registry_revisions fk_usmo_registry_revisions_usmo_registry_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.usmo_registry_revisions
    ADD CONSTRAINT fk_usmo_registry_revisions_usmo_registry_id FOREIGN KEY (usmo_registry_id) REFERENCES public.usmo_registry(id) ON DELETE RESTRICT;


--
-- Name: version_concepts fk_version_concepts_crosswalk_job_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT fk_version_concepts_crosswalk_job_id FOREIGN KEY (crosswalk_job_id) REFERENCES public.crosswalk_jobs(id) ON DELETE SET NULL;


--
-- Name: version_concepts fk_version_concepts_introduced_in_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT fk_version_concepts_introduced_in_version_id FOREIGN KEY (introduced_in_version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: version_concepts fk_version_concepts_lineage_concept_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT fk_version_concepts_lineage_concept_id FOREIGN KEY (lineage_concept_id) REFERENCES public.version_concepts(id) ON DELETE SET NULL;


--
-- Name: version_concepts fk_version_concepts_reviewed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT fk_version_concepts_reviewed_by FOREIGN KEY (reviewed_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: version_concepts fk_version_concepts_spine_version_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT fk_version_concepts_spine_version_id FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE CASCADE;


--
-- Name: version_concepts fk_version_concepts_usmo_registry_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.version_concepts
    ADD CONSTRAINT fk_version_concepts_usmo_registry_id FOREIGN KEY (usmo_registry_id) REFERENCES public.usmo_registry(id) ON DELETE RESTRICT;


--
-- Name: generation_jobs generation_jobs_requested_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_requested_by_fkey FOREIGN KEY (requested_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: generation_jobs generation_jobs_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: generation_jobs generation_jobs_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: mcp_oauth_codes mcp_oauth_codes_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_codes
    ADD CONSTRAINT mcp_oauth_codes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: mcp_oauth_refresh_tokens mcp_oauth_refresh_tokens_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_refresh_tokens
    ADD CONSTRAINT mcp_oauth_refresh_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: mcp_oauth_tokens mcp_oauth_tokens_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mcp_oauth_tokens
    ADD CONSTRAINT mcp_oauth_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: publication_records publication_records_published_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_records
    ADD CONSTRAINT publication_records_published_by_fkey FOREIGN KEY (published_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: publication_records publication_records_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_records
    ADD CONSTRAINT publication_records_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE RESTRICT;


--
-- Name: publication_records publication_records_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_records
    ADD CONSTRAINT publication_records_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.spine_versions(id) ON DELETE RESTRICT;


--
-- Name: review_comments review_comments_author_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.review_comments
    ADD CONSTRAINT review_comments_author_id_fkey FOREIGN KEY (author_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: review_comments review_comments_review_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.review_comments
    ADD CONSTRAINT review_comments_review_id_fkey FOREIGN KEY (review_id) REFERENCES public.reviews(id) ON DELETE CASCADE;


--
-- Name: review_comments review_comments_spine_row_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.review_comments
    ADD CONSTRAINT review_comments_spine_row_id_fkey FOREIGN KEY (spine_row_id) REFERENCES public.spine_rows(id) ON DELETE SET NULL;


--
-- Name: reviews reviews_reviewer_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_reviewer_id_fkey FOREIGN KEY (reviewer_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: reviews reviews_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: reviews reviews_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.spine_versions(id) ON DELETE RESTRICT;


--
-- Name: sources sources_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sources
    ADD CONSTRAINT sources_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: sources sources_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sources
    ADD CONSTRAINT sources_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE RESTRICT;


--
-- Name: sources sources_spine_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sources
    ADD CONSTRAINT sources_spine_version_id_fkey FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE SET NULL;


--
-- Name: spine_enrichment_batch spine_enrichment_batch_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_batch
    ADD CONSTRAINT spine_enrichment_batch_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: spine_enrichment_log spine_enrichment_log_enrichment_batch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_log
    ADD CONSTRAINT spine_enrichment_log_enrichment_batch_id_fkey FOREIGN KEY (enrichment_batch_id) REFERENCES public.spine_enrichment_batch(id) ON DELETE SET NULL;


--
-- Name: spine_enrichment_log spine_enrichment_log_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_log
    ADD CONSTRAINT spine_enrichment_log_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: spine_enrichment_log spine_enrichment_log_spine_row_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_enrichment_log
    ADD CONSTRAINT spine_enrichment_log_spine_row_id_fkey FOREIGN KEY (spine_row_id) REFERENCES public.spine_rows(id) ON DELETE SET NULL;


--
-- Name: spine_rows spine_rows_spine_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_rows
    ADD CONSTRAINT spine_rows_spine_version_id_fkey FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE CASCADE;


--
-- Name: spine_unpack_sessions spine_unpack_sessions_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_unpack_sessions
    ADD CONSTRAINT spine_unpack_sessions_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: spine_unpack_sessions spine_unpack_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_unpack_sessions
    ADD CONSTRAINT spine_unpack_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: spine_unpack_sessions spine_unpack_sessions_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_unpack_sessions
    ADD CONSTRAINT spine_unpack_sessions_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.spine_versions(id) ON DELETE CASCADE;


--
-- Name: spine_version_evidence spine_version_evidence_evidence_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_version_evidence
    ADD CONSTRAINT spine_version_evidence_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES public.evidence(id) ON DELETE RESTRICT;


--
-- Name: spine_version_evidence spine_version_evidence_spine_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_version_evidence
    ADD CONSTRAINT spine_version_evidence_spine_version_id_fkey FOREIGN KEY (spine_version_id) REFERENCES public.spine_versions(id) ON DELETE RESTRICT;


--
-- Name: spine_versions spine_versions_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_versions
    ADD CONSTRAINT spine_versions_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: spine_versions spine_versions_spine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spine_versions
    ADD CONSTRAINT spine_versions_spine_id_fkey FOREIGN KEY (spine_id) REFERENCES public.spines(id) ON DELETE CASCADE;


--
-- Name: spines spines_assigned_sme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spines
    ADD CONSTRAINT spines_assigned_sme_id_fkey FOREIGN KEY (assigned_sme_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: spines spines_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.spines
    ADD CONSTRAINT spines_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: standards_extract_cache standards_extract_cache_page_cache_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.standards_extract_cache
    ADD CONSTRAINT standards_extract_cache_page_cache_id_fkey FOREIGN KEY (page_cache_id) REFERENCES public.standards_page_cache(id) ON DELETE CASCADE;


--
-- Name: taxonomy taxonomy_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.taxonomy
    ADD CONSTRAINT taxonomy_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.taxonomy(id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--

\unrestrict mYWRRSVeICGkbXASickcpf0gmtIP28pnqLynxNP47bo7bI8zF9x9bphk4nccMWN

