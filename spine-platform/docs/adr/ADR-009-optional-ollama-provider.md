# ADR-009: Optional Ollama provider for the admin input generator

- **Status:** Accepted by user on 2026-12-28 (Ollama as the optional non-Bedrock provider, admin input generator only). This is the exception to the Bedrock-only rule in ADR-005 and ADR-008.
- **Decision owner:** Product owner and architecture

## Context

The reference application's admin input generator supports an optional OpenAI provider, but its package is not in the reference requirements. The user keeps the input generator. The target stack requires Bedrock for model inference, so the user chose a non-Bedrock alternative: Ollama.

## Decision

Keep the admin input generator's provider interface. Bedrock is the default provider. Ollama is an optional provider, enabled only by configuration, and is available only to the admin input generator. The OpenAI provider is not carried forward.

The Ollama provider must:

- Run as a configured endpoint (a local or self-hosted Ollama server). It must not be reachable from the browser.
- Use the same typed input contract and mechanical validation as the Bedrock path.
- Keep its output non-persistent, as the reference generator is.
- Never receive tenant business data beyond what the admin enters into the generator. It must not read Spine rows, sources or evidence.
- Never be used by generation, crosswalk, review or any agent that writes business data.

## Consequences

- Adds a dependency on the Ollama client library and an endpoint setting in the backend configuration.
- Adds a second provider path to test. Tests must cover provider selection and that Ollama is absent from every other agent path.
- The reference OpenAI option is removed, which is a parity change the user should record.

## Alternatives considered

- **Bedrock only:** rejected by the user, who chose to keep an optional non-Bedrock provider.
- **Keep OpenAI:** not chosen. The user named Ollama.
