---
title: "Academian Spine Platform: Architecture Spine"
template: arch-spine
label: "Architecture Spine"
version: 1.0.0
category: delivery
description: "Initiative architecture spine: stack, service seams, AD-n invariants and contract index."
status: draft
created: "2026-12-26"
updated: "2026-12-26"
view: offer
mode: freeform
sources:
  - docs/Spine-Platform-PRD.md
  - AGENTS.md
  - docs/project-history/research/spine-prd-vs-reference-code-2026-12-26/spine-prd-vs-reference-code.md
  - Reference Code/stride-cre-spine-builder (read-only evidence, commit 5d01a5b)
---

# Academian Spine Platform: Architecture Spine

## Table of Contents

- [Context and inherited invariants](#context-and-inherited-invariants)
- [Coupling radar](#coupling-radar)
- [Design paradigm and boundaries](#design-paradigm-and-boundaries)
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries)
- [Invariants and decisions](#invariants-and-decisions)
- [Consistency conventions](#consistency-conventions)
- [Stack](#stack)
- [Structural seed and operations](#structural-seed-and-operations)
- [Contract index](#contract-index)
- [Capability map](#capability-map)
- [Explicitly deferred decisions](#explicitly-deferred-decisions)
- [Open questions](#open-questions)

## Context and inherited invariants

<!-- open -->

The new build replaces the reference code's architecture and does not reuse its code. The reference code (`Reference Code/stride-cre-spine-builder`, commit 5d01a5b) is read-only evidence. Requirements come from the [Spine Platform PRD](../../../Spine-Platform-PRD.md). The PRD's hard invariants (section 8) carry over unless a decision below overrides them.

Inherited from the PRD, to confirm:

- The 14-column national Spine contract is never changed.
- Authoritative data (USMO registry, catalogs) stays separate from version-scoped proposed data (concepts, alignments).
- AI selects from application-supplied candidates and never mints IDs or URIs.
- AI never approves or publishes.
- Export layout lives in a versioned profile, not code.
- Bedrock is the only AI provider.

No parent `arch-enterprise` exists, and there is no initiative ticket.

## Coupling radar

<!-- settled out: no initiative ticket or multi-epic `Saved for this epic` notes; the PRD is one product. -->

## Design paradigm and boundaries

<!-- open -->

Three layers, each in its own top-level folder:

- `frontend/`: React with Next.js, the presentation layer.
- `backend/`: Python FastAPI, with agent logic built on LangChain, LangGraph, and LangSmith.
- Database: PostgreSQL.

To settle: module boundaries inside `backend/`, which entities each module owns (USMO registry, catalogs, spines and versions, reviews, sources and evidence, export, MCP, and the K12 generator), and the auth, tenancy, and audit backbone.

## AI and probabilistic boundaries

No AI boundary beyond the PRD's inherited invariants (see Context). The product owner confirmed no further AI boundary is defined. AI works only inside the generation and crosswalk jobs, only over application-supplied candidates, and never approves or publishes. Deterministic code keeps authorization, state transitions, and the export contract. The spend cap is recorded under AD-8.

## Invariants and decisions

<!-- open -->

### AD-1 — Three-layer split with a Next.js frontend and a FastAPI backend [ADOPTED]

- **Binds:** all
- **Prevents:** logic in the frontend that bypasses backend authorization and validation
- **Rule:** the frontend calls only the backend HTTP API. Business rules and authorization live in `backend/`.
- **Why:** chosen by the product owner.

### AD-2 — PostgreSQL as the system of record, locally hosted for now [ADOPTED]

- **Binds:** all
- **Prevents:** a second, divergent store of record (SQLite was considered and set aside)
- **Rule:** PostgreSQL holds all authoritative and versioned data. Binary files and exports go to object storage, not the database. For now PostgreSQL runs on the developer's machine. It is not shared, not reachable from EC2, and not backed up by the platform. Production hosting is deferred (see Explicitly deferred decisions and Open questions).
- **Why:** chosen by the product owner. Matches PRD invariant 5. Supports the row-locking job claims the PRD requires. The local choice is an interim decision; see Explicitly deferred decisions.

### AD-3 — AWS Bedrock as the only AI provider [ADOPTED]

- **Binds:** all
- **Prevents:** provider-specific calls scattered through the code
- **Rule:** all model calls go through one provider adapter. Model IDs live in configuration, not in code. The API key comes from `.env` and is never committed.
- **Why:** chosen by the product owner. Matches PRD invariant 5.

### AD-4 — EC2 with Docker as the deployment target [ADOPTED]

- **Binds:** all
- **Prevents:** Lambda, SQS, and container-orchestration services the reference code uses but ADR-001 excluded
- **Rule:** the frontend, backend API, and background workers run as Docker containers on EC2 instances. Instances require IMDSv2 (PRD NFR-SEC-07).
- **Why:** chosen by the product owner. Keeps the operational surface small, and matches the reference code's EC2 Docker Compose setup.

### AD-5 — Three security and delivery gates before any deployment [ADOPTED]

- **Binds:** all
- **Prevents:** shipping the three high-severity gaps the reference code carries (PRD F-01, F-02, F-03)
- **Rule:**
  - The dev identity bridge is disabled in every environment reachable from the internet (F-01).
  - Every fetch path, including the crawler, enforces a public-address check before connecting (F-02).
  - CI runs tests, lint, and type checks, and a failure blocks every deploy stage (F-03).
- **Why:** chosen by the product owner as required for the new build.

### AD-6 — K12 spine generator in scope [ADOPTED]

- **Binds:** E-K12 (generation)
- **Prevents:** a generation kind the schema cannot represent
- **Rule:** spines carry a generation kind. Both `legacy-v1` (14-column) and `k12-usmo-v2` are supported. The 14-column national contract applies only to `legacy-v1` output and is never changed.
- **Why:** chosen by the product owner.

### AD-7 — P8 standards crosswalk to be built for the new platform [ADOPTED]

- **Binds:** crosswalk capability
- **Prevents:** shipping the P8 capability without its prompt versioning, job tracking, or candidate-only constraint
- **Rule:** the standards crosswalk generates alignments only from catalog candidates the application supplies, pins its prompt by checksum, and tracks each run as a job with per-chunk results. It never approves an alignment.
- **Why:** chosen by the product owner. The reference code's implementation is evidence of intent, not a source to copy. Its completeness is not verified.

### AD-8 — Bedrock spend cap of $2 [ADOPTED, single cap confirmed]

- **Binds:** all AI calls (generation and crosswalk)
- **Prevents:** unbounded model spend from generation or crosswalk runs
- **Rule:** total Bedrock spend is capped at $2. No period is set, so the cap applies as one total until a period is defined. The circuit breaker stops new AI calls once the cap is reached and reports it to the user. Work that was already queued is not silently dropped.
- **Why:** chosen by the product owner. Confirmed as one cap of $2 with no period. No per-job or per-day limits were given, so none are set.

## Consistency conventions

<!-- open -->

## Stack

<!-- open -->

Chosen by the product owner: React with Next.js, Python FastAPI, LangChain, LangGraph, LangSmith, PostgreSQL, and AWS Bedrock. Versions are not yet pinned. They must be verified against current releases before this section is final.

## Structural seed and operations

<!-- open -->

- **Deployment:** EC2 instances running Docker containers for the frontend, the FastAPI API, and background workers (AD-4).
- **Database:** PostgreSQL on the developer's machine (AD-2). It cannot serve the EC2 deployment (AD-4). See Open questions.
- **Cost:** a single $2 Bedrock cap (AD-8).
- **Not set:** eval gates for generation and crosswalk output, and recovery time and data-loss targets. Both are deferred below.

## Contract index

<!-- open -->

## Capability map

<!-- settled out: no initiative ticket drove this run; epics do not exist yet. -->

## Explicitly deferred decisions

<!-- open -->

- **Production PostgreSQL hosting** (managed service or self-run on EC2): deferred from AD-2. Revisit before any production launch. Trigger: first production deployment plan.
- **Eval quality gates** for generation and crosswalk output: no bar set for now. Revisit before release. Trigger: first release candidate. Note: without a gate, release quality is unmeasured.
- **Recovery targets** (RTO and RPO) and backup retention: no targets set for now. The PRD requirement NFR-REL-02 stays unmet until these are set. Revisit before production. Trigger: production launch decision.
- **Per-job and per-day Bedrock caps:** not set. Only the single $2 cap is recorded (AD-8). Revisit if you want finer limits. Trigger: any request for per-run or per-day limits.

## Open questions

<!-- open -->

1. **Production database (blocking for deployment):** a database on a developer machine cannot serve an app running on EC2. Before the first deployment, choose one: a PostgreSQL container on the EC2 host, or a managed service such as RDS. Each has different backup and recovery ownership.
2. **Remaining sections:** consistency conventions, the contract index, and the Stack versions are still open. Stack versions must be verified against current releases before the document is final.
