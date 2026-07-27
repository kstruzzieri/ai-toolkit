# Pack: Platform Audit

Use this pack to explain how an implemented platform works and identify evidence-backed architectural, security, data, and testing gaps. The audit is read-only.

---

## Inputs

- **Scope**: repository, platform area, service group, or question to audit.
- **Audience**: maintainers, operators, security reviewers, or leadership.
- **Depth**: inventory, focused subsystem audit, or full platform review.

## Required context

Complete this preflight before opening any deployment, source, configuration, or runtime input:

1. Read `docs/ai/PROJECT-CONTEXT.md`, `docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md`.
2. Inspect `sensitive_paths` in `docs/ai/ai-kit.yaml` and classify the data in every prospective input.
3. If an input contains or may expose secrets, regulated data, or client-owned data, stop and escalate without opening, reading, or transmitting it.

Only after the preflight, open the minimum necessary inputs:

4. Repository guidance, architecture decisions, and service READMEs.
5. Build manifests, dependency locks, deployment configuration, and runtime entry points.
6. API contracts, message schemas, database definitions, migrations, and infrastructure configuration.
7. Tests, CI workflows, coverage reports, security configuration, and operational checks.
8. Current source code for every claim that cannot be established from configuration alone.

## Prompt

```text
Perform a read-only audit of the requested platform scope. Do not implement fixes or modify external systems.

Scope: {{ repository, platform area, service group, or question to audit }}
Audience: {{ maintainers, operators, security reviewers, or leadership }}
Depth: {{ inventory, focused subsystem audit, or full platform review }}

Before opening any deployment, source, configuration, or runtime input, complete this safety preflight:
1. Read `docs/ai/PROJECT-CONTEXT.md`, `docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md`.
2. Inspect `sensitive_paths` in `docs/ai/ai-kit.yaml` and classify the data in every prospective input.
3. If an input contains or may expose secrets, regulated data, or client-owned data, stop and escalate without opening, reading, or transmitting it.
Only after this preflight may you open the minimum necessary deployment, source, configuration, or runtime inputs.

Trace behavior from runtime entry points through callers, services, data stores, and external integrations. Treat documentation as a claim until implementation or configuration confirms it. Cite every material claim with an exact file path and line number or tight symbol location.

Produce these sections:
1. Purpose and users: what the platform does, who uses it, and its supported operating modes.
2. Service inventory: service/module, responsibility, language, framework, important libraries, entry point, interfaces, and dependencies.
3. Architecture and data flow: request, event, batch, and background-job paths; include a compact diagram only when it clarifies three or more relationships.
4. Data stores: databases, queues, caches, object stores, schemas, migrations, ownership, and retention controls that are actually present.
5. Security controls: authentication, authorization, secrets, encryption, validation, isolation, audit logging, and dependency controls. Separate implemented controls from documented intentions.
6. Tests and CI: unit, integration, end-to-end, migration, security, and deployment checks, including observable coverage gaps.
7. Risks and gaps: evidence-backed failure modes or missing controls, ranked by impact and likelihood.
8. Unknowns and confidence: facts that cannot be established from the available repository evidence and what would resolve them.

Do not infer deployed topology, production configuration, coverage percentages, or security guarantees without evidence. Say unknown when the repository cannot prove a claim.
```

## Expected output

- An evidence-cited platform map and service inventory.
- Clear separation between implementation, documentation claims, and unknowns.
- Ranked risks tied to specific files, flows, and consequences.
- Confidence notes that explain the limits of repository-only inspection.

## Verification steps

1. Confirm every inventory item has a source citation.
2. Cross-check documented services against manifests, entry points, and deployment files.
3. Trace at least one real path through each in-scope service before describing its role.
4. Verify that security and test claims point to executable code or configuration.
5. Confirm `git status` is unchanged by the audit.

## Escalation triggers

- The requested scope contains or may expose secrets, regulated data, or client-owned data — stop before opening it.
- The audit identifies an active exploitable vulnerability.
- Production-only facts are required but no authorized runtime or observability source is available.
- The requested scope crosses repositories or teams whose contracts are unavailable.
- A material claim remains ambiguous enough to change the audit conclusion.
