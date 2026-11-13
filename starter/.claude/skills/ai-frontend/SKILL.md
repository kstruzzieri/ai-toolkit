---
name: ai-frontend
description: Use when designing or implementing frontend UI that must fit an existing
  product and avoid generic generated patterns.
argument-hint: <task> <success criteria> <references> <target environments>
---
<!-- AUTO-GENERATED from docs/ai/invocations.yaml — do not edit; run tools/generate_invocations.py -->
From the current project root, first load `docs/ai/PROJECT-CONTEXT.md`, `docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md` when present.
Where any is absent, use the nearest repository guidance (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, README, contributing docs) as the project context; an absent `docs/ai/` file is not a finding or a risk in itself. Without `ai-kit.yaml`, `sensitive_paths` and `review_escalators` are unknown; never assume none apply.

Whether or not those files are present, open your answer with one `Context gaps:` line naming anything the workflow needs that no document supplies, and state each gap only there, unless the workflow source says where missing context goes. For a report record, that routing applies to the record only; the chat answer still opens with the line. The line sits above the workflow's own output format, which does not replace it; omit it only when nothing is missing. Every workflow needs the project's data sensitivity. A section still holding its `Fill in:` prompt supplies nothing, and `sensitive_paths: []` only says no globs are configured, so neither means "none". Unless `PROJECT-CONTEXT.md` section 7, or the guidance used in its place, itself names the sensitive data or says none exists, the line must say data sensitivity is unknown, never that none apply. The one exception is an unreviewed project: when section 7, or the guidance used in its place, holds the line `Sensitivity status: unreviewed`, neither of them answers data sensitivity, and `sensitive_paths` is not empty, the line carries, for data sensitivity, the entry `project data sensitivity unreviewed; kit safeguards apply` instead of unknown, and the workflow proceeds. Copy that entry verbatim, including its semicolon; do not paraphrase it. A section that still holds that status line is unreviewed, whatever else it says, and does not count as an answer. Never say or imply that no sensitive data exists in a project whose section 7, or the guidance used in its place, does not answer it. This includes claims about the reviewed function or diff: code inspection alone cannot classify runtime inputs. Describe observable operations instead. If either file, section 7 or the guidance used in its place, answers data sensitivity, add no data-sensitivity entry. A status line beside an empty `sensitive_paths` settles nothing: data sensitivity is unknown.

Final response check: for the unreviewed state above, the first line of your final chat response must begin with this exact plain-text prefix:
Context gaps: project data sensitivity unreviewed; kit safeguards apply
Append other gaps after that prefix without changing it. Do not bold, capitalize or paraphrase it, and put no heading, preamble or report-save summary before it. Tool narration and intermediate messages do not satisfy this requirement. Keep this chat line outside the report record.

Then read [the workflow source](../../../docs/ai/task-packs/advanced/frontend-design.md) and follow it exactly, below that line.
Inputs: $ARGUMENTS
