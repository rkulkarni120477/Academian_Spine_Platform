# Research brief: Existing Spine application discovery

## Approved questions

1. What modules, screens/pages, API endpoints, business rules, workflows, background jobs, integrations, and data models exist in the read-only Spine application?
2. What user, role, permission, and authentication mechanisms exist, and what is evidenced about carrying them forward without exposing personal identifiers?
3. How does each evidenced feature map to the requested target structure, and should it be copied, adapted, or redesigned?
4. Which behaviors, requirements, or source artifacts are ambiguous, apparently dead, incomplete, or not verifiable, and which decisions need the user's direction?
5. What are the existing architecture's strengths, weaknesses, and security risks, and what evidence should inform the new architecture?

## Sources and boundaries

- Primary code source: `Reference Code/stride-cre-spine-builder/`, read-only.
- Calling requirements: `docs/Spine-Platform-PRD.md`.
- Use local sources only. Do not inspect prior reports or other planning material.
- Do not reproduce credential values or personal account identifiers. Report credential presence and rotation advice without values.
- Pin source citations to reference repository commit `5d01a5b54ed8930022f04965188679d63a1101aa`.
- Target plans are constrained by the user's requested Next.js, FastAPI, PostgreSQL, LangGraph, Bedrock, AgentCore, Docker, multi-tenancy, and human-approval requirements.

## Method

Map source locations, independently inspect representative implementation and tests for each product area, enumerate route declarations and frontend routes, inspect schema/migrations and job/integration code, and compare the evidence with the calling requirements. Keep unverified or incomplete items open rather than infer behavior.
