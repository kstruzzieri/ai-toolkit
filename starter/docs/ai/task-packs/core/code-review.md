# Pack: Code Review

Use this pack to run a structured AI-assisted code review on a diff or file. This pack is intentionally thin: the review checklist lives in `docs/ai/review/core-review.md`. Read that file first — this pack tells you when and how to invoke it, and when to escalate to a deep review.

---

## Inputs

- **Target**: the diff (output of `git diff` or a pull request diff) or the specific file to review.
- **Change summary**: one or two sentences describing what the change is supposed to do and why.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The full contents of `docs/ai/review/core-review.md`. This is the checklist the AI must follow.
2. The diff or file to review. Use `git diff HEAD` or `git diff main...HEAD` to produce it. Include the full diff — do not filter or abbreviate it.
3. The contents of `docs/ai/ai-kit.yaml` so the AI knows your sensitive paths and destructive command patterns.

---

## Prompt

```
You are performing a code review. Follow the checklist in the core-review document provided exactly — do not skip sections.

Change summary: {{ one or two sentences describing the change }}

Diff or file under review:
{{ paste the diff here }}

For each checklist item in core-review.md:
- State whether the change passes, fails, or is not applicable.
- For any failure, quote the relevant lines from the diff and explain the problem in one sentence.
- Do not suggest rewrites or refactors for style preferences alone; only flag items that are on the checklist.

At the end, provide a summary:
- Blocking issues: items that must be resolved before this change is merged.
- Non-blocking notes: observations that do not block merge but are worth tracking.
- Verdict: APPROVE, REQUEST_CHANGES, or NEEDS_HUMAN_REVIEW.

Return NEEDS_HUMAN_REVIEW if missing information prevents evaluating a concrete concern or
completing a required check from the diff and available context. Name what it prevented.
An unfilled template or absent optional specification alone does not block; disclose the
limitation. Do not mark an unresolved applicable check NOT_APPLICABLE. Apply the core
review's separate data-sensitivity and review-escalator gates as well.
```

---

## Expected output

A structured response organized by checklist section, followed by a summary with blocking issues, non-blocking notes, and a verdict. Each failure is backed by a quoted line from the diff.

A verdict of APPROVE means the AI found no blocking issues. It does not mean the change is correct — it means the checklist passed. Human judgment is still required before merging.

---

## Verification steps

1. Read the AI's findings alongside the diff yourself. Do not merge based solely on an APPROVE verdict.
2. For each blocking issue, apply the fix and re-run this pack on the updated diff.
3. Confirm that every path flagged as a concern is either addressed or has a documented reason for the exception.
4. If the change introduces new dependencies, verify them separately (package names, versions, known vulnerabilities) — the AI review checklist does not cover dependency vetting in depth.

---

## Escalation triggers

Stop and escalate to a deep review (run `advanced/architecture-review.md` or `advanced/security-check.md` as appropriate, or request a senior human reviewer) if:

- The diff touches paths listed in `docs/ai/ai-kit.yaml` `sensitive_paths`.
- The AI returns a verdict of NEEDS_HUMAN_REVIEW.
- The diff spans more than a few files or crosses multiple modules — changes at this scale carry higher systemic risk than a core pack review can safely cover.
- The change modifies authentication, authorization, session handling, encryption, or data export logic.
- The AI flags a blocking issue it cannot evaluate from the diff alone (e.g., a runtime behavior, a migration side effect, or an external API contract change).
