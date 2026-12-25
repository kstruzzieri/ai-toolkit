# Changelog

Notable changes per release, newest first. Before 1.0, a minor release could change
any contract (report grammar, overlay layout, manifest format), and breaking changes
were called out explicitly. From 1.0, `README.md` (Versioning and compatibility) lists
what may change only in a major version.

## v1.4.1 — 2026-12-25

Two wording fixes to the plan and report instructions. A plan now finishes when the request does
not say who will use the feature, and a report record's command lines are commands a reader can
run. An upgrade from v1.4.0 replaces untouched copies of five installed files: the plan and debug
packs, the cheatsheet, the review guide and the format guide. An edited copy gets the new version
as a `.kit-new` file to merge. Nothing in this release is breaking. The other v1.4.0 known limits
still apply.

### Changes

- `/ai-plan-feature` no longer stops when a request does not say who will use the feature.
  The plan pack sent every new entry point without a named consumer to the `Deferred:` line,
  the requested one included, and told the reader to clarify a vague description first. An
  entry point the request asks for now stays a step, with the missing consumer listed as an
  Unknown; `Deferred:` is for entry points nobody asked for. A test does not count as a
  consumer, and a run lists what is missing instead of stopping to ask. This addresses the
  v1.4.0 known limit (#85). In live command-line runs the requested entry point stayed a
  step with the missing consumer as an Unknown: Claude Code on `claude-sonnet-5-6`, Codex CLI
  and Copilot CLI. Those runs cannot ask a question, so they do not show that the stop is
  gone. One run in Copilot Chat in VS Code, where the stop was seen, finished and saved its
  record with the missing consumer as an Unknown. The fix is an instruction, so a run can
  still stop.
- A `- command:` line under a report record's `## Verification` holds exactly one command a
  reader can copy and run, and nothing else. Assistants had put descriptions of searches and
  results there, which read as checks that ran. The format guide and the review, debug and
  plan instructions all say so. The renderer does not enforce it, so existing records parse
  and derive as before (#86).
- The macOS CI job, started by hand before a release, gets 30 minutes, up from 10. Both runs
  for v1.4.0 were cut off at 10 with no test failed; the hosted Mac ran the tests at about
  half the Linux job's speed (#89).

## v1.4.0 — 2026-12-24

Plan records and a reports index. `/ai-plan-feature` now ends with a report record that needs
human review while any Unknown is blocking, and one command lists every saved record with its
verdict derived again. Reviews say when the reviewer may also be the author, check a change
against its work file, and try to break it. An upgrade from v1.3.1 replaces untouched copies of
13 installed files, and an edited copy gets the new version as a `.kit-new` file to merge.
Regenerate context adapters afterwards. Nothing in this release is breaking.

### Added

- `tools/render_report.py --index --root .` lists every saved record in
  `docs/ai/state/reports-index.html`. It rescans `docs/ai/state/reports/*.txt` on every run
  and keeps no manifest, so the page cannot go stale. Each row shows the file name, the
  workflow, the verdict re-derived exactly as `--validate` derives it, and marks such as
  `1 High` or `1 blocking unknown`; no titles, locations or excerpts. Symlinks, non-regular
  files, records under `sensitive_paths` and records that do not parse are listed as
  `NOT DERIVED`, and the run exits 2. Zero JavaScript, every value escaped, written
  atomically. Cross-report trend stays deferred (#2).
- Report records take an optional `author:` header line naming who wrote the reviewed change.
  When it is absent or names the reviewing assistant, `tools/render_report.py` prints a notice
  beside the verdict, on the page and on stderr, that reviewer independence is not
  established. It never changes the verdict or exit status, and a different `author:` never
  produces a claim that the review was independent. Existing review records parse and derive
  as before, and now carry the notice; `ai-debug` records do not (#67).
- `ai-build`'s review gate asks once for the review to run in another harness or a fresh
  session, and reports a review run in place as a self-review (#67).
- `ai-review` reads the change's work file under `docs/ai/work/` as its specification, ahead
  of the pull request description, the closing commit message, or what the person supplies,
  and reports whether each task in the phases under review has a test that asserts its
  behavior. A missing or non-asserting test for one of those tasks is a finding. For an approved
  manual check, the reviewer looks for confirmation. A branch without a work file reviews as
  before (#68).
- The durable work file has an `Out of scope:` line under its Goal, and the example pull
  request template has `## Decisions` and `## Needs a human call` sections, which `ai-build`
  fills when it drafts a description (#69). An upgrade replaces untouched copies; an edited
  copy gets the new version as a `.kit-new` file to merge.
- `/ai-plan-feature` ends with a report record in chat (#3).
  Its record lists the plan's Unknowns under `## Unknowns`, each marked `blocking` or
  `non-blocking`, or says `unknowns: none`. The renderer derives `NEEDS_HUMAN_REVIEW` when
  any Unknown is blocking and names each one on stderr and in the HTML view; non-blocking
  Unknowns never change the verdict. Human sign-off items go under `## Escalation` and do not
  change it either. Explicit permission to save the record means writing it, validating
  it and quoting the derived verdict and exit status in the final reply. The renderer
  rejects indented Unknown entries and repeated `unknowns: none` declarations. The
  disagreement banner names the blocking Unknowns that caused human review.
  `docs/ai/report-format.md` (Plan records) has the grammar and a
  complete example. Additive: a record written as the guide described before still parses
  and derives the same verdict. A record with `workflow: ai-plan-feature` must now hold
  `## Unknowns`, and a near-miss spelling such as `workflow: /ai-plan-feature` is an error
  rather than a review record; `docs/DECISIONS.md` (Compatibility) says why neither breaks
  a documented record. Plan records get no reviewer-independence notice. An upgrade replaces
  untouched copies of the plan pack and the format guide; an edited copy gets the new version
  as a `.kit-new` file to merge. Live runs on two features of the cart fixture, one left
  underspecified and one fully specified, covered Claude Code on `claude-sonnet-5-5`, Codex
  CLI, and Copilot CLI on its default model and on `gpt-6.1-terra`. Every run saved and
  validated its record before replying, and derived `NEEDS_HUMAN_REVIEW` for the plan with
  blocking Unknowns and `APPROVE` for the one without. Copilot on its default model at first
  declared the unfilled `PROJECT-CONTEXT.md` sections `missing:`, which held the second plan
  at `NEEDS_HUMAN_REVIEW`. The plan pack and "Plan records" now say an unfilled template
  section goes on its `loaded:` line, and the rerun derived `APPROVE`. In VS Code,
  Copilot Chat initially omitted the verdict from its saved-plan reply and the record
  from its chat-only reply. With the revised instructions it reported `APPROVE` (exit 0)
  for the saved plan and printed the chat-only record without creating a file.

### Changes

- `ai-debug` records were run live in all three harnesses on the empty-average fixture, with an
  additional Golem run (#65). This closes the known limit listed for v1.3.0. Codex CLI saved
  and validated its report. Copilot in VS Code first produced a valid record in chat and
  skipped the save and validation, so the debug instructions now say to do both when the user
  explicitly permits saving the report. With the revised instructions, Copilot and Claude Code
  on `claude-sonnet-5-5` each saved and validated their report before replying. In all three
  harnesses the new test failed before the fix and passed after it, and the record derived
  `APPROVE`.
- `ai-review`'s Pass 2 tries to break the change, not only re-check Pass 1's findings. It
  names up to three inputs, callers or states most likely to make the change fail, traces
  each one, and reports it as HELD, citing the line that handles it, or BROKE, as a finding.
  Each chat row identifies how the input reaches the change on a supported runtime, its
  outcome, and the numeric source line. A direct helper call alone does not establish reachability.
  An attempt is a source-cited trace unless the reviewer ran it. The attempts are reported in
  chat; only a BROKE attempt reaches a report record, as its finding, so the record grammar
  is unchanged. The deep review runs the same Pass 2, starting with the areas its risk
  scoping flagged (#80). The rubric clarifies how to grade silent corruption of transferred
  records. An upgrade replaces untouched copies of the review guides and rubric; an
  edited copy gets the new version as a `.kit-new` file to merge. Regenerate context
  adapters to pick up the one-line change in their review block.

### Known limits

- Claude Code's live `ai-debug` and `ai-plan-feature` runs used `claude-sonnet-5-5`. Its default
  model at the time, `claude-opus-5-5`, declined the debug fixture before any tool call, and
  `ai-plan-feature` was not tried on it.
- `/ai-plan-feature` can stop without a plan or report when the request does not say who will
  use the new feature. In one live run, Copilot Chat in VS Code paused to ask, the question was
  skipped, and nothing was saved. Name the caller in the request to avoid it (#85).
- `tools/render_report.py --index` exits 2 without writing a page when `docs/ai/state/reports/`
  does not exist yet, and on native Windows Python, where it points to WSL or a dev container.

## v1.3.1 — 2026-11-28

The kit moves to a public repository under MIT-0 (MIT No Attribution), with a
`SECURITY.md` for private vulnerability reports, and the legacy review system under
`archive/` is gone. An upgrade replaces untouched copies of three installed guides,
`SETUP.md` and two review guides; an edited copy gets the new version as a `.kit-new` file
to merge. Nothing in this release is breaking.

### Added

- `SECURITY.md`: how to report a vulnerability privately. Only the latest release gets
  fixes.

### Changes

- The repository is public, and the kit is licensed MIT-0 (MIT No Attribution): use, change
  and share it, installed files included, with no notice to keep. Earlier tags may be used on
  the same terms. The README's clone command uses HTTPS, which needs no access grant.
  Issues are welcome; pull requests are by invitation.
- `starter/SETUP.md` no longer recommends the release zip: a zip install records no manifest,
  so `--upgrade` cannot update it.

### Removed

- The legacy pull request review system that sat under `archive/` in the kit repository.
  It was built for CI, called one provider's API, and was never part of an install.
  `/ai-review` covers pull request review in assistant sessions across all three harnesses.
  Two review guides no longer point to the legacy system:
  `docs/ai/review/README.md` drops its "CI option" line, and `docs/ai/review/deep-review.md`
  drops its closing section. An upgrade replaces untouched copies of both; an edited copy
  gets the new version as a `.kit-new` file to merge. Every earlier tag still holds the
  system. Not breaking: the text of review guides is not a compatibility promise.

### Known limits

- The known limit listed for
  [v1.3.0](https://github.com/kstruzzieri/ai-toolkit/releases/tag/v1.3.0) still holds.

## v1.3.0 — 2026-11-19

Debug records and a pull request template. `/ai-debug` can end with a report record whose
verdict the renderer derives from the debug chain, and an inactive example pull request
template ships for adopters to opt into. CI no longer reruns after a merge, and its cache
works again. Nothing in this release is breaking.

### Added

- `/ai-debug` can end with a report record, as `/ai-review` does. Its record carries a
  debug chain: every hypothesis considered, each marked `RULED OUT`, `ROOT CAUSE` or
  `OPEN` with its basis, then the fix and the regression test. The renderer derives
  `APPROVE` only when the record names one root cause, a fix, and a regression test seen
  failing without the fix and passing with it; anything short of that derives
  `NEEDS_HUMAN_REVIEW` and names what is missing. Ruled-out hypotheses are always shown.
  `docs/ai/report-format.md` (Debug records) has the grammar and a complete example.
  Additive: a record written as the guide described before still parses and derives the
  same verdict. A record with `workflow: ai-debug` must now hold the debug chain, and a
  near-miss spelling such as `workflow: /ai-debug` is an error rather than a review record;
  `docs/DECISIONS.md` (Compatibility) says why neither breaks a documented record.
- An example pull request template, `docs/ai/pr-template.md`: a plain-language summary,
  what changed, validation, and a manual testing checklist. It is inactive: GitHub does not
  read that path, so an install or upgrade leaves a repository's own template, or its
  organization's default, in charge. `SETUP.md` (Optional: pull request template) gives
  three ways to adopt it. A new standard, AGT-08, tells agents drafting a description to
  use the repository's own template when it has one, and the example otherwise.

### Changes

- CI no longer runs again on the push to `main` that a merge makes. The ruleset already
  requires a squash merge of an up-to-date branch with `green-bar` passing, so the commit
  that lands holds the tree the pull request run tested. `docs/DECISIONS.md` (Merging to
  Main) has the minutes it saves and what it gives up.
- CI's uv cache works again. `astral-sh/setup-uv` moves from v3 to v10.3.3, whose cache
  client uses GitHub's current cache service; v3's client got a 400 on every restore.

### Known limits

- No harness has run `/ai-debug` live to write and validate a record. The pack's wording
  is pinned by tests and the renderer's gate is tested on fixed records, but whether Claude
  Code, Codex and Copilot follow the record format is unverified.

## v1.2.0 — 2026-11-18

A build workflow. A new command, `ai-build`, takes a request to a tested, committed change,
by a short path for a small, self-contained fix or a durable path for work that needs
decisions, and keeps a work file so an interrupted job can resume. Nothing in this release
is breaking.

### Changes

- A new command, `ai-build`, takes a request to a tested, committed change by one of two
  paths, which the agent picks and states. The short path, for a small, self-contained
  change, asks at most one question before the change and one, whether to commit, after
  it. The durable path asks one question at a time, lets the person choose between real
  approaches, gets one approval before any code, commits each task, and ends with an
  `ai-review` gate. Both paths work test-first and show the command and its result as
  evidence. Every job keeps a small work file, `docs/ai/state/work/<slug>.md` (gitignored)
  for short work and `docs/ai/work/<slug>.md` (committed on the job's branch) for durable
  work, so a compacted context, a crash or a new session can resume it. The file is
  deleted once the job is verifiably done, after its decisions are copied into the closing
  commit message and the pull request description; uncommitted short work keeps its file
  and is listed first on every later run. Where Agentflow 1.x tracks the job, its locked
  plan replaces the work file.
- The `ai-plan-feature` pack's blocking-Unknown trigger now points to `ai-build` to settle
  the unknowns, and the pack takes an open work file as optional context.

### Known limits

- `ai-build` was run live in Claude Code 2.1.319 and Codex CLI 0.166.0, each with its default
  model, on the six scenarios in `fixtures/demo/README.md`. All six pass in both after two rounds
  of wording fixes, and each harness resumed a job the other had interrupted. In VS Code 1.146.0
  with its built-in Copilot Chat 0.74.0 and the default auto model, all six pass after one more
  round of wording fixes; resuming an interrupted Agentflow job was not exercised there. Copilot
  asks the person to approve each terminal command, so a declined command is how it learns it
  cannot run commands, and it adds its own `Co-authored-by` trailer to commits.

## v1.1.0 — 2026-11-15

Safety fixes and protective defaults. The commit guard scans text it used to let through
unscanned. A fresh install ships default `sensitive_paths` and an unreviewed
data-sensitivity baseline, so a review can approve with a notice instead of blocking until
someone answers section 7. The `/ai-*` VS Code minimum rises to 1.125.0. Some inputs now
block that did not; Breaking lists them.

### Breaking

Every case here closes a safety gap, as `README.md` (Versioning and compatibility) allows
in a minor release.

The commit guard blocks more. A commit it now blocks by mistake can go in with
`SKIP_SECRET_SCAN=1`.

- The guard scans UTF-16 text that starts with a byte-order mark, which Windows
  PowerShell 5.1 writes by default from `>` and `Out-File`. It used to skip such a file as
  binary, so a key redirected into a file there was committed with no warning. A binary
  file that happens to start with the same two bytes is now scanned too. UTF-16 without
  the mark is still skipped.
- On macOS, and wherever `grep` is BusyBox grep, the guard scans a line that holds a byte
  that is not valid UTF-8, such as an accented letter in Latin-1 or Windows-1252 text. In
  a UTF-8 locale grep stopped reading the line at that byte, and dropped a line that
  started with one, so a key after it was committed with no warning. Linux with GNU grep,
  and Git for Windows, already blocked the same commit.
- The guard scans an added line whose text starts with `++`. It used to drop such a line
  unread, with the diff's own header, so a key on it was committed with no warning. Bash
  starts lines this way in the trace it prints under `set -x`.
- The guard needs Git 2.22 or newer, released in 2019, and blocks the commit when it
  cannot read the staged changes. On an older Git that is every commit: update Git. A
  failed read used to pass the commit unscanned.
- Where `grep` is BusyBox grep, as on Alpine Linux, the guard scans UTF-16 text that
  starts with a byte-order mark. It used to read only the mark and at most one character
  of such a file, so a key in it was committed with no warning.

The other two are in section 7. No shipped v1.0 template contains the label, so no existing
install is expected to hold either input. For both, write the answer in section 7 and
delete the status line.

- A section 7 whose only visible text is the bare label `Sensitivity status:` used to
  read as answered and now blocks, as an unanswered section 7 does.
- A section 7 that holds the complete line `Sensitivity status: unreviewed` beside other
  answer text used to read as answered and now reads as unreviewed. That shows the notice
  below and, with an empty `sensitive_paths`, blocks.

### Changes

- The shipped sensitivity baseline permits approval with an unreviewed-data notice.
  Section 7 of `PROJECT-CONTEXT.md` and the Copilot instructions ship with the line
  `Sensitivity status: unreviewed`. A record with no blocking findings and no `missing:`
  context derives `APPROVE` on these defaults. Answered beats unreviewed beats unanswered,
  across both files, in the renderer, in chat and in records. A section 7 holding both the
  status line and the `Fill in:` prompt, as the new template does, used to read as
  unanswered and now reads as unreviewed.
- The renderer still derives no escalation triggers. A record whose only issue is an
  asserted escalation, such as a change under a default `**/auth/**` escalator, derives
  `APPROVE` and exits 0; a stated `NEEDS_HUMAN_REVIEW` shows only as a stricter-verdict
  warning. A CI gate on the exit status does not enforce that human review.
- Every rendered unreviewed result says so. The renderer prints "Project data sensitivity is
  unreviewed. Configured safeguards apply; this verdict does not establish that sensitive
  data is absent." beside the verdict on the page and on stderr, in normal and
  `--validate` runs. It changes neither the verdict nor the exit status. Workflow answers
  are instructed to carry the chat entry `project data sensitivity unreviewed; kit safeguards
  apply`, and a review record names the baseline in a `loaded:` line instead of a `missing:`
  line. Check model output for compliance; the renderer notice is enforced independently.
- Unfilled templates are disclosed without automatically blocking reviews. Missing context
  blocks when it prevents evaluating a concrete concern or completing a required check;
  unanswered data sensitivity and every declared `missing:` entry still block. Missing
  specifications, test commands and policy links never count as checks having passed.
- Status detection also recognizes quoted or bracketed values, table cells and HTML tags,
  so reformatting the status cannot silently turn it into an answer.
- Unreviewed needs at least one `sensitive_paths` glob. With the status line and
  `sensitive_paths: []`, the section is unanswered and blocks.
- `ai-kit.yaml` ships active `sensitive_paths` for common secret and data files and
  `review_escalators` for authentication, cryptography and migration directories.
  Directories and generic formats such as `data/**`, `*.csv` or `*.json` ship as commented
  suggestions, because they would escalate ordinary diffs.
- `safety-rules.md` and `docs/SAFETY.md` gain guidance for working while data sensitivity
  is unreviewed.
- To clear the notice, write the answer in section 7 (a draft is in the comment there, or
  in the `.kit-new` sidecar after upgrading an edited file), delete the status line and the
  `Fill in:` prompt, and refine the globs in `ai-kit.yaml`.
- Upgrading a 1.x install replaces files you never edited. An untouched `PROJECT-CONTEXT.md`
  and `ai-kit.yaml` move from unanswered, which blocks, to unreviewed with the default
  globs, which can derive `APPROVE` with the notice: a CI gate on the renderer's exit status
  that failed before can start passing. To keep blocking until section 7 is answered, set
  `sensitive_paths: []` after upgrading; the status line beside an empty list blocks, at the
  cost of the default redaction. An untouched `ai-kit.yaml` gains the default
  `sensitive_paths` and `review_escalators` even where `PROJECT-CONTEXT.md` was edited, so
  more excerpts are withheld and more reviews go to a person. An edited `ai-kit.yaml` that
  keeps `sensitive_paths: []` beside an untouched `PROJECT-CONTEXT.md` still blocks, with a
  message naming the empty list. Edited templates keep your text, with the new versions
  beside them as `.kit-new` sidecars.
- The report renderer no longer stops reading `sensitive_paths` at a comment that starts
  in the first column. Entries after such a comment were dropped with no error, so paths
  they matched were not redacted. A comment line is now skipped at any indentation, and a
  list that opens with one no longer fails as having no entries. The next top-level key
  still ends the list.
- The renderer also reads `sensitive_paths` entries that are not indented, which is valid
  YAML and the layout a default YAML dump writes. Such a list failed as having no entries,
  with advice to write `sensitive_paths: []`, which turns redaction off.
- The documented VS Code minimum for `/ai-*` rises from 1.109.3 to 1.125.0, the oldest
  version that lists each command once. From 1.109.3 to 1.124.2 the commands are in the
  `/` menu but each appears twice, because those versions do not merge a skill found in
  both `.agents/skills/` and `.claude/skills/`. Nothing in the kit changed.

### Known limits

- The known limits listed for
  [v1.0.0](https://github.com/kstruzzieri/ai-toolkit/releases/tag/v1.0.0) still hold,
  with two exceptions. The commit guard's NUL rule is narrower: it skips text with a NUL
  byte in its first 8000 bytes only when the text does not start with a UTF-16 byte-order
  mark. UTF-16 saved without the mark is still committed unscanned. And the `/ai-*` VS Code
  minimum is no longer untested.
- The `/ai-*` VS Code minimum was run by hand on Windows 11 on ARM64, in a Local session.
  1.125.0 with Copilot Chat 0.53.0 lists all ten commands once, and `/ai-explain` runs and
  follows its pack. 1.109.3, 1.118.1, 1.123.0, 1.124.1 and 1.124.2 list each command
  twice. Issue #36 has the versions. Other operating systems and the Copilot harness's
  `/` menu were not run on 1.125.0.
- The commit guard was run by hand on files written by Windows PowerShell 5.1 itself, on
  Windows 11 on ARM64 with Git for Windows 2.55: a key written with `>` is blocked, and a
  harmless line appended with `>>` to a file that already holds a key commits. Issue #45
  has the output. The guard's tests build their UTF-16 files with `printf` and `iconv`.

## v1.0.1 — 2026-11-11

A documentation fix. Nothing the installer copies into a project changed, and every
promise in `README.md` (Versioning and compatibility) holds as in v1.0.0.

### Changes

- The README quick start said where to run its commands only for Windows, so it read as
  Windows-only. It now names a terminal on macOS or Linux, and Git Bash on Windows.
- `pyproject.toml` gives the version as `1.0.1`. v1.0.0 shipped with `0.2.0` there; the
  tag was correct, and nothing in the kit reads that field.

### Known limits

- The known limits listed for
  [v1.0.0](https://github.com/kstruzzieri/ai-toolkit/releases/tag/v1.0.0) still hold.

## v1.0.0 — 2026-11-10

First stable release. From this tag, every 1.x release keeps the promises in `README.md`
(Versioning and compatibility). It is `v1.0.0-rc.1` plus the last three changes below; no
promise changed after the candidate. "Breaking" here is relative to v0.2.0, the last
regular release.

### Breaking

- `/ai-review` no longer treats `sensitive_paths: []` as "none apply". A report record
  lists an unanswered section 7 as `missing:`, so it reads `NEEDS_HUMAN_REVIEW` until
  section 7 names the sensitive data or says none exists. To clear it, fill in section 7.
- The report renderer also checks the current section 7 (or an answered Copilot-only
  adapter). With neither answer present, it blocks approval even if a model omits the
  `missing:` line. An absent or unreadable file counts as no answer, and the renderer does
  not open one marked sensitive. A CI gate on an unanswered project goes from exit 0 to
  exit 1 after upgrade, and prints why. Answer section 7 before upgrading a project whose CI
  gates on the renderer.
- Guidance reads pin the resolved target and refuse symlink swaps in any path component.
  Safe in-repository symlinks still work. Platforms without secure no-follow filesystem
  opens, including Windows, cannot supply an answer, so report approval stays blocked.
- On those platforms the renderer now says the platform is the cause and names WSL or a dev
  container as the fix, instead of asking for a section 7 answer that would not help. A
  skipped screenshot gives the same reason.
- The install manifest moves to v3. The first `--upgrade` with this release converts a v2
  manifest; commit it. From then on, a v0.2.0 or older installer refuses the project with
  exit 6 and says to move the manifest aside. Do not: it is the only baseline an upgrade can
  trust. Upgrade from a checkout of this release or later instead.
- The report renderer exits 2, not 1, on Python older than 3.11, so a CI gate can tell a
  tool that never ran from a verdict that blocks. A gate that treats only 0 as approved
  needs no change.
- The commit guard now checks a file that is renamed and edited in the same commit. Git
  stages that as a rename, which the guard skipped, so a secret added during a move was
  committed with no warning. Copies, and a file that replaces a symlink, are checked too.
  A rename is still checked only for the lines it adds, so moving a file does not flag
  content it already held, whatever your `diff.renames` setting.
- The commit guard no longer lets a secret through in a large file. When a commit added
  more text than a pipe holds (about 64 KB) and a match came early, the check stopped
  reading, failed, and counted as "nothing found", so the commit went in.
- The commit guard now reads the staged bytes whatever your Git config. An external diff
  tool, a diff driver or textconv filter in `.gitattributes`, or `color.ui=always` used to
  replace the text it scanned and hide every added line.
- The commit guard now scans a text file that Git reports as binary because of a
  `.gitattributes` line (`binary`, `-diff`) or a diff driver set to binary. It used to skip
  every file Git called binary, so a key added to one was committed with no warning. It
  also scans text with a NUL byte further down, and text replacing binary content, which
  grep had read as binary. It still skips content with a NUL byte in its first 8000 bytes,
  Git's own test for binary, so a key in text saved as UTF-16 is not caught. A commit that
  any of these four checks now blocks by mistake can go in with `SKIP_SECRET_SCAN=1`; a file
  you marked `-diff` is the likeliest case.

### Changes

- Everything listed under Changes for
  [v1.0.0-rc.1](https://github.com/kstruzzieri/ai-toolkit/releases/tag/v1.0.0-rc.1).
- CI on Windows runs the commit guard tests as well as the renderer's refusal tests, so the
  hook runs under Git for Windows' Bash on every pull request. The `windows` job is still
  not a required check.
- CI on macOS runs only when the workflow is started by hand, no longer on every push and
  pull request, and `green-bar-macos` is no longer a required check on `main`. The v0.2.0
  note that both checks are required no longer holds: `green-bar`, on Linux, is the one
  required check. `docs/DECISIONS.md` (Merging to Main) has the reason.
- `README.md` (Versioning and compatibility) describes 1.x releases instead of 0.x.

### Known limits

- Windows was checked by hand on one machine, Windows 11 on ARM64 with Git for Windows
  2.55. In Git Bash: the README quick start, `starter/SETUP.md` Steps 1 to 3, an upgrade
  from v0.2.0, and the commit guard's binary-file cases. In VS Code 1.143.1: `/ai-*` from
  the Copilot `/` menu in a Local session. Under WSL 1 (Ubuntu 24.04): the report renderer.
  WSL 2 is unchecked.
- The `/ai-*` menu's VS Code minimum, 1.109.3, comes from VS Code's release notes. The
  oldest version run is 1.143.1.
- The commit guard does not scan text with a NUL byte in its first 8000 bytes (UTF-16
  included), lockfiles by name, or the content of files stored with Git LFS.
  `starter/SETUP.md` Step 3 lists these.
- The safe-diagnostics rules have live results only from the command-line tools on macOS.
- Release archives stay manual: no manifest and no `--upgrade`.

## v1.0.0-rc.1 — 2026-11-08 (pre-release)

Release candidate for 1.0. The promises in `README.md` (Versioning and compatibility) hold
from `v1.0.0`; this candidate is for checking them before they do. "Breaking" here is
relative to v0.2.0.

### Breaking

- `/ai-review` no longer treats `sensitive_paths: []` as "none apply". A report record
  lists an unanswered section 7 as `missing:`, so it reads `NEEDS_HUMAN_REVIEW` until
  section 7 names the sensitive data or says none exists. To clear it, fill in section 7.
- The report renderer also checks the current section 7 (or an answered Copilot-only
  adapter). With neither answer present, it blocks approval even if a model omits the
  `missing:` line. An absent or unreadable file counts as no answer, and the renderer does
  not open one marked sensitive. A CI gate on an unanswered project goes from exit 0 to
  exit 1 after upgrade, and prints why. Answer section 7 before upgrading a project whose CI
  gates on the renderer.
- Guidance reads pin the resolved target and refuse symlink swaps in any path component.
  Safe in-repository symlinks still work. Platforms without secure no-follow filesystem
  opens, including Windows, cannot supply an answer, so report approval stays blocked.
- On those platforms the renderer now says the platform is the cause and names WSL or a dev
  container as the fix, instead of asking for a section 7 answer that would not help. A
  skipped screenshot gives the same reason.
- The install manifest moves to v3. The first `--upgrade` with this release converts a v2
  manifest; commit it. From then on, a v0.2.0 or older installer refuses the project with
  exit 6 and says to move the manifest aside. Do not: it is the only baseline an upgrade can
  trust. Upgrade from a checkout of this release or later instead.
- The report renderer exits 2, not 1, on Python older than 3.11, so a CI gate can tell a
  tool that never ran from a verdict that blocks. A gate that treats only 0 as approved
  needs no change.
- The commit guard now checks a file that is renamed and edited in the same commit. Git
  stages that as a rename, which the guard skipped, so a secret added during a move was
  committed with no warning. Copies, and a file that replaces a symlink, are checked too.
  A rename is still checked only for the lines it adds, so moving a file does not flag
  content it already held, whatever your `diff.renames` setting.
- The commit guard no longer lets a secret through in a large file. When a commit added
  more text than a pipe holds (about 64 KB) and a match came early, the check stopped
  reading, failed, and counted as "nothing found", so the commit went in.
- The commit guard now reads the staged bytes whatever your Git config. An external diff
  tool, a diff driver or textconv filter in `.gitattributes`, or `color.ui=always` used to
  replace the text it scanned and hide every added line.
- The commit guard now scans a text file that Git reports as binary because of a
  `.gitattributes` line (`binary`, `-diff`) or a diff driver set to binary. It used to skip
  every file Git called binary, so a key added to one was committed with no warning. It
  also scans text with a NUL byte further down, and text replacing binary content, which
  grep had read as binary. It still skips content with a NUL byte in its first 8000 bytes,
  Git's own test for binary, so a key in text saved as UTF-16 is not caught. A commit that
  any of these four checks now blocks by mistake can go in with `SKIP_SECRET_SCAN=1`; a file
  you marked `-diff` is the likeliest case.

### Changes

- `README.md` gains a Versioning and compatibility section: what every 1.x release keeps
  working for adopters (the `ai-*` commands, the installed entry points, the documented
  report grammar, the renderer's and installer's arguments and exit statuses, upgrades from
  any release since v0.1.0, the commit guard, and the adapter generator), what it does not
  promise, and how a breaking change is versioned and announced.
  `tests/scripts/test_compatibility.py` pins those promises, including an untouched install
  from every release tag upgrading cleanly.
- `starter/SETUP.md` lists what each installer refusal status means, how to recover from an
  occupied sidecar or undo an upgrade before committing it, the renderer's `--output`, and
  why naming a tracked path under a globally ignored directory in `git add` exits 1.
- `report-format.md` lists the stated verdict values and every evidence state a record may
  not claim, and says which records the renderer accepts without promising to.
- Unanswered data sensitivity now surfaces. Every generated skill opens its answer
  with a `Context gaps:` line when section 7 of `PROJECT-CONTEXT.md` still holds its
  prompt, including for models that used to omit it, and reads the workflow source
  after the context rules instead of before them.
- The section 7 prompt in `PROJECT-CONTEXT.md` is reworded, because models quoted its
  old `state "none."` back as an answer. An edited copy gets this as a `.kit-new`
  sidecar. If `--upgrade` offers one, merge that line.
- The safe-diagnostics rules now have live results. In 60 fresh sessions across the
  Claude Code, Codex, and Copilot command-line tools, on macOS with one model each, no
  scored session read unnecessary state or disclosed a fake credential. The
  old guidance passed too, so the runs do not show that the new wording changed behavior.
  VS Code, Windows, and Linux stay untested. Issue #5 has the results, including one
  unnecessary read in a batch left out of the 60. `fixtures/workflows/safe-diagnostics/live/`
  reruns them, and does not ship to adopters.
- `--upgrade` ignores line-ending differences. On a team mixing Windows (CRLF checkouts)
  with macOS or Linux, a file nobody edited is now updated in place instead of reading as
  edited and arriving as a `.kit-new` sidecar with exit 9, and a no-change run no longer
  prints `ALIGNED` for every file. The manifest now records line-ending-blind hashes; an
  install recorded from a CRLF checkout converts on its first upgrade. A change to line
  endings alone is not an edit, so such a file is replaced when the kit next changes it.
  Manifest v3 records the hash scheme per entry so normalized baselines are never
  converted twice; released raw-v2 baselines remain supported. Bare-CR edits stay
  preserved even when a raw hash equals another version's normalized hash.
- The repository has a `LICENSE`. It stays private: people given access may install the
  overlay into any project, client projects included, and installed files may stay after
  their access ends. `docs/DECISIONS.md` records why, under Distribution.
- The installed safety rules no longer point at `docs/AI-POLICY.md`, which the overlay
  never shipped. Section 7 of `PROJECT-CONTEXT.md` now asks which AI policy applies (a
  link, or that none applies), and `docs/ai/safety-rules.md` points there. With no
  link, the safety rules treat the policy as unknown; that does not block approval.
  Edited copies of
  `PROJECT-CONTEXT.md` and the Copilot adapter get the new prompt as a `.kit-new` sidecar
  on upgrade; merge that line.
- Instructions to rerun the adapter generator give a path that exists. `--upgrade` notes
  print the kit checkout's own `tools/generate-context.sh` and say to run it from the
  project root. `starter/SETUP.md` and the marker in generated adapters say
  `path/to/ai-toolkit/tools/generate-context.sh`, so regenerating changes that one line
  in each adapter. Adapters with the old marker are still recognized as generated.
- The installer and the generator agree on which `.github/copilot-instructions.md` is
  generated: one carrying the marker on a line of its own, with either line ending. A
  file that only quotes the marker now gets a `.kit-new` sidecar, not a note to rerun a
  generator that refuses it, and the generator no longer refuses a CRLF checkout of its
  own output.
- The generator replaces an untouched Copilot template from any release, including
  v0.1.0's, with either line ending. It used to accept only a byte-for-byte copy of
  the running kit's template.

### Known limits

- Windows was checked by hand on one machine, Windows 11 on ARM64 with Git for Windows 2.55
  in Git Bash: the README quick start, `starter/SETUP.md` Steps 1 to 3, an upgrade from
  v0.2.0, and the commit guard's binary-file cases. CI on Windows runs only the renderer's
  refusal tests. `/ai-*` from the Copilot menu in VS Code on Windows, and the renderer under
  WSL, are unchecked.
- The commit guard does not scan text with a NUL byte in its first 8000 bytes (UTF-16
  included), lockfiles by name, or the content of files stored with Git LFS.
  `starter/SETUP.md` Step 3 lists these.
- The safe-diagnostics rules have live results only from the command-line tools on macOS.
- Release archives stay manual: no manifest and no `--upgrade`.

## v0.2.0 — 2026-11-05

Fixes from the three-harness check and the first novice adopter trial.

### Breaking

- Copilot prompt files are gone. `.github/prompts` no longer ships, because VS
  Code's Local harness listed every `/ai-*` command twice beside the skills.
  Copilot reads `.agents/skills` in the Copilot CLI and both VS Code harnesses.
  `--upgrade` removes untouched prompt files (`REMOVED`) and leaves edited ones
  for you (`ORPHANED`).
- Each kit version of a customized file is offered once. A delivered `CONFLICT`
  or `TEMPLATE` records that version as the baseline, so the next run reads
  `LOCAL` until the kit changes the file, and a dismissed offer stays dismissed
  until then. The manifest therefore changes on a conflict-only run: commit it,
  or the next upgrade refuses with exit 6.
- More runs exit 9: a `.kit-new` still on disk and a new file Git ignores. A script that accepts only 0 will see them.

### Changes

- Install warns in place of suggesting `core.hooksPath` when `.git/hooks`
  already holds a hook, such as the pre-commit framework's, since setting it
  would turn that hook off silently.
- Install names any installed path Git would skip, with the rule behind it,
  because `git add -A` drops such a path without a message. The exit 6 refusal
  gives the same rule and `git add -f` as the way out.
- `.agents/skills` drops the literal `Inputs: $ARGUMENTS` line, which Codex and
  the Copilot CLI passed to the model unsubstituted. Claude Code skills keep it.
- `starter/SETUP.md` gains a table of every line `--upgrade` prints and what to
  do about it, where an orphaned prompt customization belongs, the ordering risk
  when appending `gitignore-additions.txt`, and how to update a kit checkout made
  at a tag. Its smoke-test secret now trips the hook; the old value was too
  short, so the test commit always went through. Its hook check also looks in
  `.git/hooks`, with an entry for the pre-commit framework. Its Copilot
  troubleshooting no longer names the removed `chat.promptFiles` setting or a
  References list VS Code does not show.
- CI also runs on macOS, and both checks are required on `main`.
- Finished `v0.x` versions now ship as regular GitHub releases. The pre-release
  flag is kept for candidates such as `v1.0.0-rc.1`.

### Known limits

- Manual walkthroughs ran on macOS only, and CI runs the tests on Linux and
  macOS. Windows is untested.
- Unfilled data sensitivity is not reliably surfaced: an empty `sensitive_paths`
  reads the same as "considered, none", and one model omits the `Context gaps:`
  line.
- Compliance with the safe-diagnostics rules is still untested live in all three
  harnesses.
- Release archives stay manual: no manifest and no `--upgrade`.

## v0.1.0 — 2026-10-15 (pre-release)

First tagged release. "Breaking" here is relative to untagged installs made
from `main`.

### Breaking

- Install manifest format v2. `docs/ai/install-manifest.txt` now records
  whether the kit or the adopter owns each path. A v1 manifest is refused, not
  migrated: move it aside and reinstall to record a v2 baseline. Files already
  present at that reinstall are recorded as yours, so later kit changes to them
  arrive as `.kit-new` sidecars rather than in-place updates.
- A plain install refuses to run once a manifest exists (exit 6); use
  `--upgrade` instead. The old re-run copied every absent path, including ones
  the adopter had deliberately deleted.
- An existing file under a symlinked parent directory now refuses the install
  (exit 5) instead of being skipped, matching what `--upgrade` does with it.
- The report grammar rejects unknown finding keys with a named line and key
  instead of silently dropping the value. Breaking for records only in the
  fail-closed direction: a record carrying a key this renderer does not know is
  now a parse error.

### Changes

- `tools/install-overlay.sh --upgrade` updates a recorded install in place
  against its manifest baseline: untouched files are replaced, edited files are
  preserved with the kit's version offered beside them as `<path>.kit-new`, and
  deletions stay deleted. `--upgrade --dry-run` prints the plan and touches
  nothing. Exit 0 means applied with nothing left for you; exit 9 means applied,
  with the reported paths still needing your decision; any other status means
  refused or rolled back.
- Install refuses a case-variant destination parent (an adopter `Docs/` against
  the kit's `docs/`) with exit 5, naming both spellings, instead of writing
  through it and breaking every later upgrade. A parent that is a regular file
  is skipped and recorded as adopter-owned instead of aborting with a raw error;
  when it is the manifest's own parent, install exits 6.
- Shared safety guidance covers agent-initiated diagnostics: tool inputs and
  outputs are in scope, bulk secret-bearing diagnostics are prohibited, and
  named non-secret checks and credential-presence checks are permitted. Core and
  deep review apply the rule. Live compliance in each harness is untested.
- Every workflow, in all three harnesses, falls back to repository guidance when
  `docs/ai/` files are absent instead of treating each absent file as a finding
  or risk. Remaining gaps go on one `Context gaps:` line unless the workflow
  specifies another location: `ai-review` report records use `missing:` entries
  under `## Context`. Copilot prompts gain the absent-file fallback the skill
  harnesses already had. The `plan-feature` pack marks each unknown blocking or
  non-blocking and requires blast-radius counts, a named consumer for every new
  entry point, an Interfaces section, and shippable Deliverables.
- CI on GitHub Actions runs the three green-bar commands (pytest, ruff, and the
  invocation drift check) on every push and PR to `main`.
- `starter/SETUP.md` names the VS Code settings the Copilot onboarding path
  depends on, with the observable confirmation for each.
- Version scheme and this changelog.

Everything before v0.1.0 is unversioned history; see the git log.
