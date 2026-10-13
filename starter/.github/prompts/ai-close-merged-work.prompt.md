---
name: ai-close-merged-work
agent: agent
description: Use when a merged pull request needs tracker closure, Agentflow proof
  verification, or a remaining-work handoff.
argument-hint: <pull request> [tracker item] <worktree>
---
<!-- AUTO-GENERATED from docs/ai/invocations.yaml — do not edit; run tools/generate_invocations.py -->
Read [ai-close-merged-work source](../../docs/ai/task-packs/advanced/close-merged-work.md) and follow it exactly.
First load [PROJECT-CONTEXT.md](../../docs/ai/PROJECT-CONTEXT.md), [ai-kit.yaml](../../docs/ai/ai-kit.yaml), and [safety-rules.md](../../docs/ai/safety-rules.md) when present.
Where any is absent, use the nearest repository guidance (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, README, contributing docs) as the project context; an absent `docs/ai/` file is not a finding or a risk in itself. State anything the workflow needs that no document supplies once, on a single `Context gaps:` line, unless the workflow source says where missing context goes. Without `ai-kit.yaml`, `sensitive_paths` and `review_escalators` are unknown; never assume none apply.
