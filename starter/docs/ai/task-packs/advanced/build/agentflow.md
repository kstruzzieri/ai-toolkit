# Build stage: Agentflow mode

Agentflow is a separate, optional tool that keeps a locked plan, execution ledgers, command receipts and proof under `.agent/`. In Agentflow mode it holds the plan, progress, resume point and evidence, and this workflow runs the conversation: questions, approaches, approval, the test-first loop, commit and push questions, the review gate and the pull request draft. Nothing is kept twice, so there is no work file.

## When it applies

Detect it; never assume it.

- A `.agent/plan.lock.json` in this worktree, for this branch's work: Agentflow mode.
- Otherwise, at the start of a durable job, run `agentflow --version` (or the project's documented no-install invocation). If it reports a 1.x version, ask once: "Track this job with Agentflow?" Recommend yes when the project's agent instructions mention Agentflow. On no, or without Agentflow 1.x, use the work file (`work-file.md`) and say why.
- The short path never starts Agentflow. While a locked plan is on the branch, including one whose steps are all complete, there is no short path: an edit outside the plan's steps fails Agentflow's drift audit, so even a small change goes through the durable path as a plan amendment (`agentflow amend-plan`).

## Mapping

| Work file | Agentflow plan |
|---|---|
| Goal | `objective`, `scope`, `non_goals` |
| Decisions | `design_decisions` (`id`, `text`), cited from steps by `design_decision_ids` |
| Risks | `risk_level`, `invariants`, `rollback_plan`, `blocked_files` |
| Tasks | `steps` (`id`, `action`, `files`, `validation`) |
| `Sign-off:` | a step `preconditions` entry naming the sign-off |
| `Approved:` | `agentflow lock-plan`, run only on the person's yes |
| `Step:` and checkpoint | the execution ledgers; resume with `agentflow next-step --json` |
| Last check | command receipts from `agentflow run` |

## Sequence

For multiple pull requests, scope each locked plan to its phase in a separate worktree. Carry approved decisions forward.

1. The questions (`questions.md`) fill an unlocked plan: `agentflow init`, then the plan fields above, with `.agent/` in `allowed_files`, then `agentflow validate-plan .agent/plan.lock.json` until it passes.
2. Approval: show the objective, decisions, risks and steps, and ask for one yes. On yes, run `agentflow lock-plan .agent/plan.lock.json`, then `agentflow init-execution`.
3. Each task: `agentflow claim-step <id> --agent <name>`; the test-first loop, with each test run through `agentflow run --step <id> --gate <gate> -- <command>`, the gate a step `validation` entry, verbatim; `agentflow record-evidence --id <evidence id> --claim <what passed> --source <the run> --supports <id>` for the passing run, since `finish-run --strict` counts a step as proven only through evidence, not command receipts; `agentflow record-file-change --step <id> --path <path>` for each changed file; `agentflow verify-step <id>`, which must pass before `agentflow complete-step <id>`. Then commit that task's code alone, before the next `claim-step`. Before a step whose `preconditions` name a sign-off, stop for it.
4. Resume: if the plan is not locked (its `locked` field is not true), the approval has not happened: resume at the questions and approval, and claim no step. Otherwise `agentflow next-step --json` names the step. First compare `git status` and the latest commits with it, and say what differs.
5. Finish: `agentflow finish-run --strict` first; a failure stops work. Then the review gate in `finish.md`, with fixes to a completed step opened through `agentflow amend-step <id> --agent <name> --reason <finding>`, and `finish-run --strict` again after them. Then the closing commit and pull request draft, with `design_decisions` copied into both, and a short summary of the proof.

`.agent/` follows Agentflow's own artifact policy, local-only by default: `ai-build` never commits or deletes it. This mode targets Agentflow 1.x, whose artifact schemas are frozen under its stability policy.
