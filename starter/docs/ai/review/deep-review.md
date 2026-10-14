# Deep Review (Advanced Agnostic Review)

The deep review is the high-risk option. It builds on the core 2-pass review by adding a risk-scoping pass before the broad review, a dedicated security sub-pass, and an explicit human-escalation rule on any Critical finding.

Use this when the 5-question selector in `docs/ai/review/README.md` routes you here, or whenever you judge the change warrants it. When in doubt, use the deep review — the cost is a longer session, not a worse outcome.

Like the core review, this runs in any chat session and requires no tooling. Add the changed files, the diff, `docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md` to context before starting.

---

The core review Operating Contract and the shared safe-diagnostics rule in `docs/ai/safety-rules.md` apply to every pass, including risk scoping and the security sub-pass. Read-only security review does not authorize credential inspection.

## Pass 0 — Risk Scoping

Run this before anything else. Its purpose is to tell you and the AI which areas of the review require the most scrutiny, based on what the change actually touches.

**Prompt**:

```
Before we begin the review, scope the risk. I am providing the diff and the project's ai-kit.yaml.

Answer the following:

1. Which paths in the diff match any glob in ai-kit.yaml sensitive_paths?
   List each matched path and the matching glob. If none match, say so explicitly.

2. Which paths in the diff match any entry in ai-kit.yaml review_escalators?
   List each match. If a review_escalator is triggered, flag it — this change requires deep
   review and may require a human reviewer regardless of what the review finds.

3. Does the diff touch any of the following high-attention areas?
   - Authentication or authorization logic
   - Cryptographic operations (key generation, signing, hashing, encryption/decryption)
   - Session or token management
   - Data export, serialization, or deserialization of external input
   - Database migrations or schema changes
   - Infrastructure configuration (environment variables, deployment manifests, secrets management)
   Flag each that applies.

4. What is the blast radius? Estimate: how many callers, services, or data records could be affected
   if this change has a defect? Use small / medium / large / unknown.

Produce a one-paragraph risk summary and list any review_escalators that were triggered.
```

If any `review_escalators` entry is triggered, note it in the findings at the end. The escalator list is configured by the team in `docs/ai/ai-kit.yaml` — its entries represent paths or conditions the team has designated for elevated scrutiny.

---

## Pass 1 — Broad Structured Review

Run the same Pass 1 prompt from `docs/ai/review/core-review.md`, with the risk-scoping output visible in context so the AI can apply additional scrutiny to the flagged areas.

---

## Pass 2 — Adversarial Self-Check

Run the same Pass 2 prompt from `docs/ai/review/core-review.md`.

---

## Pass 3 — Security Sub-Pass

Run this after Pass 2. It focuses exclusively on security properties. If the risk-scoping pass flagged specific high-attention areas, name them explicitly when you run this prompt.

**Prompt**:

```
Now perform a dedicated security review of the same diff. You are not re-running the general review
— focus only on security properties. For each of the following categories, state CLEAR, CONCERN,
or FINDING, with one sentence of explanation. If the category does not apply to this change,
state NOT_APPLICABLE.

Categories:

1. Authorization
   Does the change enforce that the caller has permission to perform the action?
   Look for missing ownership checks, privilege escalation paths, and reliance on caller-supplied
   identity without verification.

2. Injection
   Does the change construct queries, commands, shell invocations, or templates from external input
   without safe parameterization or escaping?

3. Secrets handling
   Does the change introduce, log, transmit, or store secrets (API keys, tokens, passwords, private
   keys, certificates) in a way that could expose them? Check for hardcoding, debug logging of
   credential variables, and transmission over unencrypted channels.

4. Cryptographic correctness
   Does the change use cryptographic primitives correctly? Flag incorrect algorithms, weak key
   lengths, reused IVs, non-constant-time comparisons, or any homebrew cryptographic logic.

5. Data exposure
   Does the change include regulated or sensitive data in logs, error messages, API responses, or
   exported files in a way that exceeds what is necessary? Check against sensitive_paths in
   ai-kit.yaml.

6. Input validation
   Does the change validate and bound all external input before use? Include HTTP parameters, file
   paths, file sizes, queue message payloads, and CLI arguments. Flag anything that flows from
   outside the trust boundary without validation.

For each CONCERN or FINDING, produce a full finding using the shape from review-rubric.md:
  severity / location / why_it_matters / suggested_fix

End with: NO_CRITICAL_FINDINGS or CRITICAL_FINDINGS_PRESENT.
```

---

## Critical Finding Rule

If any pass — Pass 0 risk scoping, Pass 1 broad review, Pass 2 adversarial check, or Pass 3 security sub-pass — produces a Critical finding, stop immediately.

Do not apply the change. Do not merge. Do not attempt to remediate the Critical finding with AI assistance alone. Escalate to a human with the appropriate expertise before any further action. Critical security issues require human analysis and sign-off.

---

## Final Consolidated Findings

After all passes are complete, produce a single consolidated findings list combining confirmed findings from all passes. Apply the gates from `docs/ai/review/review-rubric.md`.

---

## When Teams with CI Should Consider the Archived System Instead

If your team is already operating on Anthropic, has a CI runner configured with the necessary secrets, and wants automated gating rather than editor-side review, the archived 4-pass system at `archive/anthropic-review-system/` provides a CI-integrated, provider-bound option with 491 passing tests from before the reboot. That system imposes Python, Docker, and Anthropic API dependencies that the agnostic kit cannot assume — which is why it is archived rather than primary. See `archive/anthropic-review-system/ARCHIVE-NOTE.md` for setup guidance.
