# AI Toolkit

A lean, LLM-agnostic, security-first toolkit of workflows, tools, and resources for teams using AI coding assistants.

Project-specific context lives in one reusable contract. Thin adapters expose it to
Claude Code, Codex, Copilot, and whatever comes next.

```bash
git clone https://github.com/kstruzzieri/ai-toolkit.git
```

---

## 60-Second Start

```bash
# 1. Copy the overlay into your project root
path/to/ai-toolkit/tools/install-overlay.sh your-project

# 2. In your editor, fill in your-project/docs/ai/PROJECT-CONTEXT.md.
#    This one file drives every AI tool on the project.

# 3. Enable the commit guard (see the warning below first)
cd your-project
git config core.hooksPath .githooks
cat gitignore-additions.txt >> .gitignore
```

Run these in a terminal on macOS or Linux, or in Git Bash on Windows. `starter/SETUP.md` lists
the requirements.

That installs the overlay and its prebuilt workflow commands. Those workflows read
`docs/ai/PROJECT-CONTEXT.md` when invoked. For always-on context outside the workflows,
complete the multi-tool adapter step below, or follow the Copilot-only path in
`starter/SETUP.md`. The commit guard starts blocking staged secrets on the next `git commit`.

The installer copies only git-tracked files and never overwrites anything you already have —
it lists what it skipped so you can merge those by hand. It also records what it installed in
`docs/ai/install-manifest.txt`; commit that file, since it is the baseline every upgrade
verifies against. If Git ignores an installed path (a personal `.claude/` rule in a global
ignore file is the usual cause), the installer warns and names the rule; stage those paths with
`git add -f`, or teammates will not get them. Copying by hand works too, but
`cp -Rn path/to/ai-toolkit/starter/. your-project/` will also copy untracked build artifacts
sitting in `starter/` and tells you nothing about collisions.

To use the kit in a project without committing any of it, install with `--local`
(`install-overlay.sh --local your-project`). Every installed path, the manifest included, goes
into a marked block of the project's `.git/info/exclude` instead of the history, the commit
guard is skipped, and a later `--upgrade` recognizes the block and needs no commit.
`starter/SETUP.md` Step 1 has the details.

When the toolkit changes, pull the newer checkout (on a checkout made at a tag, `git fetch --tags`
and check out the newer tag, or `git checkout main && git pull`) and upgrade in place:

```bash
path/to/ai-toolkit/tools/install-overlay.sh --upgrade your-project
```

To preview without changing anything (the flag order is fixed):

```bash
path/to/ai-toolkit/tools/install-overlay.sh --upgrade --dry-run your-project
```

Files you never touched are updated; files you edited or deleted are left alone, with the
kit's version offered once beside a conflict as `<path>.kit-new`; deleting it dismisses that
version until the kit changes the file again. The upgrade refuses to run while
installed files have uncommitted changes, so afterwards `git status` shows exactly what the
kit changed. Installs extracted from a release archive have no manifest and stay manual.

The exit status separates "done" from "done, but look": `0` means the upgrade was applied and
nothing needs you; `9` means it was applied (or, with `--dry-run`, would be) but a path needs a
decision — a `CONFLICT`, `TEMPLATE`, `COLLISION`, or `ORPHANED` line, a sidecar that could not
be written, a sidecar still on disk, a new file Git ignores, or a preserved recovery path. Any
other nonzero status means the upgrade was refused or rolled back. A script that should accept 9 can run
`tools/install-overlay.sh --upgrade your-project || [ $? -eq 9 ]`. `starter/SETUP.md` Step 1 says
what each line means and what to do about it.

The installer therefore requires a Git checkout of this repository. From a release archive,
copy `starter/.` directly instead; archives have no untracked build artifacts, and
`starter/SETUP.md` documents that path.

**Before step 3, check whether your project already manages hooks:**

```bash
git config --get core.hooksPath
ls "$(git rev-parse --git-path hooks)" | grep -v '\.sample$'
```

If either prints anything, a hook is already installed (husky, the pre-commit framework, or a
hand-written hook), and setting `core.hooksPath` to `.githooks` disables it silently. Call
`.githooks/pre-commit` from your existing hook instead. `starter/SETUP.md` shows how, including
for the pre-commit framework. The installer runs the same check and prints a warning in place of
its `core.hooksPath` step.

Workflow commands (`/ai-debug`, `/ai-review`, `/ai-plan-feature`, `/ai-build`, `/ai-frontend`,
`/ai-audit-platform`, `/ai-close-merged-work`, `/ai-commit-msg`, and the existing
test/refactor/explain helpers) are prebuilt in `starter/` and work immediately on copy —
Claude Code invokes them as `/ai-*`, Codex as `$ai-*`, and Copilot Chat as `/ai-*`.
No additional generation step is needed to use them.

For multi-tool teams (more than one AI assistant in use), also run this **in your project**,
not in this repository:

```bash
cd your-project
path/to/ai-toolkit/tools/generate-context.sh
```

It updates `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and
`.github/copilot-instructions.md`. Previously generated adapters are disposable and may be
replaced even if edited directly; an unchanged starter Copilot template from any kit release may
also be replaced, whatever its line endings.
Any other existing destination or symlink makes the script refuse before changing anything.

The script also refuses to run at this repository's root: its pointer files are hand-written,
and its complete adopter contract exists only under `starter/` — see
`docs/ai/PROJECT-CONTEXT.md`.

See `starter/SETUP.md` for full instructions including the commit-guard smoke-test.

---

## Which Review Path?

Before starting an AI-assisted review, answer five questions about the change.
Any single "High" triggers deep review; all Low/Medium with adequate test coverage,
and no escalator matched, means the lean core review is sufficient.

| # | Question | Low | Medium | High |
|---|----------|-----|--------|------|
| 1 | **Data sensitivity** — does the change touch regulated data (PII, HIPAA, export-controlled, client-owned) or any `sensitive_paths` glob? | no sensitive data | internal data only | regulated or client-owned data |
| 2 | **Blast radius** — if there is a defect, how many callers / users / records are affected? | one isolated module | shared utility used by multiple services | auth layer, core framework, or affects all users |
| 3 | **File count and spread** — how many files, how spread across the codebase? | 1–3 files, same module | 4–10 files across 2–3 modules | 10+ files or many layers |
| 4 | **Testability** — how confident are you that behavior is covered by runnable tests? | no tests, hard to verify manually | partial coverage | good coverage with failure-path tests |
| 5 | **Production impact** — what is the consequence of a defect reaching production? | easy rollback, no data loss | user-visible, recoverable | irreversible loss, breach, or outage |

**Routing:**
- Any High on questions 1, 2, 3, or 5 -> **deep review** (`starter/docs/ai/review/deep-review.md`)
- Low testability (question 4) -> **deep review** regardless of other answers
- A path in the diff matches `review_escalators` in `docs/ai/ai-kit.yaml` -> **deep review** regardless of other answers
- All Low/Medium, testability not Low, no escalator matched -> **core review** (`starter/docs/ai/review/core-review.md`)

Full selector text and escalation rules: `starter/docs/ai/review/README.md`

---

## Report Records

A **report record** is a plain-text summary in the grammar at `starter/docs/ai/report-format.md`.
`/ai-plan-feature` includes one with every plan. `/ai-review` and `/ai-debug` can also produce one.
Records print in chat by default. Ask explicitly to save one.

`starter/tools/render_report.py` turns a record into an HTML view, and it is the reason the
layer exists: **the verdict is derived from the record's contents, never accepted from the
assistant.** For a debug record that means one root cause, a fix, and a regression test seen
failing without the fix and passing with it. For a plan record it means no Unknown marked
blocking.
A stated verdict is recorded and compared, and any disagreement — in either direction — renders
a banner rather than being silently overruled. Stdlib-only, optional, no install. With
`--index` it lists every saved record on one page, each verdict re-derived on every run.

What it deliberately does not claim, and why, is in `docs/ARCHITECTURE.md` and
`docs/DECISIONS.md`.

---

## Repo Map

```
ai-toolkit/
|-- README.md                  # this file
|-- CHANGELOG.md               # notable changes per release
|-- LICENSE                    # MIT-0 (see License below)
|-- SECURITY.md                # how to report a vulnerability privately
|-- CLAUDE.md                  # hand-written pointer to docs/ai/ (this repo, not generated)
|-- AGENTS.md                  # same, for Codex
|-- .github/
|   |-- copilot-instructions.md   # same, for Copilot
|   |-- pull_request_template.md  # this repo's pull request shape (adopters: starter/docs/ai/pr-template.md)
|   +-- workflows/ci.yml          # the green bar on Linux, and on macOS by hand; renderer and commit guard on Windows; commit guard on Alpine
|-- .gitattributes             # LF checkouts everywhere, so the scripts run on every platform
|-- pyproject.toml             # deps, ruff and pytest config
|
|-- docs/                      # kit guides (read these before adopting)
|   |-- ARCHITECTURE.md        # contract + adapters design
|   |-- DECISIONS.md           # choices that look like oversights, and what they prevent
|   |-- SAFETY.md              # safety rules for humans on the team
|   |-- AI-POLICY.md           # where each project records its AI policy
|   |-- PITFALLS.md            # common AI failure modes and how to dodge them
|   |-- CONTEXT-IS-KING.md     # why context drives output quality
|   +-- ai/PROJECT-CONTEXT.md  # this repo's own contract (maintainers, not adopters)
|
|-- starter/                   # the overlay adopters copy into their project
|   |-- .claude/skills/        # prebuilt Claude Code skills (/ai-* commands)
|   |-- .agents/skills/        # prebuilt Codex and Copilot skills ($ai-* / /ai-*)
|   |-- .github/
|   |   +-- copilot-instructions.md   # pre-built Copilot adapter (copy as-is)
|   |-- .githooks/
|   |   +-- pre-commit                # staged-secret guard
|   |-- docs/ai/
|   |   |-- PROJECT-CONTEXT.md        # fill this in (the contract)
|   |   |-- ai-kit.yaml               # machine-readable safety manifest
|   |   |-- invocations.yaml          # workflow registry (maintainer-side)
|   |   |-- safety-rules.md           # portable safety rules
|   |   |-- standards.md              # engineering and agent-oversight rules (stable IDs)
|   |   |-- pr-template.md            # example pull request template; inactive until adopted
|   |   |-- report-format.md          # report record grammar
|   |   |-- task-packs/               # tiered task prompts (core/ and advanced/)
|   |   +-- review/                   # review rubric, prompts, selector
|   |-- tools/
|   |   +-- render_report.py          # renders a report record to HTML; stdlib only; optional
|   |-- gitignore-additions.txt       # lines to append to your .gitignore
|   +-- SETUP.md                      # step-by-step install guide
|
|-- tools/                     # maintainer-side scripts (not shipped to adopters)
|   |-- generate-context.sh    # regenerate context adapters from the contract
|   |-- generate_invocations.py  # (maintainer) regenerate prebuilt skill artifacts
|   |-- build-cheatsheet.sh    # build a project cheatsheet
|   +-- install-overlay.sh     # scripted overlay install
|
|-- tests/
|   +-- scripts/               # the self-test suite; `uv run --frozen pytest tests/`
|
|-- fixtures/
|   |-- demo/                  # golden demo fixture (leaky.env.sample, etc.)
|   +-- workflows/             # scenario fixtures for live workflow checks
```

---

## Safety First

Read `docs/SAFETY.md` before using AI assistance on any work project. It covers
the one rule (review everything), secrets handling, regulated data, destructive
commands, hallucinated packages, and the honest limits of every protection in
this kit.

The pre-commit hook in `starter/.githooks/pre-commit` is a local, pattern-based
guard. It is not a substitute for server-side push protection or human review.
See `docs/SAFETY.md` Section 7 for the full layered-defense picture.

---

## License

MIT No Attribution (`MIT-0`); see `LICENSE`. Use, change and share the kit, installed files
included, with no notice to keep. Every earlier tag may be used on the same terms, even where
its own `LICENSE` shows the earlier private grant. `docs/DECISIONS.md` (Distribution)
says why.

Issues are welcome. Pull requests are by invitation. To report a vulnerability, see
`SECURITY.md`.

---

## Versioning and compatibility

Semantic versioning: releases are tagged `v<major>.<minor>.<patch>` and published as
regular GitHub releases. From `v1.0.0`, a breaking change ships only in a new major
version; Breaking changes, below, says what counts and names the one exception. Minor
releases add features; patch releases are fixes only. GitHub's pre-release flag marks
candidates such as `v1.0.0-rc.1`, and the first tag, `v0.1.0`. Before 1.0, a minor
release could change any contract — the report grammar, the overlay layout, the
manifest format — and `CHANGELOG.md` called out each break. An installer-based
install records the toolkit commit in `docs/ai/install-manifest.txt`, so "which
version am I on" is answerable even for installs made between tags; a release
archive extracted by hand writes no manifest, so it is identified by its tag alone.

### What 1.x promises

From `v1.0.0` until the next major version, each of these holds in every release.
`tests/scripts/test_compatibility.py` pins them; its opening docstring names the other
tests that also hold one.

| Surface | Promise | Defined in |
|---|---|---|
| Workflow commands | `ai-audit-platform`, `ai-build`, `ai-close-merged-work`, `ai-commit-msg`, `ai-debug`, `ai-explain`, `ai-frontend`, `ai-plan-feature`, `ai-refactor`, `ai-review`, and `ai-write-tests` keep their names in all three harnesses: `.claude/skills/<name>/SKILL.md` for Claude Code, `.agents/skills/<name>/SKILL.md` for Codex and Copilot. | `starter/SETUP.md` Step 4 |
| Installed entry points | These keep their paths: `docs/ai/PROJECT-CONTEXT.md` (section 7 stays `## 7. Data sensitivity`), `docs/ai/ai-kit.yaml` (`sensitive_paths`), `docs/ai/safety-rules.md`, `docs/ai/report-format.md`, `.github/copilot-instructions.md` (`## Data sensitivity`), `.githooks/pre-commit`, `tools/render_report.py`, `gitignore-additions.txt`, the manifest at `docs/ai/install-manifest.txt`, saved records under `docs/ai/state/reports/`, and work files under `docs/ai/work/` and `docs/ai/state/work/`. | `starter/SETUP.md` |
| Report records | A record written as `starter/docs/ai/report-format.md` describes keeps parsing, and derives the same verdict from the same checkout, in every 1.x renderer. | `starter/docs/ai/report-format.md` |
| Report renderer | Arguments `record`, `--root` (required), `--output`, `--validate`, and `--index`. For a single record, exit `0` means the derived verdict is `APPROVE`, `1` that it blocks, `2` that the record or tool failed. With `--index` (no `record`, `--output`, or `--validate`), exit `0` means every discovered record was derived and `2` that a record or the tool failed. An unexpected error also exits `1`, with a traceback, so only `0` means approved. | `starter/SETUP.md`, Optional: report records |
| Install manifest | Every 1.x installer upgrades an install recorded by any release from `v0.1.0` on. A new manifest version arrives only with automatic migration on the first upgrade; an older installer refuses a newer manifest rather than guessing. | `docs/DECISIONS.md`, Install and Upgrade |
| Installer | `install-overlay.sh <project>`, `--local <project>`, `--upgrade <project>`, and `--upgrade --dry-run <project>`, in that order. Exit `0` means done, `9` done with a path that needs you, any other status refused or rolled back. Upgrade plan lines are `STATUS<TAB>path`, and each status word keeps its meaning. It never overwrites an edited or adopter-owned file and never restores a deleted one. | `starter/SETUP.md` Step 1 |
| Commit guard | `.githooks/pre-commit` blocks a commit that adds text matching its secret patterns, and `SKIP_SECRET_SCAN=1` bypasses it for one commit. | `starter/SETUP.md` Step 3 |
| Adapter generator | `tools/generate-context.sh`, run from the project root, writes `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and `.github/copilot-instructions.md`, replaces only files it generated or the untouched starter template, and refuses anything else before writing. | `starter/SETUP.md` Step 2 |

Not promised: the wording of messages and notes, which nonzero status a particular
refusal uses (`starter/SETUP.md` lists them for diagnosis), the rendered HTML, the text of
task packs, review prompts, and skill bodies, the location of overlay files not named
above (an upgrade moves untouched copies and reports edited ones as `ORPHANED`), records
the renderer accepts beyond the documented grammar, the secret patterns themselves,
and maintainer tooling (`generate_invocations.py` and the `invocations.yaml` registry
it compiles). `docs/DECISIONS.md` (Compatibility) says why.

### Breaking changes

A change is breaking when it makes a promise above false for an adopter who relied on it:
a command or entry point renamed or removed, a documented record that parses differently
or derives another verdict, a flag or exit status that changes meaning, a manifest a
release since v0.1.0 wrote that no longer upgrades, a status word that changes meaning. A
breaking change:

1. ships only in a new major version;
2. removes or loosens a test in `tests/scripts/test_compatibility.py`, or one its docstring
   names, in the same pull request, and updates this table;
3. is listed first in that release's `CHANGELOG.md` entry, under `### Breaking`, with
   what an adopter must do. The GitHub release notes are that entry.

Where the old form can keep working, it does for at least one minor release first, and the
changelog marks it deprecated with its replacement.

Additions are not breaking: a new command, entry point, status word, flag, finding key,
or optional field ships in a minor release with a changelog line. One exception to the
major-version rule: a fix that closes a safety gap may make the renderer or commit guard
stricter in a minor release, for example blocking a record or commit it used to let
through. It is still listed under `### Breaking`, with what to do.
