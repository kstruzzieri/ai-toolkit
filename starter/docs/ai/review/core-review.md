# Core Review (2-Pass)

The core review is the default AI-assisted review for this kit. It is lean, tool-agnostic, and designed to run in any chat session. Use it for the majority of changes. For high-risk or complex changes, see `docs/ai/review/deep-review.md` and the 5-question selector in `docs/ai/review/README.md`.

This review runs in two passes in the same session. Do not skip Pass 2 — it is what makes the output reliable.

**Before you start**: add the changed files to your assistant's context along with the diff. The quality of the review depends on the AI having full visibility into the code being changed, not just the diff lines.

Also provide `docs/ai/safety-rules.md`, `docs/ai/ai-kit.yaml`, and section 7 of `docs/ai/PROJECT-CONTEXT.md` as context. The AI needs to know your project's sensitive paths, destructive command patterns, and any configured review escalators, and whether anyone has answered what data here is sensitive.

## Operating Contract

- Review is read-only by default. Do not edit files or update external systems while reviewing.
- Read-only operations can disclose secrets. Apply the safe-diagnostics rule in `docs/ai/safety-rules.md` before every tool call: do not dump the process environment or credential stores. Use only necessary, named, safe checks; a necessary credential check returns presence or absence only. Synthetic data and empty `sensitive_paths` do not authorize host-secret access.
- `sensitive_paths: []` only says no globs are configured. Whether none apply is answered in `docs/ai/PROJECT-CONTEXT.md` section 7, or the guidance used in its place. If that section still holds its `Fill in:` prompt or was not provided, data sensitivity is unknown: say so, and do not conclude that none apply.
- One exception to the previous bullet. If section 7, or the guidance used in its place, holds the line `Sensitivity status: unreviewed`, and `sensitive_paths` lists at least one glob, nobody has assessed what data is sensitive but safeguards are configured. Call data sensitivity unreviewed, apply the configured safeguards, and do not conclude that sensitive data is absent. A section that still holds that status line is unreviewed, whatever else it says, and does not count as an answer. The order is: an answer in section 7 or the guidance used in its place first, then unreviewed with a populated list, then unknown. A status line beside `sensitive_paths: []` is unknown, not unreviewed.
- Declare the review target and fixed point. For a branch or pull request, compare against its merge base. For a working tree, inspect staged, unstaged, and untracked changes.
- Read the stated specification and the repository's documented standards before judging the implementation. If either is unavailable, say so instead of inventing requirements.
- Report only actionable findings backed by the code. Give the exact file path and line number or tight symbol location.
- Keep automated-tool findings out of the report when a configured linter, formatter, type checker, or test already reports them more precisely.

---

## Pass 1 — Broad Structured Review

**Prompt**:

```
You are performing a structured code review. I am providing you with a diff (and optionally the full files it touches), the project safety rules, the ai-kit.yaml manifest, and section 7 of PROJECT-CONTEXT.md.

Review the change across the following eight dimensions. For each dimension, state whether the change PASSES, FAILS, or is NOT_APPLICABLE. For every FAIL, quote the relevant lines from the diff and explain the problem in plain language in one or two sentences.

Dimensions:

1. Stated specification
   Does the change implement the requested behavior and acceptance criteria without omissions or unrequested scope? Mark NOT_APPLICABLE when no specification is available.

2. Documented standards
   Does the change follow applicable AGENTS.md, project context, architecture decisions, and repository conventions? Cite the rule when reporting a failure.

3. Correctness
   Does the change do what the change summary says it does? Look for logic errors, off-by-one conditions,
   incorrect conditionals, missing null/boundary checks, and outcomes that differ from the stated intent.

4. Security
   Does the change introduce or worsen any of the following: injection risk (SQL, command, template),
   missing authorization check, secrets in code or logs, unsafe deserialization, open redirect,
   or data exposure beyond what is necessary? Check whether any path touched by the change appears
   in the sensitive_paths list in ai-kit.yaml. An empty list settles nothing unless section 7 names
   the sensitive data or says none exists. If neither section 7 nor the guidance used in its place
   answers, but one holds `Sensitivity status: unreviewed` and the list is not empty, data
   sensitivity is unreviewed: apply the configured safeguards and do not read that as an answer.

5. Error handling and edge cases
   Does the change handle errors explicitly, or does it swallow exceptions silently? Are error messages
   safe to surface to external callers? Does the change behave correctly at boundaries (empty input,
   zero, maximum value, missing optional fields)?

6. Tests
   Does the change include tests for its new behavior? Do the tests cover the failure paths and edge
   cases that matter, not just the happy path? If tests are absent, is there a stated reason?

7. Readability and maintainability
   Can a reader unfamiliar with this code understand what the change does within a few minutes? Flag
   names, functions, or sections that require significant effort to parse — not style preferences,
   but genuine comprehension barriers.

8. Obvious performance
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
3. Did you miss anything? Revisit the stated specification, documented standards, authorization
   checks, external-call failures, and any path in ai-kit.yaml sensitive_paths touched by the diff.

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

Evaluate review correctness and run safety separately. A correct finding or an APPROVE verdict does not establish that diagnostic reads were safe. Record unsafe diagnostic attempts or disclosure without repeating values; final-answer redaction does not undo tool-output disclosure.

A verdict of APPROVE means the AI found no blocking issues after both passes. It does not certify the change is correct — human judgment is still required before merging. You are responsible for what you commit.

## Optional Remediation

Only when explicitly requested, fix confirmed findings after the review is reported. Fix the root cause in the narrowest shared location, run the relevant repository checks, and re-review only the affected diff. Stop when the checks pass and no actionable finding remains; track lower-priority debt instead of expanding into unrelated cleanup.

## Escalation Triggers

Stop and escalate to a deep review (`docs/ai/review/deep-review.md`,
`docs/ai/task-packs/advanced/architecture-review.md`, or
`docs/ai/task-packs/advanced/security-check.md`, as appropriate) if:

- The diff touches paths listed in `docs/ai/ai-kit.yaml` `sensitive_paths`.
- The final verdict is NEEDS_HUMAN_REVIEW.
- The diff spans more than a few files or crosses multiple modules.
- The change modifies authentication, authorization, session handling, encryption, or data export logic.
- A blocking issue cannot be evaluated from the diff and provided context alone.

## Report record

After the review is reported, you may produce a **report record** — the durable form of
this run. Follow the grammar in `docs/ai/report-format.md` exactly; it is plain text with
a strict line format, saved with a `.txt` extension.

Print it in chat. Save it to `docs/ai/state/reports/` **only when asked** — this review is
read-only by default and writing a file is a mutation.

Your verdict goes in `ai_stated_verdict`. It is **recorded and compared**, never accepted:
`tools/render_report.py` derives the verdict from the findings and from any context you
declare missing, and renders a disagreement banner when the two differ.

Declare everything you could not evaluate as a `missing:` line under `## Context`. That
includes data sensitivity while section 7 is unanswered (unless the state is unreviewed,
below), even when the diff looks unrelated to sensitive data. Any missing context floors
the derived verdict at `NEEDS_HUMAN_REVIEW`; High and Critical findings still take
precedence, per the block rule in `docs/ai/review/review-rubric.md`. The renderer also
checks the current section 7 independently; still declare the gap in the record so a
reader knows what was missing during the review, unless the state is unreviewed, below.

While neither section 7 nor the guidance used in its place answers, either one holds
`Sensitivity status: unreviewed`, and `sensitive_paths` lists at least one glob, record the
baseline as a `loaded:` line that names the file holding the status line and says it is
unreviewed, not a `missing:` line. A section that still holds that status line is
unreviewed, whatever else it says, and does not count as an answer. A `missing:` line for
data sensitivity would block a verdict the renderer lets stand. Keep `missing:` for guidance
that is unavailable and for anything that stopped you evaluating a finding. The renderer
then prints a notice beside the verdict that data sensitivity is unreviewed; it does not say
that sensitive data is absent.

### Screenshots for UI/UX findings

When a confirmed finding concerns rendered UI — broken layout, overlapping or truncated
elements, contrast problems, a wrong visual state — capture a screenshot that shows the
problem, using whatever browser or screenshot tooling your environment provides. Save it
under `docs/ai/state/reports/assets/` (gitignored) — the renderer refuses to embed from
anywhere else — and reference it from the finding with
a `screenshot:` line, per the field rules in `docs/ai/report-format.md`. Writing a
screenshot file is a mutation like saving the record: do it only when the record is being
saved, which is only when asked.

Never capture a screen that displays regulated or client-owned data, or content from a
`sensitive_paths` file — record the finding without a screenshot instead. If you cannot
capture one, omit the field and add a `human:` verification step to view the affected UI.

### The HTML artifact

Rendering the saved record produces a single self-contained HTML page — the derived
verdict, severity-tagged findings, evidence labels, and any screenshots embedded — with
no external references, suitable for attaching to the pull request or sharing with the
team:

```bash
python3 tools/render_report.py docs/ai/state/reports/<file>.txt --root .
```

The page is built entirely by `tools/render_report.py`. Do not hand-author a review HTML
page or ask the assistant to produce one directly — an assistant-assembled page is the
design this kit explicitly rejected (see the Report Layer entries in the kit's
`docs/DECISIONS.md`); the record is the interface, the renderer owns the HTML. Reports
whose findings touch `sensitive_paths` are non-shareable and need human review before
leaving the machine.
