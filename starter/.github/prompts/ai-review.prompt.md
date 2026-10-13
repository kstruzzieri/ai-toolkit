---
name: ai-review
agent: agent
description: Use when reviewing a diff, working tree, branch, or pull request for
  actionable defects.
argument-hint: <diff or changed files>
---
<!-- AUTO-GENERATED from docs/ai/invocations.yaml — do not edit; run tools/generate_invocations.py -->
Read [ai-review source](../../docs/ai/review/core-review.md) and follow it exactly.
First load [PROJECT-CONTEXT.md](../../docs/ai/PROJECT-CONTEXT.md), [ai-kit.yaml](../../docs/ai/ai-kit.yaml), and [safety-rules.md](../../docs/ai/safety-rules.md) when present.
Where any is absent, use the nearest repository guidance (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, README, contributing docs) as the project context; an absent `docs/ai/` file is not a finding or a risk in itself. State anything the workflow needs that no document supplies once, on a single `Context gaps:` line, unless the workflow source says where missing context goes. Without `ai-kit.yaml`, `sensitive_paths` and `review_escalators` are unknown; never assume none apply.
