# Copilot Instructions

<!-- This file is the GitHub Copilot adapter for this project.
     It is derived from docs/ai/PROJECT-CONTEXT.md, which is the authoritative
     source of truth. If your team uses only Copilot, you may edit this file
     directly. If you use multiple AI tools, edit PROJECT-CONTEXT.md and
     regenerate this file with the kit's tools/generate-context.sh to keep
     adapters in sync. -->

---

## Project overview

<!-- What does this project do and who uses it? -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 1)

---

## Architecture

<!-- Major components and how they connect. -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 2)

---

## Build / run commands

<!-- Exact commands to install, build, and run locally. -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 3)

---

## Test flow

<!-- How to run tests; what "green" means. -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 4)

---

## Conventions

<!-- Naming, structure, and style decisions not enforced by tooling. -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 5)

---

## Code standards

<!-- Lint, format, and type-checking rules and tool names. -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 6)

---

## Data sensitivity

<!-- What regulated or client data exists; what Copilot must never suggest,
     autocomplete, or reproduce; which AI policy applies. Cross-reference
     docs/ai/ai-kit.yaml sensitive_paths. -->

Sensitivity status: unreviewed

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 7)
> When this section is answered, delete the status line above and this prompt.

---

## Gotchas / footguns

<!-- Non-obvious hazards; destructive commands; known flaky tests. -->

> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 8)

---

## Additional AI resources for this project

- Task packs (domain-specific prompting guides): `docs/ai/task-packs/`
- Core review prompt: `docs/ai/review/core-review.md`

---

## Safety reminder

Before committing any AI-assisted change, review the safety checklist in
`docs/ai/safety-rules.md`. In particular: no secrets in AI chat, no regulated
or client data in AI tools, and verify every AI-suggested package name.

<!-- BEGIN GENERATED INVOCATION INDEX -->
## Task workflows
Copilot Chat skills (`.agents/skills/`):
- `/ai-debug` — Diagnose a failure and apply a minimal fix plus a regression test.
- `/ai-write-tests` — Write unit tests for an existing function or module.
- `/ai-refactor` — Refactor code without changing behavior.
- `/ai-explain` — Explain what unfamiliar code does.
- `/ai-commit-msg` — Draft a commit message from staged changes.
- `/ai-review` — Use when reviewing a diff, working tree, branch, or pull request for actionable defects.
- `/ai-plan-feature` — Use when a feature needs a scoped implementation plan before code changes.
- `/ai-build` — Use when a feature or fix should go from request to tested, committed change, with process sized to the work.
- `/ai-frontend` — Use when designing or implementing frontend UI that must fit an existing product and avoid generic generated patterns.
- `/ai-audit-platform` — Use when auditing a platform's architecture, services, data flows, security controls, or test coverage.
- `/ai-close-merged-work` — Use when a merged pull request needs tracker closure, Agentflow proof verification, or a remaining-work handoff.
<!-- END GENERATED INVOCATION INDEX -->
