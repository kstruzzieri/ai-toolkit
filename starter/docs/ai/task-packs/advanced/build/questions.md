# Build stage: questions and approval

Read this on the durable path, after the isolation check in `work-file.md` and before any code. It covers the questions, the approaches, the task plan and the one approval. In Agentflow mode, everything recorded here goes into the unlocked plan instead of a work file (`agentflow.md`).

## Questions

- Check the code and docs first. Never ask what the code or the docs already answer.
- One question per message. Give your recommended answer and what the answer changes in what gets built.
- Stop asking when no remaining question would change what gets built.
- Write each answer into the work file's `## Decisions` as it lands, as `- <question>: <answer>`. When an answer replaces an earlier one, replace it; do not keep both.

## Approaches

- Where real alternatives exist, lay out two or three, each grounded in the code it touches, with what it trades off and which you recommend. The person picks. Never choose between real alternatives for them.
- Drop any approach the code or the goal rules out. Do not invent alternatives: where there is one sensible way, say so in one line and move on.
- Record the choice as `Chosen: <approach>. <why>` and each other approach as `Rejected: <approach>. <why not>`.

## Planning the tasks

- Break the work into tasks, each one behavior and the test that proves it: `- [ ] <behavior>. Test: <file and test name>`.
- When the work crosses modules, changes a contract (a public interface, schema or configuration format), has an irreversible step, or needs several pull requests, apply the Risks and Human sign-off sections of the `plan-feature.md` pack: list each risk under `## Risks`, with caller counts for blast radius, and mark each task that needs sign-off `Sign-off: <reason>`.
- With several pull requests, group the tasks into phases, one pull request each.
- A task that touches a path matching `sensitive_paths` or `review_escalators` is marked `Sign-off:`.
- A blocking unknown, one whose answer would change a task, an interface or the task order, returns to the questions. No task is ready while one is open.

## Approval

Ask for one approval of the work file: goal, decisions, risks, and tasks with their `Sign-off:` marks. Where the project's `ai-kit.yaml` was not provided, the same request asks the person to confirm that no task touches `sensitive_paths` or `review_escalators`; never read an unknown list as empty.

On yes, set `Status: approved` and `Approved: <what was approved, and the date>`, and commit the work file. No code is written before this approval. A later change to the goal, a decision or the tasks needs the person's yes again.
