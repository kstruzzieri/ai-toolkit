---
name: ai-debug
agent: agent
description: Diagnose a failure and apply a minimal fix plus a regression test.
argument-hint: <error or failing test>
---
<!-- AUTO-GENERATED from docs/ai/invocations.yaml — do not edit; run tools/generate_invocations.py -->
Read [ai-debug source](../../docs/ai/task-packs/core/debug.md) and follow it exactly.
First load [PROJECT-CONTEXT.md](../../docs/ai/PROJECT-CONTEXT.md), [ai-kit.yaml](../../docs/ai/ai-kit.yaml), and [safety-rules.md](../../docs/ai/safety-rules.md) when present.
Where any is absent, use the nearest repository guidance (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, README, contributing docs) as the project context; an absent `docs/ai/` file is not a finding or a risk in itself. State anything the workflow needs that no document supplies once, on a single `Context gaps:` line, unless the workflow source says where missing context goes. Without `ai-kit.yaml`, `sensitive_paths` and `review_escalators` are unknown; never assume none apply.
