# Pack: Design API

Use this pack to draft an API contract before any implementation work begins. The contract covers endpoint or function signatures, request and response payloads, error model, and usage examples. A written contract reviewed by all consumers before coding starts prevents the most expensive class of integration bug: mismatched assumptions.

This pack is for interface design, not implementation. The output is a contract document, not code.

---

## Inputs

- **API name and purpose**: the name of the API (endpoint, service, module-level interface) and a one-sentence description of what it does.
- **Consumers**: who or what will call this API — other services, a frontend, a CLI tool, a background job. Be specific. The design must reflect the real callers' needs, not hypothetical ones.
- **Constraints**: any non-negotiable constraints on the design. Examples: must be REST, must match an existing naming convention, must be idempotent, must not break an existing client.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (sections 2, 5, and 6: architecture, conventions, and code standards). The AI must align the design with your existing patterns.
2. The contents of `docs/ai/ai-kit.yaml`. If the API will handle data that matches a `sensitive_paths` glob, the AI must know that before proposing a schema — it affects what fields may be returned, logged, or exposed in error messages.
3. Any existing API contracts or interface files that this new API must be consistent with. If the project already has an OpenAPI spec, a protobuf definition, or a type file, paste the relevant sections.
4. If there are known consumer requirements (e.g., a frontend component spec or a downstream service contract), paste them so the AI designs to the actual need.

---

## Prompt

```
You are designing an API contract. Do not write any implementation code. Produce only the contract.

API name: {{ name }}
Purpose: {{ one sentence }}
Consumers: {{ who calls this API }}
Constraints: {{ non-negotiable design constraints, or "none" }}

Using the project context, conventions, and any existing contracts provided, produce an API contract with the following sections:

1. Signatures: for each operation (endpoint, function, or method), provide:
   - The operation name and HTTP method + path (if REST), or function signature (if a module-level interface).
   - Request parameters: name, type, required/optional, and a one-sentence description of each.
   - Response schema: the fields returned on success, with types and descriptions.
   - Authentication and authorization: what credential the caller must present and what permission is required, even if the answer is "none."

2. Error model: list every error condition the API can return. For each error:
   - Error code or status: the HTTP status code, error enum value, or exception type.
   - Condition: the specific condition that produces this error.
   - Consumer action: what the caller should do when they receive this error.

3. Examples: for each operation, provide one request-response pair for the happy path and one for the most likely error path. Use realistic but non-sensitive values. Do not use placeholder values like "string" or "123" — use values that would actually appear in this system.

4. Contract constraints: state any invariants the API guarantees:
   - Idempotency: is the operation safe to retry?
   - Ordering: does the caller need to call operations in a specific sequence?
   - Side effects: what state does the operation change beyond its return value?
   - Versioning: how will breaking changes to this contract be communicated to consumers?

Do not include implementation details, code, or suggestions about how to build the API internally. Focus entirely on the contract that callers will depend on. If a constraint in the requirements conflicts with a convention in the project context, flag the conflict explicitly rather than silently resolving it.
```

---

## Expected output

A structured contract document with four labeled sections: Signatures, Error model, Examples, and Contract constraints.

- Signatures are complete: every field has a type, a required/optional flag, and a one-sentence description. No field is left as "TBD."
- The error model covers every condition a well-behaved caller needs to handle — not just the happy path.
- Examples use realistic values. A reader unfamiliar with the system can understand what a real request and response look like.
- Contract constraints are explicit about idempotency and side effects. "Unclear" is not an acceptable value for these fields.

If any section is incomplete or uses placeholder values, ask the AI to fill it in before treating the contract as reviewable.

---

## Verification steps

1. Review the Signatures section against the consumer requirements you provided. Confirm every consumer need is addressed by at least one operation. If a need is unaddressed, return to the AI with the gap identified.
2. Walk the Error model with a colleague who knows the consumer side. Confirm that every error a caller might receive has a documented action. Errors without a consumer action are unusable in practice.
3. Run the Examples by hand against any existing prototype or staging environment, if one exists. If the examples are inconsistent with actual system behavior, the contract needs revision before it is shared with consumers.
4. Check the Contract constraints section against `docs/ai/ai-kit.yaml` `sensitive_paths`. If any field in the response schema could contain sensitive data, confirm that the contract restricts access appropriately and that the field is not present in error messages or logs.
5. Share the draft contract with at least one consumer team before any implementation begins. Record any feedback and revise the contract before coding starts.

---

## Escalation triggers

Stop and involve a senior developer or architect before proceeding if:

- The contract changes or extends an existing public API that external consumers (outside the team or project) depend on — breaking changes to external contracts require a deprecation and migration plan that must be reviewed by a human before the design is finalized.
- Any field in the response schema would expose data matching a `docs/ai/ai-kit.yaml` `sensitive_paths` glob — this requires a data classification review and explicit sign-off before the contract is published.
- The AI's contract constraints section states that the operation is not idempotent and the operation mutates shared state — non-idempotent mutations are a class of correctness risk that the design should actively address rather than document away.
- The design requires a new dependency (an external service, a third-party SDK, or a new infrastructure component) that is not already in the project — dependencies of this kind require a separate evaluation before the contract commits to them.
- Consumer teams raise contradictory requirements during the review step — contradictory requirements cannot be resolved by the AI; a human facilitated decision is required before design continues.
