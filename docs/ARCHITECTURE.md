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
| GitHub Copilot | `.github/prompts/<slug>.prompt.md` | `/ai-debug` in Chat |

The pack/review markdown stays the single source of behavior. The generator is maintainer-side;
adopters receive the artifacts prebuilt in `starter/`. To add a workflow: add a registry entry and
re-run the generator. Adopters adding a project-specific workflow can hand-write a 3-line skill that
reads their pack (see `starter/SETUP.md`).
