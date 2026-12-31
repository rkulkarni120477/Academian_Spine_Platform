# ADR-006: Human approval before agent business writes

- **Status:** Accepted by user requirement on 2026-12-28
- **Decision owner:** Product owner and review SMEs

## Context

The platform requires human approval for agent writes and destructive actions. The product invariants prohibit AI approval, publication and identifier minting. Agent-produced text and tool arguments are untrusted.

## Decision

Agents produce typed proposals only. A human approval record binds the actor, tenant, action, resource, expected revision and proposal hash. The authorized domain service commits only after rechecking approval, capability, tenant, current revision and lifecycle state. A changed or stale proposal requires a new approval. Approval and publish remain separate human actions.

Backend-owned job, audit and graph-checkpoint persistence may occur without a human approval because those records are deterministic system state, not agent-initiated business mutations. Agent tools have no direct database credentials or approve/publish/delete capability.

## Consequences

- Generated rows, concepts and alignments remain proposals until a human authorizes the exact change.
- Approval UI and durable proposal schema are required before agent write tools are enabled.
- Prompt injection or malformed model output cannot bypass service validation.
- Product review must confirm that internal system-state persistence is outside the intended approval gate.

## Alternatives considered

- **Rely on the model or MCP client to request confirmation:** rejected because the server must enforce authorization and approval.
- **Allow the agent to commit draft data and ask for approval later:** rejected because it mutates business state before human authorization.

