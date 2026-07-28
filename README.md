# AI Toolkit

A lean, LLM-agnostic, security-first toolkit of workflows, tools, and resources for teams using AI coding assistants.

No tool is named here on purpose — adapters are generated from the contract.

---

## 60-Second Start

```bash
# 1. Copy the overlay into your project root
path/to/ai-toolkit/tools/install-overlay.sh your-project

# 2. Fill in one file — this drives every AI tool on the project
$EDITOR your-project/docs/ai/PROJECT-CONTEXT.md

# 3. Enable the commit guard (see the warning below first)
cd your-project
git config core.hooksPath .githooks
cat gitignore-additions.txt >> .gitignore
```

That is the entire install. AI tools on the project will pick up `docs/ai/PROJECT-CONTEXT.md`
immediately via their adapter files. The commit guard starts blocking staged secrets on the
next `git commit`.

The installer copies only git-tracked files and never overwrites anything you already have —
it lists what it skipped so you can merge those by hand. Copying by hand works too, but
`cp -Rn path/to/ai-toolkit/starter/. your-project/` will also copy untracked build artifacts
sitting in `starter/` and tells you nothing about collisions.

The installer therefore requires a Git checkout of this repository. From a release archive,
copy `starter/.` directly instead; archives have no untracked build artifacts, and
`starter/SETUP.md` documents that path.

**Before step 3, check whether your project already manages hooks:**

```bash
git config --get core.hooksPath
```

If that prints anything, husky or pre-commit already owns it, and setting it to `.githooks`
disables that toolchain silently. Call `.githooks/pre-commit` from your existing hook instead.
`starter/SETUP.md` shows how.

Workflow commands (`/ai-debug`, `/ai-review`, `/ai-plan-feature`, `/ai-frontend`,
`/ai-audit-platform`, `/ai-close-merged-work`, and the existing test/refactor/explain helpers)
are prebuilt in `starter/` and work immediately on copy —
Claude Code invokes them as `/ai-*`, Codex as `$ai-*`, and Copilot Chat as `/ai-*`.
No additional generation step is needed to use them.

For multi-tool teams (more than one AI assistant in use), also run:

```bash
tools/generate-context.sh   # regenerates CLAUDE.md / AGENTS.md / GEMINI.md from the contract
```

See `starter/SETUP.md` for full instructions including the guard smoke-test.

---

## Which Review Path?

Before starting an AI-assisted review, answer five questions about the change.
Any single "High" triggers deep review; all Low/Medium with adequate test coverage
means the lean core review is sufficient.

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
- All Low/Medium, testability not Low -> **core review** (`starter/docs/ai/review/core-review.md`)

Full selector text and escalation rules: `starter/docs/ai/review/README.md`

---

## Repo Map

```
ai/
|-- README.md                  # this file
|
|-- docs/                      # kit guides (read these before adopting)
|   |-- ARCHITECTURE.md        # contract + adapters design
|   |-- DECISIONS.md           # choices that look like oversights, and what they prevent
|   |-- SAFETY.md              # safety rules for humans on the team
|   |-- AI-POLICY.md           # mandatory policy reference
|   |-- PITFALLS.md            # common AI failure modes and how to dodge them
|   |-- CONTEXT-IS-KING.md     # why context drives output quality
|   +-- ai/PROJECT-CONTEXT.md  # this repo's own contract (maintainers, not adopters)
|
|-- starter/                   # the overlay adopters copy into their project
|   |-- .claude/skills/        # prebuilt Claude Code skills (/ai-* commands)
|   |-- .agents/skills/        # prebuilt Codex skills ($ai-* commands)
|   |-- .github/
|   |   |-- copilot-instructions.md   # pre-built Copilot adapter (copy as-is)
|   |   +-- prompts/                  # prebuilt Copilot prompt files (/ai-* in Chat)
|   |-- .githooks/
|   |   +-- pre-commit                # staged-secret guard
|   |-- docs/ai/
|   |   |-- PROJECT-CONTEXT.md        # fill this in (the contract)
|   |   |-- ai-kit.yaml               # machine-readable safety manifest
|   |   |-- invocations.yaml          # workflow registry (maintainer-side)
|   |   |-- safety-rules.md           # portable safety rules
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
|-- fixtures/
|   +-- demo/                  # golden demo fixture (leaky.env.sample, etc.)
|
+-- archive/
    +-- anthropic-review-system/  # quarantined legacy: provider-bound 4-pass CI
                                  # review system from before the reboot.
                                  # Read ARCHIVE-NOTE.md before using.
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
