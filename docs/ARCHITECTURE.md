# Architecture: Contract + Adapters

## Overview

The kit separates stable, tool-neutral content (the **contract**) from thin,
tool-specific files (the **adapters**). The contract is the source of truth.
Adapters are generated from it and are disposable — regenerate them any time
by running `tools/generate-context.sh`.

## What Is the Contract?

The contract lives in `starter/docs/ai/` and does not change per tool:

| Artifact | Purpose |
|---|---|
| `docs/ai/PROJECT-CONTEXT.md` | Central context module; the primary input to every adapter |
| `docs/ai/ai-kit.yaml` | Machine-readable safety and workflow manifest |
| `docs/ai/task-packs/` | Tiered task prompts (core/ and advanced/) |
| `docs/ai/review/` | Review rubric, prompts, and finding schema |
| `docs/ai/safety-rules.md` | Portable safety rules referenced by every adapter |
| `docs/ai/standards.md` | Engineering and agent-oversight rules with stable IDs, linked from `safety-rules.md` |
| `docs/ai/pr-template.md` | Example pull request template; GitHub does not read it until a project adopts it |

These files are tool-neutral. They describe the project, the workflow, and
the safety constraints — not any particular AI tool.

## What Is an Adapter?

Adapters are thin files each tool reads at startup. They are generated from
the contract and should not be edited by hand:

| Adapter | Tool |
|---|---|
| `.github/copilot-instructions.md` | GitHub Copilot |
| `AGENTS.md` | OpenAI Codex / Agents |
| `CLAUDE.md` | Anthropic Claude Code |
| `GEMINI.md` | Google Gemini CLI |

Each adapter is a header line plus the contract content verbatim, with a
short generated footer pointing back to the contract files.

## Flow Diagram

```
docs/ai/PROJECT-CONTEXT.md  (+ ai-kit.yaml, task-packs, review/, safety-rules)
           |
           |  CONTRACT  (stable, tool-neutral, source of truth)
           |
           v
  tools/generate-context.sh
           |
           +---> .github/copilot-instructions.md   (Copilot)
           +---> AGENTS.md                         (Codex / Agents)
           +---> CLAUDE.md                         (Claude Code)
           +---> GEMINI.md                         (Gemini CLI)
                 ADAPTERS  (generated, tool-specific, disposable)
```

## Why This Model?

**Copilot-first onboarding for the Windows majority.**
Most developers this kit targets use Windows + VS Code + GitHub Copilot.
The Copilot adapter ships pre-built inside `starter/` so those users get a
working setup with no Bash dependency and no extra steps. They copy the
overlay, and Copilot reads the contract immediately.

**LLM-agnostic identity.**
The contract is canonical. No AI tool name appears in `PROJECT-CONTEXT.md`,
`ai-kit.yaml`, or the task packs. This means the kit works regardless of
which tool a team uses today or migrates to tomorrow. When a new tool
appears, one invocation of `tools/generate-context.sh` produces a new
adapter; no contract content needs to change.

**Adapters are cheap; the contract is durable.**
Editing an adapter directly is a losing pattern — the next `generate-context.sh`
run overwrites it. All meaningful changes belong in the contract. This keeps
the kit maintainable as both the project and the AI tooling landscape evolve.

## Invocation Layer

Context adapters make each harness *aware* of the project. The invocation layer makes the
workflows *callable*. `tools/generate_invocations.py` reads `docs/ai/invocations.yaml` and
emits, per harness, a thin artifact that points back to the source pack/review:

| Harness | Artifact | Invoked as |
|---|---|---|
| Claude Code | `.claude/skills/<slug>/SKILL.md` | `/ai-debug` |
| OpenAI Codex | `.agents/skills/<slug>/SKILL.md` | `$ai-debug` or `/skills` selector |
| GitHub Copilot | `.agents/skills/<slug>/SKILL.md` (shared with Codex) | `/ai-debug` in Chat |

The pack/review markdown stays the single source of behavior. The generator is maintainer-side;
adopters receive the artifacts prebuilt in `starter/`. To add a workflow: add a registry entry and
re-run the generator. Adopters adding a project-specific workflow can hand-write a 3-line skill that
reads their pack (see `starter/SETUP.md`).

Because those artifacts are committed, a registry edit without a regeneration would ship a stale
skill silently. `tools/generate_invocations.py --check` regenerates into a throwaway tree and diffs
back against what is committed, exiting non-zero on drift; the test suite runs it, so forgetting the
regeneration step fails the build rather than reaching an adopter.

---

## Report Layer

The invocation layer makes workflows callable. The report layer makes a run's outcome
*durable* — and makes the gate that follows from it *derived rather than asserted*.

After `/ai-review`, `/ai-debug` or `/ai-plan-feature` runs, the assistant may write a
**report record**: a plain-text file in the strict line grammar at
`starter/docs/ai/report-format.md`, saved to
`docs/ai/state/reports/` only when a human asks for it (the review is read-only by
default, and writing a file is a mutation). A review record lists severity findings; a
debug record adds a debug chain of hypotheses, the fix and the regression test, and its
gate comes from that chain. A plan record adds the plan's Unknowns, each marked blocking or
non-blocking, and any blocking one holds its gate. The record is greppable, diffable, and
readable on its own; an optional `screenshot:` path points to a local capture used only
when rendering the HTML view.

`starter/tools/render_report.py` turns a record into an HTML view. It is stdlib-only
Python that ships inside the overlay, and running it is optional: the workflow is finished
whether or not anyone renders anything. `--index` rescans the saved records on every run
and writes one page listing each file, its workflow, its re-derived verdict and marks
from a fixed vocabulary, never a title, location or excerpt.

```
  assistant                    trusted local tool                viewer
  ─────────                    ──────────────────                ──────
  writes the record     ─┐
  optional captures     ─┴→    render_report.py            →     report.html
  (local assets only)          parse · derive · redact           (optional)
                               observe · embed · escape · assemble
```

**The renderer owns the gate derived from the record and current project context.**
This is the layer's reason to exist, not an implementation detail:

| The model supplies | The renderer decides |
|---|---|
| findings, severities, locations, descriptions | severity counts and the verdict, from the supplied severities |
| `ai_stated_verdict` | whether that verdict matches the derived gate |
| the current section 7 answer, or a Copilot-only adapter answer | whether data sensitivity is answered, unreviewed (the shipped baseline, with the notice) or unanswered (blocks), including when the record omits the gap |
| an `evidence:` claim per finding | whether the quoted line is actually present in the checkout |
| a `location:` string | whether that path resolves into a `sensitive_paths` glob |
| an optional `screenshot:` path | whether a bounded, non-sensitive PNG/JPEG can be opened without following symlinks and embedded |

The renderer cannot decide whether the findings are complete or assigned the correct
severity; those remain review judgments.

A stated verdict is **recorded and compared, never accepted**. When it differs from the
derived one — in either direction — the report renders a disagreement banner. A model that
was correctly *more* cautious is surfaced too, not silently overruled.

**What the renderer deliberately does not claim.** It cannot see which files a run
touched, only the locations of reported findings, so it derives **no escalation triggers**
and says so in its own output. Apply the pack's triggers yourself. Likewise the
`current-checkout-excerpt-matched` state means only that a quoted line was present in the
checkout the page was rendered from; it is not bound to a commit and may differ on another
branch. The section 7 check also uses that checkout. It tells an answer from the shipped
unreviewed baseline from an unfinished prompt, and does not judge the truth of an answer.
While the baseline stands and `sensitive_paths` is not empty, the renderer prints a notice
beside the verdict and on stderr that data sensitivity is unreviewed, and the verdict is
unchanged. Neither observation is a durable receipt.

Records use a `.txt` extension on purpose: a `.md` file is a second rendering surface, and
a generic markdown viewer would render embedded HTML that the trusted renderer escapes.

These constraints, the alternatives rejected on the way to them, and the deferred work with
its upgrade path are recorded in `DECISIONS.md`. Read it before removing one of them.

Exit codes for single-record mode: `0` when the derived verdict is `APPROVE`, `1` for any
blocking derived verdict (`NEEDS_HUMAN_REVIEW`, `REQUEST_CHANGES`, or
`CRITICAL_FINDINGS_PRESENT`), and `2` when the record or tool fails. With `--index`: `0`
when every discovered record is derived (regardless of verdicts), and `2` when any record
cannot be read or parsed or the tool fails.
