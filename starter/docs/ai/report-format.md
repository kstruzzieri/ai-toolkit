# Report Record Format

A **report record** is the durable output of one workflow run. It is a plain-text file
with a strict line grammar — not markdown. Use the extension `.txt`.

Print the record in chat. Save it to `docs/ai/state/reports/` only when the human asks
you to. For `ai-debug` and `ai-plan-feature`, explicit permission to save the record counts
as a request.
For example, “Saving a report record is allowed” means write the `.txt` file and validate
it before the final reply. Without authorization, keep the record in chat.

`tools/render_report.py` renders a record as HTML. The renderer decides the verdict; your
stated verdict is recorded and compared, never accepted. `tools/render_report.py --index
--root .` lists every saved record with its re-derived verdict.

## Grammar

- Header is `key: value` lines before the first `## `. All values must be non-empty.
- Sections are `## Name` and must each appear exactly once:
  `Context`, `Findings`, `Verification`, `Escalation`, `Next`. An `ai-debug` record also has
  `## Debug chain`, and no other record may (see Debug records). An `ai-plan-feature` record
  also has `## Unknowns`, and no other record may (see Plan records). Unknown headings are an
  error.
- Findings are `### <id>` blocks inside `## Findings`. Ids must be unique.
- Finding keys are limited to `severity`, `location`, `why_it_matters`, `suggested_fix`,
  `evidence`, `excerpt`, `reference`, `screenshot`. An unknown key is an error, not
  ignored — a misspelled optional key would otherwise drop its value silently.
- A continuation line is indented two spaces and joins to the key above it.
- No section may be omitted. If there are no findings, `## Findings` must contain exactly
  the line `findings: none`. An empty Findings section is an error, not an approval.
- `## Verification` entries use `- human: ...` or `- command: ...`. A `- command:` line under
  `## Verification` holds exactly one command a reader can copy and run, and nothing else.
  It does not say whether the command was run. Put a search you made or a result you saw
  with the finding, hypothesis or plan step it supports, never on that line. A check that
  is not a single command is a `- human:` line.
- When there is nothing to list in `## Escalation` or `## Next`, keep the heading and
  leave its body empty. Do not invent `none`, `- none` or unbulleted prose as empty syntax.
- `## Context` accepts only `loaded:` and `missing:`. An unreviewed sensitivity baseline
  with configured safeguards is loaded context, not a missing answer. For that state use,
  for example, `loaded: docs/ai/PROJECT-CONTEXT.md — project data sensitivity unreviewed; kit safeguards apply`.
  Name the actual file you read; use the Copilot path when it supplies the baseline.

## Required shape

```
# Report: <one-line title>

workflow: ai-review
pack: docs/ai/review/core-review.md
target: branch feat/invocation-layer (base main)
assistant: Claude Code / claude-opus-5
generated: 2026-07-26T14:32:00Z
ai_stated_verdict: REQUEST_CHANGES

## Context

loaded: docs/ai/PROJECT-CONTEXT.md
loaded: docs/ai/ai-kit.yaml

## Findings

### F1
severity: High
location: tools/generate_invocations.py:88
why_it_matters: A pack file with malformed front matter crashes the generator with a bare
  KeyError, so an adopter sees a traceback instead of the file name that is broken.
suggested_fix: Raise a named PackError that includes the path.
evidence: source-cited
excerpt: meta = yaml.safe_load(raw.split("---")[1])

### F2
severity: Medium
location: starter/.agents/skills/ai-frontend/SKILL.md:1
why_it_matters: The generated file ships without the AUTO-GENERATED banner, so a hand
  edit is silently destroyed on the next generate run.
suggested_fix: Emit the shared banner constant from both writers.
evidence: unresolved

## Verification

- human: Read every finding against the actual code; confirm the location exists.
- command: uv run --frozen pytest -q

## Escalation

- asserted: Authorization analysis returned CONCERN; it cannot be checked from a diff alone.

## Next

- /ai-debug tools/generate_invocations.py:88 for the bare KeyError on malformed front matter.
```

## Field rules

- `ai_stated_verdict` is one of `APPROVE`, `NEEDS_HUMAN_REVIEW`, `REQUEST_CHANGES`, or
  `CRITICAL_FINDINGS_PRESENT`. The renderer derives its own verdict and flags any
  difference; a value outside this list is flagged as unrecognised.
- `author` is an optional header line naming who wrote the change, in the same shape as
  `assistant` (`<harness> / <model>`, or the person). Write it when the person or the commits
  say who wrote the change, and write your own `assistant` value when this session wrote it.
  Leave it out when nobody says; never guess one. When `author` is absent or equals
  `assistant` (ignoring spacing and letter case), the renderer prints a notice beside the
  verdict, on the page and on stderr, that reviewer independence is not established. The
  notice does not change the verdict or exit status. A different `author` removes the notice
  but establishes nothing: the value is yours, not checked, so the renderer never claims the
  review was independent. `ai-debug` and `ai-plan-feature` records get no notice.
- `severity` is one of `Critical High Medium Low`.
- `location` is `path` or `path:line`, repo-relative. Absolute paths and `..` are errors.
- `evidence` is one of:
  - `source-cited` — you read the file and quoted one line. Requires `excerpt`.
  - `command-observed` — you ran something and are reporting its output.
  - `human-reference-cited` — a human approved this; requires `reference`.
  - `unresolved` — you could not check it. **This is the default and the honest answer.**
- You may **not** write `source-matched`, `human-confirmed`,
  `current-checkout-excerpt-matched`, or `withheld-sensitive`. Those name states only the
  renderer may assign, and a record claiming one is rejected.
- Omit `excerpt` for any path matching a `sensitive_paths` glob. The renderer withholds it
  regardless and will not open the file, but do not write it down in the first place.
- `screenshot` is optional, for findings about rendered UI (broken layout, overlap,
  truncation, contrast, a wrong visual state). It is a repo-relative path to a PNG or
  JPEG captured during the review, and it **must live under
  `docs/ai/state/reports/assets/`** (gitignored) — the renderer rejects any other
  location, so a record cannot point it at an arbitrary image in the repository and
  have those bytes copied into a shareable page. Same path rules as `location`: no
  absolute paths, no `..`. The
  renderer opens the file itself, checks the content is really PNG or JPEG, and inlines
  it into the HTML view as a data URI; the record never carries image data. Only regular
  files that can be opened without following symlinks are accepted, and the renderer
  embeds at most 4,000,000 raw screenshot bytes across the whole report. Platforms that
  cannot enforce an atomic no-symlink open refuse the image visibly. A screenshot is
  withheld unopened when the finding or the screenshot path matches a `sensitive_paths`
  glob, and a missing, unsafe, over-budget, or non-image file renders as a visible "not
  embedded" note, never silently. Do not capture a screen that displays regulated or
  client-owned data — record the finding without a screenshot instead.
- `## Escalation` entries are prefixed `asserted:`. **The renderer derives no triggers** —
  it cannot see the changed-file set, so it makes no claim about what did not fire.
  An escalator match alone is not a finding. For an escalation-only review, set
  `ai_stated_verdict` to `NEEDS_HUMAN_REVIEW`, use `findings: none`, and add an
  `- asserted:` line naming the matched rule; do not invent a
  High finding to encode routing. Preserve the human gate if the renderer derives APPROVE.

## Declaring missing context

Information that prevented evaluating a concrete concern or completing a required check
goes in `## Context` as a `missing:` line; name the concern or required check it prevented.
A concern need not be confirmed to block: missing evidence may be why it cannot be confirmed
or dismissed. A record with
any `missing:` line floors the derived verdict at `NEEDS_HUMAN_REVIEW`; High and Critical
findings still take precedence, per the block rule in `docs/ai/review/review-rubric.md`.
Do not downgrade a blocking gap to `loaded:` to obtain approval.

An unfilled template is not by itself a blocking gap. Only label material `loaded:` if you
actually read it, and annotate that line with the unfilled sections and the review's limits.
An open work file on the reviewed branch (`docs/ai/work/<slug>.md`) is a stated
specification: record it as `loaded:`. With no stated specification, mark the specification
dimension NOT_APPLICABLE and annotate the diff you read; block if the intended behavior is needed to resolve a concrete concern.
An empty `test_commands` list does not require inventing a command: inspect available test
and build guidance, report what ran, and block if a required check cannot be completed.
An unknown AI policy link alone does not block approval; an unresolved policy prerequisite
for company or client work still stops the affected work under the safety rules. Do not
invent policy permission. These are limitations to disclose, not evidence that checks passed.
For example, when these facts hold:

```text
loaded: docs/ai/PROJECT-CONTEXT.md — sections 1-6 and 8 are unfilled template prompts
loaded: working-tree diff — cosmetic wording only; no stated specification supplied
loaded: docs/ai/ai-kit.yaml — test_commands empty; repository test guidance checked
```

Unanswered data sensitivity is always a blocking gap, even for a cosmetic change.
The renderer also checks the current `PROJECT-CONTEXT.md` section 7, or an answered
Copilot-only adapter when that section is unfilled. If neither answers, and the state is not unreviewed (below), it adds a blocking
gap even when the record omits it and prints the gap to stderr. A file that is absent,
unreadable, or matches `sensitive_paths` cannot answer, and the renderer does not open a
sensitive one. The check does not verify whether an answer is true; keep the `missing:`
line in the record so its context is readable on its own, unless the state is unreviewed, below.

The check has three outcomes, in this order. An answer in either file passes it, but a section that still holds the status line `Sensitivity status: unreviewed` is unreviewed, whatever else it says, and does not count as an answer. Otherwise, if either file holds `Sensitivity status: unreviewed` and `sensitive_paths` lists at least one glob, the state is unreviewed: the gap does not block, the derived verdict and exit status are unchanged, and the renderer prints a notice beside the verdict and on stderr, in normal and `--validate` runs. The notice says data sensitivity is unreviewed and that the verdict does not establish that sensitive data is absent. Record that baseline as a `loaded:` line, not a `missing:` line; a `missing:` line you write still blocks. Anything else, including a status line beside `sensitive_paths: []`, is unanswered and blocks.

Safe in-repository symlinks can answer, but a symlink swap cannot redirect the read after
classification. If the platform lacks secure no-follow filesystem opens, including on
Windows, neither file can answer and approval stays blocked; run the renderer under WSL or
in a dev container there.

## Unreviewed, no-findings example

Use this shape only when the sensitivity state is unreviewed with configured safeguards,
the review found no issues, no information blocked evaluation or a required check, and
there is no required escalation.
Replace the header placeholders and include only material actually read. Unfilled sections
may annotate a loaded file; do not also declare the same unreviewed baseline `missing:`.
The empty Escalation and Next bodies are intentional.

```text
# Report: <no-findings review title>

workflow: ai-review
pack: docs/ai/review/core-review.md
target: <reviewed target and fixed point>
assistant: <harness / model>
generated: <UTC timestamp>
ai_stated_verdict: APPROVE

## Context

loaded: docs/ai/PROJECT-CONTEXT.md — project data sensitivity unreviewed; kit safeguards apply
loaded: docs/ai/ai-kit.yaml — configured safeguards inspected
loaded: docs/ai/safety-rules.md
loaded: working-tree diff and changed source — no stated specification supplied

## Findings

findings: none

## Verification

- human: Read the review against the diff before merging.

## Escalation

## Next
```

After an authorized save, follow the validation step in `docs/ai/review/core-review.md`:
run `python3 tools/render_report.py <record.txt> --root . --validate` before the final
chat response. Fix record syntax errors, not real blockers. Keep the opening `Context gaps:`
line in the final chat response even when it only summarizes or links the saved report.

## Debug records

`/ai-debug` reports a root cause, a fix and a regression test, not severity findings, so its
record carries a **debug chain** and the renderer derives its gate from that chain. Set
`workflow: ai-debug` and `pack: docs/ai/task-packs/core/debug.md`. Every rule above still
applies: the five sections, `findings: none` when there are none, `missing:` lines, and the
data-sensitivity check. Add one more section, `## Debug chain`. It is required with
`workflow: ai-debug` and an error under any other workflow. Write `ai-debug` exactly.
The harness spellings `/ai-debug` and `$ai-debug` and variants such as `AI-Debug` are errors.

The chain holds `### <id>` blocks of `key: value` lines, with the same continuation and
unknown-key rules as findings:

- **Hypotheses**, one block per cause you considered, with any id except the two below
  (`H1`, `H2`, ...). Keys: `status`, `claim`, `basis` (what you saw that settles it, or
  why it is still open), and `location` (`path` or `path:line`, required for a root cause).
  `status` is one of:
  - `RULED OUT`: evidence excluded it. **Keep every ruled-out hypothesis in the record.**
    It is labelled, never dropped: what was excluded, and why, is half the diagnosis.
  - `ROOT CAUSE`: the cause you commit to. Name one.
  - `OPEN`: considered and neither confirmed nor excluded.
- **`### fix`**: `location` and `change` (one line saying what the fix changes).
- **`### regression_test`**: `location`, `command` (the exact command that runs the test),
  `fails_without_fix` and `passes_with_fix`. Each run key is `command-observed` if you ran
  the test in that state and saw that result, otherwise `unresolved`. If a run showed the
  opposite result, such as the test passing without the fix, write `unresolved` and add a
  `- human:` line under `## Verification` saying what the run showed.

At least one hypothesis is required. `fix` and `regression_test` appear at most once each,
spelled exactly so; `### Fix` or `### regression-test` is an error.
A run that found no cause still writes a record; it simply does not pass the gate.

The renderer derives `APPROVE` only when the chain holds exactly one `ROOT CAUSE`, a `fix`
block, and a `regression_test` block with both runs `command-observed`. Anything short of
that derives `NEEDS_HUMAN_REVIEW` and names what is missing on stderr and in the HTML view.
A test never seen failing without the fix may not test the failure at all. Missing context
and High or Critical findings still take precedence, as in a review. The renderer cannot
run your test: `command-observed` is your report of a run, so write it only for a run that
happened, and leave the other `unresolved`.

A `- command:` line under `## Verification` holds exactly one command a reader can copy
and run, and nothing else.

```text
# Report: Discount skipped at a quantity of exactly 10

workflow: ai-debug
pack: docs/ai/task-packs/core/debug.md
target: test_discount_at_boundary fails on branch fix/cart-discount
assistant: Claude Code / claude-opus-5
generated: 2026-11-19T14:32:00Z
ai_stated_verdict: APPROVE

## Context

loaded: docs/ai/PROJECT-CONTEXT.md
loaded: docs/ai/ai-kit.yaml

## Findings

findings: none

## Debug chain

### H1
status: RULED OUT
claim: The price cache returns a stale entry.
basis: Cleared the cache and reran the test; the failure reproduced unchanged.

### H2
status: ROOT CAUSE
claim: The discount check uses > where the pricing rule says "10 or more".
location: src/cart.py:42
basis: The stack trace ends at line 42, and 10 is the first quantity that fails.

### fix
location: src/cart.py:42
change: Compare with >= so a quantity of exactly 10 gets the discount.

### regression_test
location: tests/test_cart.py:88
command: pytest tests/test_cart.py::test_discount_at_boundary
fails_without_fix: command-observed
passes_with_fix: command-observed

## Verification

- command: pytest -q
- human: Confirm the pricing rule says "10 or more", not "more than 10".

## Escalation

## Next
```

## Plan records

`/ai-plan-feature` reports ordered steps, not severity findings, so its record carries the
plan's **Unknowns** and the renderer derives its gate from them. Set
`workflow: ai-plan-feature` and `pack: docs/ai/task-packs/advanced/plan-feature.md`, and put
the feature and its entry point in `target`. Every rule above still applies: the five
sections, `findings: none` when there are none, `missing:` lines, and the data-sensitivity
check. Add one more section, `## Unknowns`. It is required with `workflow: ai-plan-feature`
and an error under any other workflow. Write `ai-plan-feature` exactly. The harness
spellings `/ai-plan-feature` and `$ai-plan-feature` and variants such as `AI-Plan-Feature`
are errors.

`## Unknowns` lists every Unknown from the plan's Risks, one per line, in plan order, each
with the mark the plan gave it:

- `- blocking: <unknown>` when a different answer would change a step, an interface, or the
  step order.
- `- non-blocking: <unknown>` otherwise.

A long description continues on the next line, indented two spaces. Each list item and
the declaration `unknowns: none` must start in column one. With no Unknowns, the section
holds exactly the line `unknowns: none`. An empty section or a repeated declaration is an error.
Any other mark, such as `- Blocking:`, `- non_blocking:` or `- open:`, is an error.
A context gap belongs in `## Context`, never also in `## Unknowns`, as the plan keeps it to
the `Context gaps:` line. Only information that prevented planning a step is a `missing:`
line, and it derives `NEEDS_HUMAN_REVIEW`. An unfilled template section is not by itself
missing context: note it on that file's `loaded:` line. Each item under the plan's Human
sign-off required goes under `## Escalation` as an `- asserted:` line. A `- command:` line
under `## Verification` holds exactly one command a reader can copy and run, and nothing
else.

The renderer derives `NEEDS_HUMAN_REVIEW` when any Unknown is `blocking`, and names each
one on stderr and in the HTML view. Non-blocking Unknowns never change the verdict. Missing
context and High or Critical findings still take precedence, as in a review. `APPROVE` means
no Unknown stops the plan. It does not clear a Human sign-off item, which still needs a
person before that step runs. Never mark a blocking Unknown `non-blocking` to obtain
approval; settle it, then re-run the plan.

After the plan, include the complete report record in the final reply when keeping it
in chat. Use a fenced `text` block and create no file. When saving is authorized, write
and validate the record before replying. Before saving, name any unfilled sections of
`PROJECT-CONTEXT.md` on its `loaded:` line alongside the sensitivity status.
Give its path and quote the renderer's derived
verdict and exit status in the final reply, along with each blocking Unknown it printed.

```text
# Report: Plan for CSV export of the orders list

workflow: ai-plan-feature
pack: docs/ai/task-packs/advanced/plan-feature.md
target: CSV export of the orders list, entry point src/orders/views.py
assistant: Claude Code / claude-opus-5
generated: 2026-11-30T15:10:00Z
ai_stated_verdict: APPROVE

## Context

loaded: docs/ai/PROJECT-CONTEXT.md
loaded: docs/ai/ai-kit.yaml
loaded: src/orders/views.py, src/orders/query.py and their tests

## Findings

findings: none

## Unknowns

- non-blocking: The column order. The feature description names the columns but not
  their order, and any order meets it.

## Verification

- human: Search for callers of OrderQuery.filter and compare the count with step 2's
  Blast radius.

## Escalation

- asserted: Step 2 changes OrderQuery.filter, which three other views call; a tech lead
  signs off before it runs.

## Next

- /ai-build the CSV export plan, starting at step 1.
```

## Compatibility

From v1.0.0, a record written as this file describes keeps parsing, and derives the same
verdict from the same checkout, in every 1.x renderer. The renderer currently accepts some
records this file does not describe: sections in another order, headings in other letter
case, header keys beyond the six shown and `author`, and a record without the `# Report:` title line.
Those are not part of that promise, and a later release may reject them. Write records
exactly as shown above.
