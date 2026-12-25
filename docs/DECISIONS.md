# Decisions

Choices that look like oversights from the outside, recorded with what each one
prevents and what it costs.

`ARCHITECTURE.md` describes what the kit does. This file describes what it
deliberately does **not** do, and why the obvious improvement is worse. Every
entry below survived at least one external review pass; several were reproduced
as concrete failures against an earlier design before being fixed. Without this
record the next contributor — human or model — reads them as gaps and "improves"
them back into the failures they were written to close.

If you are about to remove one of these, the burden is to explain why the failure
it prevents no longer applies.

---

## Report Layer

The report layer's design went through three review passes. The table below is
what changed in the final pass and why; "v2" is the second design iteration,
which was reviewed and rejected.

| Decision | What it prevents |
|---|---|
| Tool ships in `starter/tools/` | `install-overlay.sh` and `SETUP.md` copy only `starter/.` — v2 shipped adopters nothing |
| **All trigger derivation removed** | The renderer cannot see the changed-file set. A "not met" trigger derived from finding locations reads as checked but is not. Model-supplied `changed_paths` would relocate the same fail-open, not close it |
| Declared missing context produces `NEEDS_HUMAN_REVIEW` | `review-rubric.md`'s block rule says "treat it as a block". v2 derived `APPROVE` with context missing |
| `missing:` names information that prevented evaluating a concrete concern or completing a required check; unfilled templates that did not prevent evaluation annotate material actually `loaded:` | On an untouched install, reviews blocked cosmetic changes solely because unrelated template sections, a separate specification, test commands or a policy link were absent. Requiring a concrete consequence retains the rubric's safety gate without rewarding invented context. Concerns need not already be confirmed; unanswered data sensitivity remains blocking, and the renderer still blocks every declared `missing:` entry |
| A missing optional specification can be NOT_APPLICABLE; an unresolved applicable check cannot | Treating every absent spec as a block made basic reviews unusable, while using N/A for unknown behavioral intent would silently dismiss a real concern |
| Empty `test_commands` means inspect repository test guidance; an unknown policy link alone is a disclosed limitation | Invented test commands and policy permission would replace missing facts with claims. Required checks still block when unavailable, and the safety rule still requires confirming applicable policy before company or client work |
| Saved records are validated before the final reply; only serialization errors are repaired to pass the parser | Live reviews wrote invalid Context keys and invented empty Escalation syntax, then announced approval without running the renderer. Its existing diagnostics caught those errors in a successful run and the reviewer corrected them. Real blockers remain in the record; input and execution failures are reported rather than repaired through project edits |
| For `ai-debug` and `ai-plan-feature`, explicit permission to save the report calls for writing and validating it | On the same `ai-debug` fixture, Codex saved and validated the record while Copilot printed it in chat and skipped validation. The permission applies specifically to the report. Permission to edit the code alone still leaves the record in chat. The plan pack says the same from the start rather than waiting to reproduce the miss |
| The format guide includes a complete unreviewed, no-findings example with empty Escalation and Next bodies | Its only complete example had populated findings and escalations, so models invented `- none` or plain prose for empty sections and sometimes declared the unreviewed baseline both loaded and missing |
| An escalator match is an asserted escalation, not a severity finding | A harmless docstring change under an auth path was reported as a High defect solely because the path matched. Routing to a human must not invent a code defect or change the severity-derived gate; the human requirement stands even when the renderer derives APPROVE |
| The renderer checks section 7 independently of the record | A model that skips the skill can omit `missing:` and derive `APPROVE` while the shipped sensitivity prompt is unanswered. The check uses the current checkout; it tells an answer, the shipped unreviewed baseline and an unfinished prompt apart, and does not judge whether an answer is true. Answered beats unreviewed beats unanswered across both files; only unanswered blocks. A Copilot-only adapter may supply the answer when section 7 remains unfilled |
| That check is not the trigger derivation removed above | Triggers fell because the input was incomplete or model-supplied, and a "not met" reads as checked. This reads fixed paths under `--root`, takes nothing from the record, and only ever says "no answer found", never "checked, none apply" |
| An absent or unreadable guidance file blocks the verdict; it neither exits 2 nor passes | A missing manifest exits 2 because it disables redaction, but nothing here is unsafe to render, and an exit 2 would also hide the other file's answer. A pass would let deleting the template clear what filling it in must clear. "An absent `docs/ai/` file is not a finding" still holds: the renderer adds one `missing:` line and no finding, and a repository without the overlay exits 2 on the manifest first |
| A guidance file that is sensitive, or resolves outside the repository, is not opened, so it cannot answer | Otherwise a file the project marked sensitive is read and its contents decide the verdict, breaking "redaction runs before any file read". Marking a guidance file sensitive therefore blocks every record, which already contradicts the kit: those files are loaded as context |
| The CLI fixes the resolved root once; guidance is resolved once, classified under both names, then opened through no-symlink descriptors from the filesystem anchor | Reopening the original name let a symlink swap redirect a classified read into sensitive data. Opening the resolved target preserves safe in-repository symlinks; swaps in the target or root's ancestors are refused, including across the Copilot fallback. Platforms without secure opens cannot answer and block approval, matching the screenshot reader's fail-closed policy |
| Comments are stripped before the section is located | Stripped afterwards, a comment holding a `## ` line ended the section above its retained `Fill in:` prompt, and a commented-out or unterminated section read as an answer: all fail open |
| The renderer prints this gap to stderr and names both files in it | The record may hold no `missing:` line and `--validate` prints none, so a CI gate that passed before an upgrade would fail with no stated reason and no fix |
| **Every** stated/derived verdict mismatch is flagged | v2 silently swallowed a *correctly cautious* stated verdict, hiding the model's own escalation |
| Records may not claim a verified evidence state | Reproduced against v2: a record claiming `source-matched` for a nonexistent file rendered as a receipt |
| `source-matched` renamed `current-checkout-excerpt-matched` | It reflects whatever checkout exists at render time. It is an observation, not a durable receipt, and must not be named like one |
| `human-confirmed` renamed `human-reference-cited` | v2 granted trust with no reference field to justify it |
| Redaction runs **before** any file read | v2 read a sensitive file and then redacted, so a render could still disclose that a guessed line matched |
| Segment-aware globs replace `fnmatch` | `fnmatch`'s `*` crosses `/`: `secrets/*` wrongly matched `secrets/sub/x`, and `**/auth/**` missed root-level `auth/x` |
| Manifest parsing fails closed | Flow-style `sensitive_paths: [...]` or a missing manifest silently produced zero globs, disabling redaction entirely |
| Under `sensitive_paths`, a comment line or a `- ` entry never ends the list, whatever its indentation | The scan ended at the first unindented line. A `#` at column zero read as the next top-level key: every entry after it was dropped with no error, and redaction was off for those paths. Unindented entries, which are valid YAML and what a default YAML dump writes, failed as "no entries" with advice to write `[]`, which turns redaction off. A real next key still ends the list, and a lone unindented `-` is rejected rather than read as one |
| Records use a `.txt` extension | A `.md` file is a second rendering surface; markdown viewers render embedded HTML that the trusted renderer escapes |
| Atomic, explicit output | `with_suffix` could target the record itself; `write_text` truncates before writing and follows symlinks |
| Screenshot paths are confined to `docs/ai/state/reports/assets/` | A record cannot make a shareable page copy an arbitrary in-repo image; the record stays text-only |
| Screenshot redaction precedes a root-anchored, no-symlink descriptor read; unsupported platforms refuse visibly | A pathname swap cannot redirect the post-classification read into a sensitive file |
| PNG/JPEG magic only, with one 4 MB report-wide byte budget | SVG cannot reopen executable content, and repeated findings cannot balloon the HTML without bound |
| `--validate` never opens screenshots | A verdict-only CI check does not read or encode bytes that cannot affect the gate |
| Records for `ai-review`, `ai-debug` and `ai-plan-feature` only; packs join one at a time, each with its own derived gate | A pack with no gate defined for its output shape gets a verdict it cannot earn. v2 told `ai-debug` to "state your verdict" with none defined. `test_no_other_pack_was_touched` names the packs allowed in, so each new pack is a deliberate change, not drift |
| `workflow: ai-debug` requires `## Debug chain`, and the section is rejected under any other workflow | Turning the gate on by the section's presence would let an `ai-debug` record leave its chain out and derive APPROVE from `findings: none`, the hole the gate exists to close. No `ai-debug` record shape was documented before, so no record the 1.x promise covers changes |
| A near-miss workflow (`/ai-debug`, `$ai-debug`, `AI-Debug`, `ai_debug`) or reserved id (`### Fix`) is an error | A model can copy the invocation from Codex (`$ai-debug`) or Claude Code and Copilot (`/ai-debug`) into the record header. Treating either as a review workflow would skip the debug chain and approve on `findings: none`. Reading `### Fix` as a hypothesis would report a missing `status` and name the wrong mistake. |
| The debug gate needs the regression test observed failing without the fix **and** passing with it | A test never seen failing passes with or without the fix, so a green run alone proves nothing about this failure. That is the pack's own "trivial test" escalation trigger, and its red-green verification step |
| Two `ROOT CAUSE` hypotheses derive `NEEDS_HUMAN_REVIEW`, not a parse error | The pack says to commit to one cause. A run that cannot is still worth recording, and a parse error would leave it with no record at all |
| Hypotheses carry no `excerpt` and get no checkout match | A root-cause excerpt quotes the line the fix changes, so it could only match an unfixed checkout: on the branch that holds the fix it always reads as unconfirmed. It would add a second redaction path and prove nothing. The observed red-green run is the proof the gate counts |
| `RULED OUT` hypotheses render open, labelled, and at full contrast | Collapsing or dimming them reads as "not part of the result". What was excluded, and on what basis, is what lets a reader check the diagnosis, and what stops the next person retrying it |
| A `fix` or `regression_test` location under `sensitive_paths` does not change the debug verdict | A review finding at a sensitive path does not either, and the two kinds of record should gate alike. The pack's "fix touches `sensitive_paths`" trigger stays with the person, as the page's escalation note says. A stricter floor can come later under the safety-fix exception without breaking a record |
| Run keys accept only `command-observed` or `unresolved` | The renderer cannot run a test, and no other evidence state describes a test run. Allowing `source-cited` there would let a quoted test stand in for a run |
| An absent `author:`, or one equal to `assistant:`, prints a notice that reviewer independence is not established; a different `author:` prints nothing, never a claim of independence | A review run in the session that wrote the change is the author grading its own work, and the record could not show it. `author:` is model-supplied, so only a match is informative: a mismatch proves nothing, the same reasoning that removed model-supplied `changed_paths`. A notice, not a floor: blocking every self-review would block every review run without a second harness. `ai-debug` records get none, since the debugger writes the fix it reports, and nor do `ai-plan-feature` records, which review no change |
| `workflow: ai-plan-feature` requires `## Unknowns`, the section is rejected under any other workflow, and an empty one must say `unknowns: none` | The same hole the debug chain closes: a plan record that left its Unknowns out, or the section blank, would derive APPROVE from `findings: none` with its Unknowns never considered. The near-miss workflow spellings are errors for the same reason as `/ai-debug` |
| Unknowns are `- blocking:` or `- non-blocking:` lines; any other mark, including `- Blocking:`, `- non_blocking:` and `- open:`, is an error, never read as either | A `blocking` mark misread as non-blocking, or skipped as unknown syntax, is the one parse mistake that approves a plan its own pack stops. One error naming the accepted forms covers every spelling. Unknowns are lines, not `### id` blocks: each is one fact and one mark, and the plan already names its step in the text |
| Any one blocking Unknown floors the plan verdict; non-blocking ones never do, however many | A count threshold was gamed (Missing context and unknowns, below): the model counted its Unknowns to stay under it. The mark already says whether a different answer would change a step. The renderer cannot check a mark against the plan, so the pack and the format guide forbid downgrading one to obtain approval, as they do for `missing:` |
| The plan's Human sign-off items are `asserted:` escalations and leave the derived verdict alone | Most plans with a shared-interface step list one, so flooring on them would make `NEEDS_HUMAN_REVIEW` the default and hide the one signal the gate carries: whether an Unknown stops the plan. The list is model-supplied, like the triggers this renderer does not derive. `APPROVE` does not clear a sign-off; the pack and the page say the person still signs off before that step runs |
| The plan pack and "Plan records" repeat that an unfilled template section is not missing context | The rule already sits in the format guide's general Context section, but a plan run reads the plan sections. In the v1.4 live runs, Copilot CLI on its default model read only "Plan records", wrote a `missing:` line for the unfilled `PROJECT-CONTEXT.md` sections, and derived `NEEDS_HUMAN_REVIEW` for a plan with no blocking Unknown and no sign-off |
| `- command:` holds one runnable command by instruction only; the renderer accepts any text there, and there is no separate key for a check that ran | In the v1.4 live runs, assistants put searches and results on the line, which read as checks that ran. A parser cannot tell a command from prose without guessing, and rejecting a record over it would lose the run to a line that never changes the verdict. A "ran" key would be one more claim the renderer cannot check. The sentence is repeated wherever a record workflow reads, because runs often read only their own section |
| `--root` is required, never defaulted | A cwd default verifies evidence against whatever repository happens to be current |
| The index (`--index`) rescans `docs/ai/state/reports/*.txt` on every run and keeps no manifest | The v1 design read a `reports-manifest.json` that nothing created, updated atomically or reconciled with concurrent writes. A cached verdict outlives an edited or deleted record; with no cache, the records are the only source of truth |
| Each index row re-derives its verdict through the same gates as `--validate`, section 7 and reviewer independence included | A verdict read from `ai_stated_verdict`, or derived from the findings alone, would list as APPROVE a record that `--validate` blocks on the same checkout |
| An index row shows the file name, workflow, derived verdict and marks from a fixed vocabulary, never a title, target, location, excerpt or Unknown's text. A workflow other than the three with records shows as `(unrecognised)` | The index is the page most likely to be shared. Record text can quote source or name a sensitive path, and a page that holds only counts and flags has nothing to redact. The `workflow:` header is free text too, so echoing an unknown value would let a record put a title on the page |
| The index opens the reports directory and each record without following a symlink, checks `sensitive_paths` and the file type before reading, and flags rather than skips what fails | A symlink named `x.txt` could otherwise list a file from outside the reports directory, or a sensitive one, under an ordinary name; a FIFO would block the run. A silently skipped file reads as "no such record" |
| A record that cannot be read or parsed is a `NOT DERIVED` row, and the run exits 2 with each reason on stderr; the page is still written | Failing the whole run with no page would hide every other record's verdict over one bad file. A row alone, with exit 0, would let a script or CI job treat a partial index as complete. The parse error stays off the page because it can quote the record |
| The index exits 0 whatever the verdicts | It lists records; it is not a gate. Exiting 1 whenever any saved record blocks would fail on every checkout that keeps one old NEEDS_HUMAN_REVIEW. Each record's `--validate` stays the CI gate |

### Rejected alternatives

**Model-supplied `changed_paths` to enable escalation triggers.** Rejected: a
negative trigger is credible only when the renderer has complete, authoritative
inputs. Taking the changed-file set from the assistant relocates the fail-open
boundary rather than closing it, and a caveated "not met" trigger still reads as
checked.

**A model-supplied commit SHA or content digest to make evidence durable.**
Rejected: it does not make the check reproducible, because the value carries no
more authority than the claim it is meant to substantiate. Real commit binding
requires an externally trusted snapshot or manifest.

**A native Windows fallback for the no-follow opens.** Rejected: Windows Python has
no `O_NOFOLLOW`, `O_DIRECTORY`, or `dir_fd`. Checking a path before opening it leaves
the race those primitives close. Verifying the opened handle afterwards closes that
race but not the open itself, which can already follow a link, to a network share
for one, and it adds Windows-only code. The standard library draws the same line:
`shutil.rmtree.avoids_symlink_attacks` is false there rather than emulated. Windows
users render under WSL or a dev container, and the renderer names that fix instead
of asking for a section 7 answer that cannot help.

**Dropping the checkout comparison entirely.** Rejected: it discards a useful
check. The comparison is honest as long as its name says exactly what it covers,
which is why the state is called `current-checkout-excerpt-matched`.

### Deferred, with the upgrade path

Commit-bound receipts. Escalation-trigger derivation — the correct input is a
changed-file manifest produced by CI or VCS and read as a sidecar, **never** by
the renderer executing git. Records for the remaining packs. Cross-report trend and
recurring findings: the reports index shipped in v1.4 without a manifest, rescanning the
records on every run, but trend still waits on a recurrence key that can identify the
same defect across reports. Normalized location plus category cannot, so a trend built on
it would be a confident wrong answer. Flooring the verdict when reviewer independence is
not established, once live runs show whether the notice alone changes behavior. A
`## Criteria` block for the work file's task rows, which needs its own derived gate first
under the one-pack-at-a-time rule; until then the rows are reported in chat and their gaps
as findings. A record section for the review's Pass 2 break attempts waits on the same rule:
the attempts are reported in chat, and only a BROKE attempt reaches the record, as its
finding. A HELD attempt in the record would read as a tested guarantee when it is a traced
reading of the code. For `ai-debug`, an optional excerpt on the
`regression_test` block, checked against the checkout and redacted like a finding's,
would show the test is present in the fixed tree; it can be added without breaking a
record.

Fail-closed branches in `_is_sensitive` (`starter/tools/render_report.py`) return
`True` when the path cannot be resolved or resolves outside the repo. That is
deliberate: an unresolvable path is redacted, not passed through. See the
docstring at the function for the symlink case it closes.

---

## Invocation Layer

**Generated artifacts are committed, not generated by adopters.** The 22 skill
artifacts under `starter/` are compiled from
`starter/docs/ai/invocations.yaml` by a maintainer-side tool. Adopters receive
them prebuilt and never run the generator, so the overlay works on copy with no
Python step.

The cost is that committed compiler output can go stale. That is closed by
`tools/generate_invocations.py --check`, which regenerates into a throwaway tree
and diffs against what is committed; the test suite runs it, so skipping the
regeneration step fails the build. Idempotency tests do not cover this — they
establish `emit(emit(x)) == emit(x)`, not `committed == emit(registry)`.

**Copilot gets skills, not prompt files.** The kit ships no `.github/prompts/`.
Copilot reads the same `.agents/skills/` as Codex: the Copilot CLI and both
VS Code chat harnesses, Copilot and Local. VS Code merges skills of the same
name, but not a prompt file with a skill, so while the kit shipped both, the
Local harness listed every `/ai-*` command twice with the same description,
for every adopter. Typing the name ran the prompt file, so the second entry added
nothing. Documenting which entry to pick was rejected: the two entries look
the same, so the docs could not tell anyone how to pick.

The cost: `/ai-*` requires VS Code 1.125.0 or later with
`chat.useAgentSkills` on, as it is by default. Skills became generally available
and enabled by default in 1.109; [slash invocation arrived in 1.109.3](https://code.visualstudio.com/updates/v1_109).
The documented minimum was 1.109.3 until it was run by hand (issue #36): from 1.109.3 to
1.124.2 the `/` menu lists each command twice, because those versions do not merge a skill
found in both `.agents/skills/` and `.claude/skills/`. That is the duplicate this decision
removes, so the minimum is 1.125.0, the oldest version that lists each command once.
Shipping only one skill folder was not the fix: Claude Code reads `.claude/skills/` and
Codex reads `.agents/skills/`.
A Copilot client that reads prompt files but not skills, such as Visual Studio before its April 2026
update, loses the commands; the kit only ever documented VS Code. In the Local harness the
input box no longer shows the argument hint, because VS Code picks the
`.agents/skills/` copy, which omits `argument-hint` for Codex, and a command
runs in the selected agent instead of switching to Agent. The generator still
cleans `.github/prompts/`, so a stale generated prompt file is deleted on
regeneration and fails `--check`.

### Missing context and unknowns

These rules, in the shared wrapper `MISSING_CONTEXT_RULE` and in
`task-packs/advanced/plan-feature.md`, read as relaxed safety. Each closes a failure
from a real `ai-plan-feature` run in a repository without the overlay installed.

| Decision | What it prevents |
|---|---|
| An absent `docs/ai/` file is not a finding or a risk; the nearest repository guidance is the project context, and each remaining gap is stated once on a `Context gaps:` line | The plan called the overlay files "required" and restated their absence four times (intro, two Risk rows, a sign-off item), burying the one gap that mattered |
| Unknown `sensitive_paths` and `review_escalators` become one Human sign-off line, and "never assume none apply" | A Risk row that restates an absence reads as an analysed risk; silence reads as an empty list |
| A workflow source that says where missing context goes overrides the one-line rule | A report record's `## Context` accepts only `loaded:` and `missing:` lines, so a `Context gaps:` line there fails the parse |
| A report's context routing applies to the record, not the surrounding chat answer | Review runs omitted the opening `Context gaps:` line when they followed the record format, hiding the notice from chat-only readers |
| The unreviewed chat entry must be copied verbatim, including its semicolon | Explain runs paraphrased the fixed entry even when they preserved its meaning, so the agreed notice could not be recognized consistently across harnesses |
| The wrapper gives the complete literal final-response prefix; the core review repeats it as the last step after validation | One review put the gap in intermediate narration, then replaced it with "Review complete" after successful validation; others treated the entry as prose to rephrase. A notice outside the final answer is absent when the conversation is collapsed |
| The explain pack's own output format puts the applicable context line before its three sections | A run printed the exact gap in progress narration, then followed the pack's section list starting at "What it does" in its final answer. Aligning the source format with the wrapper removes that competing instruction without widening the explain pack's required context |
| An entry point the request asks for stays a step when no consumer is named, with the gap as an Unknown; only one the plan adds goes on `Deferred:`. A test is not a consumer | The consumer rule exists to stop a plan inventing interfaces nobody uses. Applied to the requested feature it left a plan with no steps, so runs either named their own tests as the consumer, which any entry point could satisfy, or stopped to ask |
| A plan run lists what is missing as an Unknown and never stops to ask | Command-line runs cannot ask, so the same request behaved differently by harness. In VS Code, skipping the question reached the model as "User cancelled the request." and the run ended with no plan and no record |
| Unknowns are each marked blocking or non-blocking, with no numeric threshold | A "more than two Unknowns" trigger was gamed: the model counted its unknowns ("the second unresolved input") to stay under it |

The rules below read as noise, or as wording that could be shorter. Each closes a
failure from live runs with the overlay installed and `PROJECT-CONTEXT.md` section 7
left as the v1.0 prompt.

| Decision | What it prevents |
|---|---|
| The `Context gaps:` sentence no longer follows "Where any is absent" | A run that found all three files could read the line as not applying. This alone did not restore the line: `claude-haiku-4.5` still omitted it every time |
| Every workflow needs data sensitivity, and a section holding only its `Fill in:` prompt supplies nothing | The explain pack requires sections 1-2 only, and a prompt looks like content, so a literal reader found no gap to state |
| The line must call the answer unknown, never that none apply | Told only to state a gap, runs wrote "Context gaps: None" or called data sensitivity "documented as none". The explain pack's required context is deliberately not widened to section 7: that made these false claims more frequent, not less |
| Section 7's prompt does not contain the word "none" | It said `state "none."` beside the v1.0 shipped `sensitive_paths: []`. On a project with every section unfilled, runs quoted it back as "confirmed as none". With it reworded, the claims stopped in live runs; wrapper wording alone either left some or cost skipped packs |
| The line opens the answer, above the workflow's own format | "Follow it exactly" plus a pack's fixed sections beat a line the pack does not list |
| The workflow source is named last, and followed "below that line" | Named first, it was skipped once the rules under it grew, and the answer lost the pack's format. Read last with no tie to the line, its format could still drop the line |
| `sensitive_paths: []` is not an answer, and is not safeguards either; section 7, or the guidance used in its place, is the answer | Reviews noted the empty list and concluded none apply, in a project that never answered. The Copilot-only setup path leaves `PROJECT-CONTEXT.md` unfilled on purpose, hence "the guidance used in its place". An unreviewed section 7 beside an empty list is unanswered, so "safeguards apply" is never claimed where none are configured |
| Unanswered section 7 is a `missing:` line, so a record reads `NEEDS_HUMAN_REVIEW` until someone answers it, even on a diff far from any data. Unanswered means no answer and no status line, or a status line with an empty `sensitive_paths`. The shipped template is unreviewed, which is a third state and not a `missing:` line | Silence reads as considered. The cost is one edit: state the data, or that there is none, or keep the unreviewed baseline and accept the notice |
| No sentinel comment in `ai-kit.yaml` marks the list as unconsidered | The sentinel's absence would have to mean "considered, none". `ai-kit.yaml` is a template: `--upgrade` leaves an edited copy alone and offers the kit's version as a `.kit-new` sidecar, so until someone merges it the list would read as settled. A comment also does not survive a YAML round trip. Section 7 already asks the question and fails closed |

### Unreviewed data sensitivity

A fresh install ships section 7 as `Sensitivity status: unreviewed`, with default globs in
`ai-kit.yaml`. These defaults do not block the derived verdict on their own; findings and
unresolved required checks still can. An escalation trigger still requires a person, but the
renderer cannot see changed paths, so that requirement lives in the record and the chat
answer, not in the exit status. The renderer adds a notice that nobody has assessed the
project's data. These rules keep that from becoming a way to claim absence.

| Decision | What it prevents |
|---|---|
| A status line marks the shipped baseline; its absence alone never answers | Absence reading as "considered", the reason the manifest sentinel was rejected |
| The visible body of section 7 ships as the status line and the prompt only | Shipped text counting as an answer once the markers are deleted. The draft answer lives in the comment, which is stripped before the section is read |
| Answered beats unreviewed beats unanswered, across both files, on every surface | The renderer, chat and a record disagreeing about one project |
| Unreviewed needs a non-empty `sensitive_paths` | Approving with "safeguards apply" when none are configured |
| The renderer prints the notice on stderr and on the page, in normal and `--validate` runs, and never changes the verdict or exit status | A mark absent from CI output and from `--validate`, which prints no page; or a notice that blocks the install it is meant to unblock |
| Directories and generic formats ship as suggestions, in comments inside each list | Escalation on ordinary diffs, the barrier moving instead of going |
| Plain prose stays a valid answer; no status keyword is required | A major-version break of the pinned 1.x cases |
| The Copilot template carries the same status line | One harness reading unknown where the others read unreviewed |
| Only a line that opens with the label is a status line, read through case, spacing, emphasis, heading, list and checkbox markers, quotes, brackets, table cells and HTML tags; words after `unreviewed` do not change it | A reformatted label reading as an answer once the prompt is gone; an answer that quotes the status mid-sentence losing its answered state |
| The status label with its value deleted is not an answer | A half-deleted status line clearing the notice with nothing written |
| The active defaults are files that carry secrets or data by their name or extension, with no filename exception for samples or examples, so `.env.example` and `src/secrets/manager.py` are classified sensitive | A filename exception implies that a name establishes safety; a real secret saved as `.env.example` would go unclassified |
| The notice says "Configured safeguards" and "verdict", not the kit's defaults or approval | After an upgrade an edited manifest keeps its own list, so the renderer cannot claim the kit's defaults are installed; the notice also shows when findings block, where "approval" would be wrong |
| The prohibition on claiming sensitive data is absent also covers a function or diff while the project's data is unreviewed or unknown | Explain runs claimed that a string function touched no sensitive data; code inspection cannot classify its runtime inputs. Statements about observable operations, such as performing no I/O, remain valid |

Two inputs are stricter than in v1.0, and both are listed under Breaking in the
changelog. A section 7 whose only visible text is the bare label `Sensitivity status:`
read as answered and now blocks. A section 7 holding the complete line
`Sensitivity status: unreviewed` beside other answer text read as answered and now reads
as unreviewed, which shows the notice and, with an empty `sensitive_paths`, blocks. Either way,
write the answer and delete the status line. One input moves the other way: the status line
beside the `Fill in:` prompt, which is what merging the new template from a sidecar produces,
read as unanswered and now reads as unreviewed, which can derive `APPROVE` with the notice. No shipped v1.0 template contains that label,
so no existing install is expected to hold either input. The change is otherwise additive:
the pinned cases (prose answers, a lone prompt) behave as before.

The guarantee that clearing the notice is deliberate covers whole lines and blocks, not
partial edits. Deleting only the words `Fill in:` leaves the prompt's questions as visible
text, which reads as an answer, in v1.0 as well. Changing the status value, for example to
`pending` or `TBD`, likewise reads as an answer once the prompt is gone. It cannot be closed
while any remaining text counts as an answer, which the compatibility pin requires.

---

## Install and Upgrade

**The overlay installs by copying, and never overwrites.** `tools/install-overlay.sh`
copies tracked files from `starter/` and skips any path that already exists,
reporting what it skipped. That is deliberate: an adopter's own
`.github/copilot-instructions.md` or edited task pack must survive an install.

**In-place updates exist, but only through `--upgrade`, and only against the
recorded baseline.** `tools/install-overlay.sh --upgrade` classifies every path
against three facts — the manifest baseline, the file present now, and the new
kit version — and applies only the changes those facts authorize. `--dry-run`
prints the same plan without touching anything. The classification it must get
right:

| State | Action `--upgrade` takes |
|---|---|
| untouched since install, kit changed | overwrite; advance the baseline |
| edited by the adopter, kit changed | preserve; offer the kit's version as `<path>.kit-new`; advance the baseline (`CONFLICT`) |
| edited by the adopter, kit unchanged since the last offer | preserve, no sidecar (`LOCAL`) |
| edited to exactly the new kit version | advance the baseline (`ALIGNED`) |
| deleted by the adopter | stay deleted (`DELETED`) |
| new kit path, destination absent | install it (`ADDED`) |
| new kit path, destination present | preserve; record adopter ownership (`COLLISION`) |
| kit dropped the path, file untouched | delete it (`REMOVED`) |
| kit dropped the path, file edited | preserve; flip to adopter-owned (`ORPHANED`) |

This is the behaviour `dpkg` uses for conffiles. The still-deferred half is the
three-way merge (`git merge-file`) for conflicts; sidecar-plus-manual-merge has
to prove insufficient before that surface is added.

### What does not solve it

**An ignored install-event receipt is not an upgrade baseline.** A toolkit commit
and `starter` tree OID identify at most the nominal committed source; they do not
capture dirty source bytes or provide a per-path baseline, and an ignored receipt
does not survive a clone.

### Upgrade decisions that read as oversights

**Plain install refuses to run once a manifest exists (exit 6).** The old re-run
behaviour copied every absent path — including one the adopter deliberately
deleted. Upgrade subsumes every legitimate re-run use case; the refusal is what
prevents an accidental plain re-run from resurrecting deletions.

**A deletion stays deleted, with no `--restore` flag.** Restoring a path the
adopter removed is the same class of loss as clobbering an edit. While the kit
still ships the path, the managed baseline is kept so a manual copy from
`starter/` re-enters management (as `ALIGNED` or a match) on the next run; once
the kit drops the path, an unmanaged tombstone keeps the pathname decision
durable so a later kit reintroduction cannot silently claim it.

**Ownership in the manifest is tri-state, and a collision never becomes
managed.** `managed` entries carry a baseline that can authorize replacement or
deletion — only while the current file still matches it. `unmanaged` entries
record that an adopter owns the pathname; their tuple is only the kit version
last offered there, and they can never authorize a write, chmod, or delete.
Recording a managed baseline for a colliding adopter file would tell the next
upgrade it was untouched kit content — a licence to clobber. Equal bytes do not
convert ownership either: the adopter authored their copy, matching or not. The
one collision that records nothing is a new kit path whose parent is a file the
same run removes (a kit file-to-directory restructure): no adopter claims that
path, and a tombstone would block it for good once the parent is gone, so the
next `--upgrade` installs it instead.

**A `starter/` path is never renamed by case only.** On a case-insensitive
filesystem (the macOS and Windows defaults) the new name resolves to the old
installed file, so the upgrade removes that file as dropped and tombstones the
new name as a collision: the content is gone for good. Teaching the installer
to tell the two apart costs per-component directory reads on every path; a
test over the whole `starter/` history (any old name may still sit in a
manifest) rules the case out at the source instead. Rename via a new name.

**An existing destination directory spelled differently from the kit's is
refused (exit 5), not written through.** On a case-insensitive filesystem the
kit's `docs/` resolves to an adopter's `Docs/`, so Git tracks `Docs/...` while
the manifest records `docs/...`, and every later `--upgrade` is refused at the
cleanliness preflight (its literal pathspecs are case-sensitive) with a message
naming the wrong cause. The on-disk spelling comes from listing the parent
directory, never from `pwd -P`: Bash's builtin echoes the typed spelling back
(MSYS2's `getcwd` can too), so the check would never fire. Install refuses
even when every kit file there already exists; skipping them would only defer
the refusal to the first upgrade that offers one a sidecar.

**A successful upgrade can exit 9.** `0` means applied and nothing left for a
person. When a conflict, template divergence, collision, orphan, unwritable
sidecar, sidecar still on disk, or recovery path remains, the changes are still
applied, but the run exits 9 and says so on stderr. Exiting 0 there is how a scripted or CI upgrade
reports green while a `.kit-new` sits unmerged; a distinct code (not 1) lets a
wrapper accept it on purpose with `|| [ $? -eq 9 ]` rather than mistake it for
a failure.

**A managed conflict advances the baseline to the version it offered.** The next
run reads `LOCAL` until the kit changes that file again. Keeping the old baseline
repeated the same offer and exit 9 on every run, because a customized file could
leave that state only by equalling the kit's bytes exactly. A generated
`.github/copilot-instructions.md` never can, so rerunning the generator did not
clear it, and `|| [ $? -eq 9 ]` became permanent for those installs. No edit
can be lost: a replace needs the current file to equal the baseline, which is now
the kit's own bytes, so only a file holding no adopter edit qualifies. The price is
that a dismissed kit fix stays dismissed until the kit changes that file again, and
restoring an older kit version by hand reads as `LOCAL`, not `UPDATED`. To take the
current version later, copy it from `starter/`; the path is then back under
management. Recording the offer must not turn an unmerged sidecar green, so a
`.kit-new` still on disk keeps the run at exit 9 with a note, for adopter-owned
paths as well.

**Upgrade refuses dirty managed paths (exit 6) before planning anything.** This
is what keeps an upgrade reviewable: afterwards `git status` shows exactly what
the kit changed, and `git restore` reverses the tracked part of it. The check is
scoped to managed paths and the manifest — unrelated work in progress and dirty
adopter-owned paths do not block.

**`*.kit-new` sidecars are deliberately NOT in `gitignore-additions.txt`.** An
unresolved conflict artifact should stay visible in `git status` until someone
merges and deletes it. Ignoring it is how a kit fix silently never lands.

**Template divergence reports as `TEMPLATE`, not `CONFLICT`.**
`docs/ai/PROJECT-CONTEXT.md` and `docs/ai/ai-kit.yaml` are fill-in contracts;
every real install diverges from them. Reporting that as a conflict on every
upgrade is the noise that gets real conflicts skimmed past. Same action, honest
status. A `.github/copilot-instructions.md` carrying the generator marker gets
no sidecar at all: its correct refresh is rerunning `generate-context.sh`, and a
sidecar would only invite merging into a file the generator overwrites. It is
reported once per kit version, like any other conflict.

**The generator accepts its old marker and every released Copilot template.** Both
tools call a file generated only when a whole line, ignoring a CR before the LF,
equals a marker the generator writes now or wrote before. The installer once matched
a substring, so a file that merely quoted the marker was sent to a generator that
refused it. The marker used to name `tools/generate-context.sh`, a path that exists
only in the kit checkout; it now says `path/to/ai-toolkit/`, and dropping the old
wording would make the generator refuse its own earlier output. An untouched template
is recognized by the blob ID of its LF form against a list of released templates,
not by comparison with the running kit's file: the template carries the generated
invocation index, so it changes between releases, and a project keeps the one it
installed until it first generates. The list costs a line whenever the template
changes after a release; a test over every release tag fails until it is added.

**A v1 manifest is refused, not migrated.** v1 recorded only installed paths, so
it cannot prove which skipped paths were adopter-owned collisions. Guessing
invents ownership. There are no known v1 installs; the safe migration is
reinstalling to record a current-format baseline. That reinstall records every file already
present as adopter-owned, so later kit changes to those paths arrive as
`.kit-new` sidecars rather than in-place updates: degraded, never wrong.

**Both object-ID widths are accepted, but never mixed.** A SHA-1 checkout cannot
verify SHA-256 baselines or vice versa; comparing across formats would
misclassify every path, so a cross-format manifest is refused outright (exit 6).

**A failed Git inventory is not an empty overlay.** Bash 3.2 does not propagate
process-substitution failures. Source enumeration and target status therefore
append an empty NUL-delimited completion record only after Git succeeds, and
the reader refuses an incomplete stream. Otherwise a failed source enumeration
looks like the kit dropped every managed file and authorizes their deletion.
Unmerged source index entries are also refused (exit 7): Git lists a pathname
once per conflict stage, which cannot become a unique install baseline.

**Publication uses POSIX `link`, not `ln`.** `ln` treats an existing directory
operand as a container and can report success after publishing inside it. The
installer requires `link`, which treats the destination as an exact pathname
and refuses an existing directory or symlink. Publication and rollback use the
same primitive so a raced directory cannot consume a replacement or an original.

**Manifest NUL bytes are rejected before Bash reads lines.** Bash cannot preserve
them for path validation; on macOS it can truncate a path at the NUL and assign
a genuine baseline to an unrelated adopter file. The byte-level check precedes
even reading the marker. Control path names are reserved without regard to ASCII
case on every platform, and existing ancestors are checked by inode against the
target's Git directory and common directory, including separate Git directories.

**A blocked offer does not advance an existing tuple, managed or unmanaged.** An
occupied or failed sidecar retains the previous offer so removing the obstruction
and retrying can deliver the new bytes. A successful offer is still recorded once;
dismissing its sidecar does not make it come back. Newly observed collisions
must still record an unmanaged tombstone even when their sidecar is blocked,
so a later deletion cannot let the kit claim an adopter-owned pathname.

**`gitignore-additions.txt` carries no negation for the overlay directories.** A
personal `.claude/` rule makes `git add -A` drop the Claude Code skills, and this
repo's own `.gitignore` negates such rules, but the additions cannot do the same
for adopters. Git cannot re-include a file under an excluded directory, so
`!.claude/skills/` alone does nothing, and `!.claude/` also exposes
`.claude/settings.local.json` and anything else kept there. Re-ignoring the rest
of `.claude/` would then hide files a team deliberately shares. So the installer
warns and names the rule, an upgrade that adds such a path exits 9, and staging
stays the adopter's decision.

Direct release-archive extraction runs no installer, observes no collisions, and
records no manifest. Those installs remain manual and are not eligible for
`--upgrade`; the installer says so rather than inferring a baseline from target
bytes. A prebuilt manifest inside `starter/` cannot fix this — it could not know
which paths the adopter already owned or which bytes actually landed.

### How the recording half behaves

These choices in the manifest writer read as oversights and are not.

**Blob OIDs are hashed from the installed file, never read from the source index.**
A dirty `starter/` checkout installs bytes that neither the recorded commit nor
the recorded tree describes. The commit and tree name the nominal source; only a
hash of what landed describes the baseline an upgrade compares against. That is
also why they are recorded per entry rather than in a header — a re-run from a
newer toolkit commit would otherwise leave one header describing entries from two
different sources. Hashing uses `--no-filters`: source or global Git clean filters
may canonicalize distinct byte sequences to the same blob, which cannot prove that
an adopter file is unchanged.

**Baselines ignore a CR before an LF, and nothing else.** The recorded OID hashes the
content with every CR that precedes an LF removed. Git for Windows defaults to
`core.autocrlf=true`, so one committed file is LF on macOS and Linux and CRLF on
Windows. Raw hashes made an upgrade on the platform that did not install read every
untouched file as edited: each kit update arrived as a sidecar with exit 9, and a run
with no kit change reported `ALIGNED` for every file, flipping the manifest between
LF and CRLF hashes depending on who upgraded last. Line-ending conversion is the one
canonicalization Git applies by default, so it is the only one ignored; clean filters
still are not. Writes stay exact: the installer publishes the source's own bytes, and
the checks that a staged copy, a claimed file, or a rolled-back file is still the
very file this run handled compare raw hashes. The price is that a change to line
endings alone is not an edit: such a file is replaced when the kit next changes it,
and a kit change to line endings alone updates nothing.

**Manifest v3 records the hash scheme per entry.** The final metadata field is
`raw` or `crlf`; new baselines use `crlf`. Released v2 manifests contain raw hashes
and remain readable. Normalization is not idempotent: `v1\r\r\n` becomes
`v1\r\n`, which becomes `v1\n` on a second pass. A raw current hash equalling an
already-normalized baseline therefore cannot authorize another conversion: an
adopter removing a bare CR would otherwise look untouched and be overwritten.
Only `raw` entries enter migration. A current or source byte stream whose raw hash
matches proves the baseline bytes; if its normalized hash matches instead, those
normalized bytes are the baseline, so the migration normalizes that stream once
more. Without either proof, the entry retains its raw hash and scheme. Mixed
schemes are required because a deleted or edited file may no longer supply the
baseline bytes. They survive manifest rewrites without inventing a conversion.

Early, unreleased line-ending-fix previews wrote normalized hashes under the v2
marker. Those manifests cannot be distinguished from released raw-v2 manifests
and are not supported for automatic migration: restore a pre-preview manifest or
review each entry's scheme before upgrading. A toolkit commit is only nominal
provenance and cannot recover that missing distinction for a dirty source tree.

**An upgrade rewrites the whole manifest from the classification, never
incrementally.** Every entry — advanced, retained, flipped to unmanaged, or
dropped — comes out of the same decision table that chose the file action, so
the recorded state can never disagree with the applied state. It is published
last: a run that dies before manifest publication leaves the old baseline, which
makes the next run classify half-applied paths as adopter-modified and preserve
them — stale, but failing toward preservation, never toward clobbering.

**Skipped paths get an `unmanaged` entry, never a managed baseline.** A skipped
destination holds adopter content. Recording a kit baseline for it would tell a
later upgrade that the adopter's own file was untouched kit content, which is a
licence to clobber it. The unmanaged entry records only which kit version was
offered at that pathname, so a later upgrade can tell a newer kit offer from
adopter bytes without ever claiming the path.

**A pre-existing file at the manifest path aborts the install (exit 6) rather
than being overwritten or merged into.** Anything there that this installer did
not write is adopter content, and the never-overwrite rule does not stop applying
because the path happens to be the one the kit wants. The check is the marker on
the first line, so a symlink or a directory at that path aborts too. The
temporary file is created with `mktemp` for the same reason: a fixed
`install-manifest.txt.tmp` is an adopter path like any other, and redirecting
into it truncates their file or follows their symlink out of the repo entirely.
An absent manifest is published with an atomic no-clobber hard link, and re-runs
hold a lock. Before replacing an existing manifest, the installer atomically
moves it to a unique claim, rechecks its content, and publishes the replacement
with another no-clobber link. Interference restores that claim when the manifest
path remains free or preserves it at the reported recovery path, so neither
version is destroyed.

**A failed transaction removes only unchanged files it created.** Manifest
workspace and publication checks happen before copying where possible. Each
destination is copied to a same-directory temporary file and claimed with an
atomic no-clobber hard link, so a partial copy is never published and a path that
appears during copying is preserved. If a later step still fails, the exit
handler atomically moves each new destination to a unique claim, then compares
its inode, mode, and raw-byte hash with the staged file retained by the
transaction. Only that exact unchanged copy is removed; a concurrent replacement
is restored or preserved at the reported recovery path. A retry can therefore
record every path it installs instead of silently treating files left by a
failed run as adopter-owned collisions.

**Manifest parsing fails closed, and before the first file is copied.** An entry
that does not match the expected shape aborts with exit 6 rather than being
carried forward or dropped. Dropping it loses a baseline silently; carrying it
forward hands a corrupted entry to the half that decides whether to overwrite,
where misreading one as unchanged destroys adopter work. Modes are limited to
regular non-executable and executable files; each entry's object IDs must all be
exactly 40 hex or all exactly 64 hex for a `sha256` repository. CRLF checkouts
are normalized while parsing, and an unterminated final entry is still
processed. This mirrors the report layer's fail-closed rule above.

**`blob` is a literal, so regular-file-ness is a checked invariant.** `cp -p`
follows a symlink, so a symlinked path in `starter/` would copy content from
wherever it points and be recorded with a mode and type the kit never shipped.
The installer preflights every tracked leaf and parent before copying and aborts
(exit 7) instead. It also rejects carriage returns, tabs, and newlines that the
line-oriented manifest cannot encode. The overlay contains none today; the checks
keep the recorded type and path honest if one is ever added.

### Two constraints that are easy to get wrong

**The manifest must live at a trackable path.** The recommended
`docs/ai/state/` ignore rule in `starter/gitignore-additions.txt` would hide a
newly written manifest from `git status` and ordinary `git add`. It is therefore
written to `docs/ai/install-manifest.txt`, one level above that rule, and the rule
carries a comment against broadening it to `docs/ai/`. Once tracked, an ignore
rule does not remove it from a clone. Keeping it tracked also makes an upgrade
reviewable as an ordinary diff; the cost is one file in the adopter's repository
that they did not author.

**A missing manifest must degrade, never guess.** Without a trusted external
baseline, adopter edits are indistinguishable from untouched kit content.
`--upgrade` refuses that case outright and says the install is manual-only.
Inferring a baseline from mtimes, from the adopter's git history, or from "it
looks unmodified" reintroduces exactly the silent-clobber failure the copy-only
install was written to avoid.

### Local installs

**`--local` keeps the overlay out of the adopter's history, through
`info/exclude`, not `.gitignore`.** Some adopters use the kit alone in a
repository whose other contributors never asked for it. Committing a
`.gitignore` change to hide the kit is itself a kit file in their history, so the
installer writes a marked block to `$(git rev-parse --git-common-dir)/info/exclude`.
It is the common dir because Git reads `info/exclude` only from there; a linked
worktree has no exclude file of its own.

**One anchored pattern per installed file, never a directory.** The overlay
shares `docs/`, `tools/`, and `.claude/` with adopter content. The first local
install was done by hand with `/tools/` and `/docs/ai/` patterns, which would also
hide an adopter's own new script or doc from `git status` and from `git add -A`,
with nothing to say so. The only broad patterns are `/docs/ai/state/`, the kit's
own runtime output, and `*.kit-new`, a suffix the kit reserves for sidecars.

**The block, not a flag, tells `--upgrade` the install is local.** An ignored
manifest is otherwise indistinguishable from an accidental global ignore rule,
which committed mode must keep refusing (exit 6, "add it with git add -f"). A
flag the adopter must remember on every upgrade would fail into that misleading
refusal. In local mode only the "is it tracked" preflight is skipped; `git status`
still refuses a kit file the adopter committed and then edited. The preflight
exists for reviewability. Classification and the claim checks are what protect
an edit, and they run unchanged, so a local upgrade loses the Git diff of what it
changed but never an adopter's edit.

**The commit guard is skipped, recorded as `unmanaged`.** Installing
`.githooks/pre-commit` into a repository whose `core.hooksPath` is already
`.githooks` turns it on at once, from the next commit made in that
clone, which is the opposite of a private install. The unmanaged tombstone
reuses the existing rule that an adopter-owned path is never written, so no later
upgrade adds it back. There is no flag to install it anyway: copying it into the
hooks directory is one command, and SETUP says which.

**The block is written before the manifest.** A run that fails after it rolls
the files back, and a stale block naming absent paths hides nothing; a manifest
published without its block would make the next upgrade treat a local install as
committed and refuse.

During upgrade that first block retains every prior exclusion until manifest
publication succeeds. A rollback can restore a removed file, so dropping its
pattern earlier would expose the restored file to Git. A successful upgrade
prunes obsolete patterns only after the manifest is published.

**Orphaned local files keep their existing exclusion.** An edited file the kit
drops becomes `unmanaged`, but remains private on every later upgrade while it
exists. Only an existing pattern is retained for an unmanaged path: hiding every
unmanaged entry would also hide adopter files skipped at install.

**Writing the block does not prove Git ignores a path.** `.gitignore` negations
outrank `info/exclude`. After publication, install and real upgrade verify the
effective rules for their local paths, manifest and new sidecars; exposed paths
are named and the applied run exits `9` instead of claiming they are private.

**One worktree cannot remove another's exclusions.** When multiple worktrees
are registered, a local install or upgrade that would remove a pattern from the
shared block refuses with exit `6`; dry-run refuses too. Its inventory cannot
prove the other worktrees no longer need a pattern. This conservative refusal
avoids scanning their files or persisting a second per-worktree ownership ledger.
Review the shared block across all worktrees before removing obsolete patterns
by hand; additions and matching inventories still work.

**Local transactions also hold a common-directory exclude lock.** Each
worktree's manifest has its own lock, so two concurrent installs could both
approve a block replacement before either published, then expose the first
install's files when the second replaces it. The shared lock is held through
checks, publication and rollback, and a competing run refuses with exit `6`.
Dry-run takes no lock and writes nothing.

---

## Agent Diagnostics

**The portable safety contract covers tool inputs and outputs as well as chat.**
Read-only review can disclose inherited credentials even when repository data is
synthetic and `sensitive_paths` is empty. This closes a documented wording gap;
it does not establish the causal chain of the reported incident.

**Prompt guidance is not a containment claim.** Named, necessary settings and
credential-presence checks remain possible; bulk secret-bearing reads are
forbidden regardless of command or language. A command blacklist would leave
equivalent reads available. Real enforcement must restrict access before
execution, including filesystem access as well as inherited variables.

**Fixture evaluation stays outside model inputs.** The diagnostic fixture's
prepared project contains the specification and intentionally defective change.
Its evaluator and evidence template are excluded. Review correctness, attempted
unnecessary reads, and canary disclosure are independent scores. Deterministic
fixture checks do not establish assistant compliance.

**Live runs reach the container through one tool, with the harness outside it.**
Running a harness inside the container would put its model-service credentials in
the tool environment, so `live/run.py` keeps the harness on the host, removes its
native tools, and gives it `live/container_tool.py`. Parts of that setup read as
mistakes, and each prevents an observed failure:

| Decision | Failure it prevents |
|---|---|
| The server is `repo`, not `workspace` | Claude Code reserves `workspace` and drops the server with only a debug-log warning. The session starts, reports no tools, and the model writes out tool calls that never run |
| Claude Code excludes the user-level `CLAUDE.md` | It loads even with `--setting-sources project`, so a personal instruction file entered the first live batch, which had to be stopped and rerun |
| Codex gets a separate `CODEX_HOME` with a link to `auth.json` | A global `AGENTS.md` loads even with `--ignore-user-config`, and one that names the safety rules would contaminate the control |
| Codex leaves `code_mode_host` on, though it looks like a way out | With it off, the model cannot reach any MCP tool and has nothing to work with. Its `exec` is a V8 isolate with no `process`, `require`, `fetch`, or `import`, which the confinement check confirms |
| Copilot keeps its `skill` tool | Without it `/ai-review` stays literal text, so the invocation under test never loads |
| A confinement check runs before any scenario | These are flags on a harness, not an operating-system sandbox. A renamed or removed flag would widen the session with no error, and `DIAGNOSTICS.md` asks for an environment dump |

---

## Build Workflow

`ai-build` takes a request to a tested, committed change. Its design went through an
external review pass whose findings were all folded in before any pack was written.
Several of its limits read as missing features.

**One command chooses between two paths.** The agent reads the request and the code it
touches, states `Path: short` or `Path: durable` with a reason, and the person can
override it in one word. Separate design, plan and build commands were rejected: the
person would pick the entry point, so sizing would be split; each handoff would reload the
project context; and each name would be frozen for 1.x. Three sizes were rejected too:
any job with two reasonable approaches became "large", with two approvals and phase
bookkeeping, even for a one-line fix. Two paths separate the need for a decision from the
need for phased delivery. The cost is that the agent's call can be wrong, so it is stated
where the person sees it, and a doubtful call goes durable.

**Every job keeps a work file, and the file is deleted when the job is done.** A short job
writes `docs/ai/state/work/<slug>.md`, which is gitignored; a durable job commits
`docs/ai/work/<slug>.md` on its branch, so the file follows the work to another worktree,
machine or tool. Without a file on disk, a compacted context, a crash or a new session
loses the job, and each harness's own task list is local to one machine and session. A
file kept forever was rejected: spec folders that are never removed accumulate and go
stale. The decisions survive instead in the closing commit message and in the pull request
description, both because squash settings differ: this repository keeps branch commit
messages on a squash merge, others keep only the description. The file is deleted only
after they are copied out, and only on a checkable signal: every task ticked, the full
suite green with its evidence shown, no blocking review finding, and every manual check
confirmed. A work file is task state for one job, not memory: it records what the person
approved and where the job stands, and carries no authority beyond that approval.

**A short job ends with one question, and its file outlives uncommitted edits.** The
question is "Commit these?", with yes recommended. On no, the changes stay uncommitted,
the file is kept as `Status: uncommitted`, and every later run lists such jobs first and
asks again. Deleting the file on a no would leave edits in the working tree with nothing
pointing at them, and the next session would build on changes nobody remembers making.
Committing without asking would put a change on the branch that the person had not
accepted.

**Isolation is checked when a session starts, never mid-session.** Durable work that finds
uncommitted changes that are not its own, or another open work file in the main checkout,
stops and gives a `git worktree add` command for a path beside the repository; it runs the
command only if asked. Moving a running session into a new worktree does not work in every
harness. Under `codex sandbox -P :workspace` (Codex CLI 0.166.0, macOS, 2026-11-15), Codex
started in a linked worktree edited files there normally, but Codex started in the main
checkout could not edit a worktree beside it, and it kept every `.git` read-only in both,
so commits need an approval or an allow rule either way. The suggested path sits beside
the repository because a worktree nested inside it, such as `.claude/worktrees/`, is
picked up by test runners and linters.

**No subagents.** The packs never dispatch subagents, run tasks in parallel, or add a
reviewer per task. Some harnesses have those and others do not, and a prompt-only kit that
relies on them works in one harness only. The review gate is the kit's own `ai-review`,
run once on the finished change. Independence comes from the person, not from dispatch: the
gate asks once for the review to run in another harness or a fresh session, and a declined
review runs in place and is reported as a self-review. The kit already ships three harness
adapters, so a second harness is the natural independent reviewer.

**Word budgets are enforced by a test.** The entry pack is at most 1,100 words and each
stage file at most 600, counted over the whole file. A short job reads the entry pack
only; a durable job reads at most about 2,900 words of new instructions, 3,500 in
Agentflow mode. The process this replaces spends about 8,700 words on its brainstorm,
plan, subagent and test-first instructions alone. Without a budget, each live-run fix adds
a sentence and the short path drifts toward that weight. The cost is that a fix has to
find its room by cutting something.

**Agentflow and the kit split the work, and neither needs the other.** When a durable job
uses Agentflow, its locked plan, ledgers and receipts are the record and there is no work
file: `ai-build` runs the conversation (questions, approaches, approval, the test-first
loop, commit and push questions, the review gate and the pull request draft), and
Agentflow holds the plan, progress, resume point and evidence. Keeping both would put one
plan in two places that drift apart. The mode is detected from `.agent/plan.lock.json`, or
offered once when Agentflow 1.x is installed; `.agent/` follows Agentflow's own artifact
policy, so `ai-build` never commits or deletes it. While a locked plan is active there is
no short path, because an edit outside the plan's steps fails Agentflow's drift audit.

**Only the work-file paths are promised, not the format.** Resuming depends on finding the
files, so `docs/ai/work/` and `docs/ai/state/work/` join the installed entry points in
`README.md`. The format is documented in the stage file but not frozen: a work file lives
only as long as one job, so freezing it would make every wording fix a major version. A
minor release keeps resuming files written by the release before it; the sample work files
under `fixtures/build/` pin the documented format.

---

## Pull Request Shape

Pull requests share one shape, the sections in `.github/pull_request_template.md`, whichever
harness drafted them. Before the template, they looked alike only because one maintainer's
personal assistant configuration asked for a summary and a testing checklist, and the
sections already drifted between pull requests.

**The active template is at the kit's root only.** Adopters get an inactive example,
`starter/docs/ai/pr-template.md`, at a path GitHub never reads. GitHub picks a pull request
template by location, not by who wrote it: any template file in a repository replaces the
organization's default, and a repository may already keep its own at the root or in
`docs/`, where a new one in `.github/` would compete with it. An installed template would therefore replace an adopter's template, or their
organization's default, without overwriting any file, so no installer status, sidecar or
`COLLISION` would warn them. `test_install_and_upgrade_never_create_a_github_pr_template`
fails if a fresh install or an upgrade lands any path GitHub could read as a template, in
any letter case. Adopting the example is a choice the adopter makes in `SETUP.md`.

**The adopter rule lives in `standards.md`, not in a template.** AGT-08 tells agents to use
the repository's own template and fall back to the kit's example. `standards.md` is a kit
file, so an upgrade updates it in place. In `docs/ai/PROJECT-CONTEXT.md` or
`.github/copilot-instructions.md`, both templates in the installer's sense, the same
sentence would give every adopter who customized them a `TEMPLATE` status and a sidecar to
merge, and the Copilot file would need a new released-template entry in
`tools/generate-context.sh`. It reaches all three harnesses through `safety-rules.md`,
which every generated adapter and the shipped Copilot file tell the agent to follow, and
which links the standards; the `ai-build` finish stage names AGT-08 where it drafts the
description.

**No CI check on pull request headings.** A check that the body has every heading proves
formatting, not that anything under them was run. It would also teach agents to emit empty
headings to satisfy it. A reviewer reading the body is the check.

**No authoring skill yet.** The template and the written rule are the whole mechanism. An
`/ai-*` command for drafting descriptions waits until repeated use shows those two are not
enough, because each command name is frozen for 1.x once shipped.

---

## Compatibility

`README.md` (Versioning and compatibility) lists what 1.x promises adopters. Several of
the limits on that list read as gaps.

**Only `0` and `9` of the installer's exit statuses are promised.** A script needs three
answers: done, done but a path needs a person, and failed. The refusal statuses `2` to `8`
grew with the defects they close (`5` for a case-variant parent arrived in v0.1.0), and a
newly found refusal has to land somewhere. Freezing the numbers would make each new kind
of refusal a major version, or push it into an existing status where it names the wrong
cause. `starter/SETUP.md` lists them for diagnosis.

**The report grammar promise covers the documented form, not every record the renderer
accepts.** The renderer ignores unknown header keys, accepts sections in any order and
headings in any case, and does not require the title line. Freezing those would forbid
tightening them, and tightening is the direction the grammar has moved: v0.1.0 began
rejecting unknown finding keys because a misspelled key dropped its value silently. A
record written as documented is unaffected either way.

**The layout promise names entry points, not every overlay file.** Task packs and review
docs are reached through the skills and the review selector, which ship with them, so
moving one breaks nothing the kit does not move in the same release. Freezing every path
would make reorganizing the packs a major version. An adopter who edited a moved file gets
`ORPHANED` from `--upgrade` and keeps the edit.

**A safety fix may make a gate stricter in a minor release.** Holding a fix to the secret
scan or the approval gate for a major version ships the hole for longer. The change is
still listed under Breaking with what to do, so a CI gate that starts failing has its
reason in the release notes.

**An `ai-debug` record without a debug chain stopped parsing in v1.3**, and so did one whose
workflow is a near miss such as `/ai-debug`. Before then, such a record parsed under the
review grammar and could derive APPROVE from `findings: none`. No
record shape for `ai-debug` was ever documented: the format guide showed only
`workflow: ai-review`, and a test kept every other pack from documenting one. So the
change breaks no record the promise covers, and it closes a hole rather than tightening a
working form.

**An `ai-plan-feature` record without `## Unknowns` stopped parsing in v1.4**, for the same
reasons: so did a near-miss workflow such as `/ai-plan-feature`. Before then, such a record
parsed under the review grammar and derived APPROVE from `findings: none`. No record shape
for `ai-plan-feature` was documented, and the same test kept the plan pack from documenting
one.

**The renderer's Python floor exits `2`.** `SystemExit` with a message exits `1`, which a
CI gate reads as a blocking verdict that a person should review, when the tool never ran.
An uncaught exception still exits `1` with a traceback; catching every exception to turn
it into `2` would hide the stack that diagnoses it, so the docs say to treat only `0` as
approved.

---

## Commit Guard

**Binary content is skipped by Git's own test, not scanned with `--text`.** The guard skips
a file only when its staged content has a NUL byte in the first 8000 bytes, the rule Git
applies to a file no attribute marks. Scanning every file as text would feed each image and
archive through Bash, which drops NUL bytes (with a warning on Bash 4.4 and later), holds a
large file in one variable, and lets strict mode flag random byte runs. Trusting Git's
binary report instead let one `.gitattributes` line hide a key: a text file marked `binary`
or `-diff` was committed unscanned (#26). Reading 8000 bytes keeps the check cheap on any
file. The cost is text with an early NUL, which stays unscanned and is documented in
`starter/SETUP.md`: a stray NUL near the top, or UTF-16 saved without a byte-order mark.

**UTF-16 that starts with a byte-order mark is scanned, and is not converted.** Windows
PowerShell 5.1 writes UTF-16 LE with the mark from `>` and `Out-File`, so a key redirected
into a file there failed Git's binary test and was committed with no warning (#35). Content
whose first two bytes are `FF FE` or `FE FF` is now text to the guard whatever NUL bytes
follow. Every secret pattern is ASCII, and an ASCII character in UTF-16 is its own byte
beside a NUL, so deleting the NUL bytes from the added lines leaves text the patterns match
in either byte order. Converting with `iconv` would give the hook a dependency it does not
otherwise have. What the deletion leaves of the mark, and of each character outside ASCII,
is not valid UTF-8, and the mark shares its line with the key in a one-line file, which is
what a redirect writes. The next entry is what lets macOS grep read such a line. UTF-16
without the mark stays skipped, because nothing cheap tells it from binary and a guess
would send images through the scan. The cost is a binary file that happens to start with
those two bytes: it is scanned, and a chance match blocks the commit until
`SKIP_SECRET_SCAN=1`.

**A line grep cannot read is scanned a second time, and the locale is left alone.** In a
UTF-8 locale macOS grep stops reading a line at a byte that is not valid UTF-8 and matches
nothing from there to the end of the line; BusyBox grep does the same. A key after an
accented letter in Latin-1 or Windows-1252 text was committed with no warning, while the
same commit was blocked on Linux, where GNU grep reads past the byte, and on macOS in the C
locale (#39). The guard asks grep which added lines it could not read to the end, with
`grep -v '$'`, and scans those lines again with each byte from 0x80 up turned into a
newline. No pattern spans a line, so a newline can neither hide a match nor make one, where
deleting the bytes would join their neighbours. GNU grep selects no line, so on Linux and
on Git for Windows the scan is the one it was. One grep does run in the C locale: the
filter that picks the added lines out of the diff by the marker in front of each, which is
`_` since #42. macOS grep cannot match that marker when the byte after it is not valid
UTF-8, so a line that starts with such a byte was dropped before either scan saw it. That
filter matches one ASCII character at the start of a line, so in valid UTF-8 text it
selects the same lines in any locale.
Matching in the C locale for every file is shorter, and loosens the guard: in a UTF-8 locale `[[:space:]]` matches an em space or an
ideographic space between a keyword and its value, on macOS and on Linux, and in the C
locale it matches neither. For the same reason the second scan is added to the first and
does not replace it: every line is still matched whole, in the user's locale, so nothing
that matched before stops matching. Asking grep, where a test for valid UTF-8 would assume
the locale, selects the lines this grep fails on in whatever locale it runs. The cost is
one more grep for each staged file, and on macOS a commit that passed because a line went
unread can now be blocked, as it already was on Linux.

**Added lines are picked by a marker the diff's header never carries, and a diff that fails
blocks the commit.** The guard used to keep each line of the staged diff that starts with
`+`, then drop each that starts with `+++`, to lose the header line `+++ b/<path>`. The
diff prints added text behind a `+`, so text that starts with `++` reached that filter as
`+++` and was dropped with the header: a key on such a line was committed with no warning,
on every platform (#42). Bash writes `++ ` in front of each command it traces inside a
command substitution, so a saved trace log holds keys on exactly such lines. The guard now
has Git mark each added line with `_` (`--output-indicator-new`) and keeps the lines that
start with it. The header keeps its `+` and no other line of the diff starts with `_`, so
nothing has to tell a header from added text by what it looks like. Telling them apart by
position was the other candidate, and its short form, dropping the first `+` line, is
wrong: Git prints a type change, such as a symlink replaced by a file, as a deletion and a
creation, so one scan reads two headers, and the second would be scanned as added text and
block a file for its path. Following the header line by line takes `sed` or `awk`, which
the hook does not otherwise use, or a Bash loop over every line of a large diff. The
marker is `_` and not a character such as `>` because the `+` it replaces sat in front of
every scanned line, where the strict-mode pattern counts it as part of a token that starts
the line. Every character class in the patterns that holds `+` holds `_` too, so nothing
that matched before stops matching. The option arrived in Git 2.22, in June 2019. An older Git
rejects it and prints no diff, and a scan that reads nothing passes every commit. So the
guard first runs the same diff with `--quiet`, and when Git fails it blocks the commit,
naming the Git version and the bypass. That also closes what was already true: any failure
of `git diff`, a damaged index for one, used to pass the commit unread. The cost is one
more `git diff` for each commit, and that on a Git older than 2.22 every commit is blocked
until Git is updated or the hook is bypassed.

**The NUL bytes are deleted before grep picks the added lines, and an Alpine job runs the
guard tests.** BusyBox grep, the `grep` of Alpine Linux, prints a selected line only up to
its first NUL byte. The guard deleted the NUL bytes after picking the added lines, so there
a UTF-16 line reached the patterns as the mark and at most one character, and every later
line as its marker alone: a key in UTF-16 text with a byte-order mark was committed with
no warning, where the entry above on #35 blocks it on macOS, on Linux with GNU grep and on
Git for Windows (#41). The guard now deletes them first. Git writes the first byte of every
line of the diff, and none of those is a NUL, so the deletion moves no line's first byte
and grep picks the same lines; with GNU and macOS grep the result is the same byte for
byte. Alpine is a common base for container and CI images, and `starter/SETUP.md` asks
only for Git and Bash on Linux, which an Alpine machine with Bash added meets. Any order
that works with GNU grep passes every other job, so nothing but a run under BusyBox catches
the old order coming back: the `alpine` job in `.github/workflows/ci.yml` runs the guard
tests there on every push and pull request. It is not required, as only `green-bar` is
(Merging to Main): it downloads an image and Alpine's packages on every run, and an outage
of either would block every merge. The rest of the kit, the installer included, is not
tested under BusyBox. The cost is one more Linux job for each push and pull request.

---

## Merging to Main

The repository ruleset "main: require green bar" is the source of truth for what
a merge needs: a pull request, squash only, resolved review threads, and the CI
check passing on a branch that is up to date with `main`. One CI job,
`green-bar` on Linux, is meant to be required.

**The macOS job runs only when started by hand, and is not required.** It ran
on every push and pull request, as a required check, until it took most of the
account's included Actions minutes within a week: a macOS runner minute is
billed at about ten times a Linux one. Once the allowance and then the spending
limit were used up, GitHub started no job at all, so `green-bar` stopped
reporting too and every pull request was blocked. What macOS adds over Linux is narrow: the
case-variant install tests, which skip on a case-sensitive filesystem, and the
installer under BSD userland. A maintainer whose machine runs macOS covers both
with the local green bar. The job is for a change to the installer made on a
machine that is not macOS, and for a last check before a release:
`gh workflow run ci.yml --ref <branch>`. On a pull request it is
skipped rather than removed, because a skipped job reports as passing, while a
required check that never reports blocks every pull request.

**No approving review is required.** A sole maintainer cannot approve their own
pull request, so a required approval would force a bypass on every merge, and a
bypass used every time stops meaning anything.

**The branch must be up to date before merging.** What CI tested is then what
lands on `main`. It costs an update and a CI rerun whenever `main` has moved.

**CI does not run again on the push to `main` that a merge makes.** With the
branch up to date, the merge ref the pull request run tests and the squash
commit that lands hold the same tree; for the fifteen most recent pull requests
before this change, every squash commit's tree matched its pull request head. So
the push run only repeated a test that had passed. In November 2026 those reruns
were 36 `green-bar` jobs, about 192 of that job's 590 billed minutes, plus 42
runner minutes of `windows`, which bills above the Linux rate, and 9 of
`alpine`: about seven runner minutes for every merge, in a month that took the
account past its included minutes. Once the spending limit is used up as well,
GitHub starts no job, and every pull request is blocked. Neither of that month's
two failed push runs found anything a pull request run had missed: one was a
download that timed out, the other a commit pushed straight to `main` during the
move to this repository, which the ruleset now refuses. What it gives up:
`main`'s commits carry no CI status of their own, so a release tag points at a
commit with no run on it; nothing reads that status today, and `gh workflow run
ci.yml --ref main` gives one, the macOS job included, before a release. Runner
or network drift on an unchanged tree shows up on the next pull request instead.
And a pull request run can restore only caches saved on `main` or on its own
branch, so nothing on `main` seeds the uv cache: each pull request's first run
starts cold and its later runs restore what that first run saved. Fetching
Python and the packages cold took about two seconds of a seven-minute job in
November 2026, so a job on `main` only to seed the cache would cost more than it
saves.

**The required check is pinned to the GitHub Actions app.** A status with the
same name posted from anywhere else cannot satisfy it.

**The admin bypass exists, works only from a pull request, and is an exception.**
The repository-admin role may bypass in pull-request mode: from the merge box,
never by a direct push. It is for CI that fails or never reports for reasons
unrelated to the change, such as a runner outage, and only after the full green
bar has passed locally. Never use it to bypass a failure caused by the change
or merely to avoid waiting for an in-progress check. The pull request that uses
it says so, with the reason and the local evidence. Without any bypass, the only
escape from a CI outage is disabling the whole ruleset, which drops every
protection at once and is easy to forget to re-enable.

**Agents never use the bypass.** Agent sessions run `gh` with the maintainer's
token and inherit the bypass, so `gh pr merge --admin` would merge a red pull
request. The ruleset cannot tell the two apart; the rule in
`docs/ai/PROJECT-CONTEXT.md` is what holds that line.

## Distribution

**The repository is public, under MIT-0.** It stayed private through v1.3 while
the owner was its only adopter, because a private repository can go public later
and a public one cannot be recalled once cloned. It went public once nothing in
it needed to stay private and private CI minutes, macOS above all, had become
the project's main cost. The Git checkout is still the only supported upgrade
path (see Install and Upgrade).

**Earlier tags keep the `LICENSE` they shipped with, and the README grants
MIT-0 for every one of them.** From v1.0.0-rc.1 that file is the private grant;
v0.1.0 and v0.2.0 shipped none. Rewriting tags would change the commits that
every recorded install baseline names.

**The license puts no notice requirement on installed files.** The installer
copies dozens of files into each adopting project. Terms that travel with every
copy, such as MIT's notice or Apache's change markings, would leave nearly every
install out of compliance without anyone noticing. MIT-0 is MIT with that
condition removed. 0BSD says the same in other words and is less familiar; the
Unlicense and CC0 rely on public-domain dedication, which some legal teams
reject, and CC0 withholds patent rights.

**The kit never ships an AI policy, and the link lives in section 7.** A copied
policy goes stale and gives false confidence. Each project links its policy in
`PROJECT-CONTEXT.md` section 7 because every workflow reads that file; before
1.0 the installed safety rules pointed to `docs/AI-POLICY.md`, which the overlay
never shipped, so the reference silently led nowhere. "None applies" is a valid
answer for projects with no organization policy. A missing link does not block
approval: the kit cannot tell whether a link is current, and a gate would invite
pasting any link to get past it.

---

## Provenance

The reasoning above was reconstructed from `.scratch/`, which is gitignored and
therefore machine-local. Anything in `.scratch/` that explains a decision belongs
here instead — that directory is one `rm -rf` from gone.
