# Review System

This directory contains the kit's AI-assisted review system. Two review paths are available: a lean 2-pass core review for the majority of changes, and a deeper 4-pass review for high-risk or complex work.

Use the 5-question selector below to choose the right path before starting a review session.

---

## 5-Question Selector

Answer each question for the change you are about to review. Most questions have a low / medium / high answer. The routing rule is at the bottom.

**1. Data sensitivity**
Does the change touch regulated data (PII, HIPAA, export-controlled), client-owned data, or any path listed in `docs/ai/ai-kit.yaml` `sensitive_paths`?

- Low: no sensitive data touched; no sensitive_paths match.
- Medium: internal data only; no regulated or client-owned data.
- High: regulated or client-owned data; or at least one sensitive_paths glob matches.

An unmatched path does not establish that sensitive data is absent. While sensitivity is
unreviewed or unknown, record that state instead of claiming Low from a path mismatch.
Apply the configured safeguards and the core review's context gates; stop an affected
step if its data cannot be classified safely. Other selector answers still determine routing.

**2. Blast radius**
If this change has a defect, how many callers, services, users, or data records could be affected?

- Low: isolated to a single module or endpoint with few callers.
- Medium: a shared utility, library function, or API used by multiple services or teams.
- High: a core framework component, authentication layer, data pipeline, or anything that affects all users or all records.

**3. File count and spread**
How many files does the diff touch, and how spread are they across the codebase?

- Low: 1-3 files in the same module or layer.
- Medium: 4-10 files, or files in 2-3 distinct modules.
- High: more than 10 files, or files spanning many modules, layers, or services.

**4. Testability**
How confident are you that the change's behavior is covered by tests that you can run?

- Low: no automated tests exist for this area and the behavior is hard to verify manually.
- Medium: partial coverage; some paths are tested, some are not.
- High: good coverage; tests exist for the new behavior and key failure paths.

Note: a High testability score is favorable — it reduces review risk. For routing purposes, Low testability increases risk.

**5. Production impact**
What is the consequence of a defect reaching production?

- Low: easily rolled back, no data loss, affects only internal tooling or non-critical paths.
- Medium: user-visible degradation or data inconsistency that is recoverable.
- High: irreversible data loss, security breach, compliance violation, or extended outage.

---

## Routing Rule

**Any high-risk answer triggers deep review:**
If any single question answers High on data sensitivity, blast radius, or production impact — or if file spread is High — use the deep review. Also check `docs/ai/ai-kit.yaml` `review_escalators`: if any entry matches a path in the diff, deep review is required regardless of the other answers.

**Low testability also triggers deep review:**
A change that is hard to verify with tests carries higher residual risk. When testability is Low, use the deep review regardless of the other answers — an unverifiable change is a risk signal on its own.

**All low risk -> Core:**
If every question is Low or Medium, testability is not Low, and no review_escalators are triggered, the core review is sufficient.

---

## Review Paths

- **Core review (default):** [`core-review.md`](core-review.md) — lean 2-pass review for most changes.
- **Deep review (high-risk):** [`deep-review.md`](deep-review.md) — 4-pass review with risk scoping and a dedicated security sub-pass.

For severity definitions, finding shape, and merge gates, see [`review-rubric.md`](review-rubric.md).
For a quick manual alternative to an AI session, see [`checklist.md`](checklist.md).

---

## Report Records

Either path can end by producing a **report record** — the durable form of that run, in the
grammar at [`../report-format.md`](../report-format.md). Records are printed in chat by
default; ask explicitly to save one.

The record carries the assistant's verdict as `ai_stated_verdict`, but that value is
**recorded and compared, never accepted**. `tools/render_report.py` derives the verdict
from the findings themselves and from any context the record declares missing, and flags a
disagreement when the two differ. Information that prevented evaluating a concrete concern or
completing a required check belongs in a `missing:` line under `## Context`, naming the
concern or check; per the block rule at the end of
[`review-rubric.md`](review-rubric.md), missing context floors the derived verdict at
`NEEDS_HUMAN_REVIEW`; High and Critical findings still take precedence. The renderer applies
the same floor while `PROJECT-CONTEXT.md` section 7, or the Copilot file used in its place,
does not answer what data is sensitive, even if the record omits it, unless the state is
unreviewed, below.

An unfilled template alone does not block. Annotate the `loaded:` entry for material actually
read with its gaps and the review's limits. Missing optional specifications, empty test
commands and policy links are handled as described in `docs/ai/report-format.md`; unresolved
applicable checks and unanswered data sensitivity still block.

There are three outcomes, in this order. An answer in section 7, or in the Copilot file, lets the verdict stand with no notice, but a section that still holds the status line `Sensitivity status: unreviewed` is unreviewed, whatever else it says, and does not count as an answer. Otherwise, while `Sensitivity status: unreviewed` stands in either file and `sensitive_paths` lists at least one glob, the verdict is derived as usual and the page and stderr carry a notice that data sensitivity is unreviewed and that the verdict does not establish that sensitive data is absent. In that state write a `loaded:` line for the baseline, not a `missing:` line. Anything else, including a status line beside `sensitive_paths: []`, is unanswered and blocks as above.

A change built with `ai-build` on the durable path carries its specification on the branch,
in `docs/ai/work/<slug>.md`: the goal, the decisions, and tasks bound to tests. Either path
reads it before judging the change; see the Operating Contract in
[`core-review.md`](core-review.md).

A review is most useful from a reviewer that did not write the change: another harness, or a
fresh session. The record's optional `author:` line names who wrote it. When that line is
absent or names the reviewing assistant, the renderer notes that reviewer independence is not
established; it never claims that a review was independent.

The renderer derives **no escalation triggers** — it cannot see which files the run
touched, so the triggers in this directory and in `ai-kit.yaml` remain yours to apply.

Rendering a saved record produces a **single self-contained HTML artifact** suitable for
attaching to the pull request. UI/UX findings may reference screenshots (`screenshot:`
in [`../report-format.md`](../report-format.md)), which the renderer verifies and embeds
itself — the assistant never assembles HTML. See "The HTML artifact" in
[`core-review.md`](core-review.md).
