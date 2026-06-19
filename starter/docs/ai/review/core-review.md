# Core Review (2-Pass)

The core review is the default AI-assisted review for this kit. It is lean, tool-agnostic, and designed to run in any chat session. Use it for the majority of changes. For high-risk or complex changes, see `docs/ai/review/deep-review.md` and the 5-question selector in `docs/ai/review/README.md`.

This review runs in two passes in the same session. Do not skip Pass 2 — it is what makes the output reliable.

**Before you start**: add the changed files to your assistant's context along with the diff. The quality of the review depends on the AI having full visibility into the code being changed, not just the diff lines.

Also provide `docs/ai/safety-rules.md` and `docs/ai/ai-kit.yaml` as context. The AI needs to know your project's sensitive paths, destructive command patterns, and any configured review escalators.

---

## Pass 1 — Broad Structured Review

**Prompt**:

```
You are performing a structured code review. I am providing you with a diff (and optionally the full files it touches), the project safety rules, and the ai-kit.yaml manifest.

Review the change across the following six dimensions. For each dimension, state whether the change PASSES, FAILS, or is NOT_APPLICABLE. For every FAIL, quote the relevant lines from the diff and explain the problem in plain language in one or two sentences.

Dimensions:

1. Correctness
   Does the change do what the change summary says it does? Look for logic errors, off-by-one conditions,
   incorrect conditionals, missing null/boundary checks, and outcomes that differ from the stated intent.

2. Security
   Does the change introduce or worsen any of the following: injection risk (SQL, command, template),
   missing authorization check, secrets in code or logs, unsafe deserialization, open redirect,
   or data exposure beyond what is necessary? Check whether any path touched by the change appears
   in the sensitive_paths list in ai-kit.yaml.

3. Error handling and edge cases
   Does the change handle errors explicitly, or does it swallow exceptions silently? Are error messages
   safe to surface to external callers? Does the change behave correctly at boundaries (empty input,
   zero, maximum value, missing optional fields)?

4. Tests
   Does the change include tests for its new behavior? Do the tests cover the failure paths and edge
   cases that matter, not just the happy path? If tests are absent, is there a stated reason?

5. Readability
   Can a reader unfamiliar with this code understand what the change does within a few minutes? Flag
   names, functions, or sections that require significant effort to parse — not style preferences,
   but genuine comprehension barriers.

6. Obvious performance
   Does the change introduce an obvious performance problem visible from the diff: an N+1 query,
   an unbounded loop over user-supplied input, loading a large resource inside a hot path? Do not
   speculate about performance that requires profiling.

After the per-dimension evaluation, produce a findings list using the shape from docs/ai/review/review-rubric.md:
  severity / location / why_it_matters / suggested_fix

If there are no findings, say so explicitly.

Change summary: [insert one or two sentences]

Diff:
[paste diff here]
```

---

## Pass 2 — Adversarial Self-Check

Run Pass 2 immediately after Pass 1, in the same session, before acting on any findings.

**Prompt**:

```
Now challenge your own Pass 1 findings. For each finding you produced:

1. Is the quoted location actually in the diff, or did you hallucinate or misattribute it? Confirm
   the file path and line number exist.
2. Is the described problem present in the actual code, or is it a false positive caused by missing
   context (a function defined elsewhere, a caller that validates input upstream, a framework
   behavior you may have misread)?
3. Did you miss anything? Specifically revisit: authorization checks (are they present but not
   obvious?), error handling on external calls (are failures silently ignored?), and any path in
   ai-kit.yaml sensitive_paths that is touched by the diff.

For each finding, state: CONFIRMED, RETRACTED (with reason), or REVISED (with updated description).
For any new finding you identify in this pass, add it to the list with the full finding shape.

Produce a final consolidated findings list — only confirmed and revised findings, using the
severity/location/why_it_matters/suggested_fix shape. Mark the overall verdict:
APPROVE, REQUEST_CHANGES, or NEEDS_HUMAN_REVIEW.

Return NEEDS_HUMAN_REVIEW if any finding could not be fully evaluated from the diff and context
provided, or if any path touched by the change matches a review_escalators entry in ai-kit.yaml.
```

---

## Gate

Apply the severity gates from `docs/ai/review/review-rubric.md` to the final consolidated findings list. Critical and High findings block merge. Medium findings require tracking. Low findings are informational.

A verdict of APPROVE means the AI found no blocking issues after both passes. It does not certify the change is correct — human judgment is still required before merging. You are responsible for what you commit.

## Escalation Triggers

Stop and escalate to a deep review (`docs/ai/review/deep-review.md`,
`docs/ai/task-packs/advanced/architecture-review.md`, or
`docs/ai/task-packs/advanced/security-check.md`, as appropriate) if:

- The diff touches paths listed in `docs/ai/ai-kit.yaml` `sensitive_paths`.
- The final verdict is NEEDS_HUMAN_REVIEW.
- The diff spans more than a few files or crosses multiple modules.
- The change modifies authentication, authorization, session handling, encryption, or data export logic.
- A blocking issue cannot be evaluated from the diff and provided context alone.
