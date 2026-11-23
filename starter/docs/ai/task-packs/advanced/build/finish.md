# Build stage: finish

Read this on the durable path once the current phase's tasks are ticked (all tasks for a single-phase job). In Agentflow mode, `agentflow.md` adds its strict proof check before step 2.

1. **Full suite.** Run the project's full test suite and quote the command and its summary line. It must be green. Rerun it only if code changed since the last green full run, and say which run you rely on.

2. **Review gate.** When using a work file, set `Status: reviewing` and `Step: review gate`, and commit the work file. Ask once: will they run `ai-review` (the review in `docs/ai/review/core-review.md`) on this branch in another harness, or in a fresh session of this one, and bring back its result or saved record? A reviewer that did not write the change catches what its author misses; tell them to give it this harness and model as the author. On no, run it here and call it a self-review wherever you report it. Either way it reviews the branch's changes against the default branch; with several pull requests, this phase's changes. On `APPROVE`, go on. On `REQUEST_CHANGES` or `NEEDS_HUMAN_REVIEW`, each blocking finding becomes an unticked task in the work file, and the job stops there: report the findings and ask. Fixing them needs the person's go-ahead, as the review itself fixes only when asked. After the fixes, run the affected tests and re-review the affected changes. A saved review record is written only when the person asks for one.

3. **Completion signal.** The phase is ready only when its tasks are ticked, the full suite is green with its evidence shown, no blocking review finding is open, and the person has confirmed the phase's manual checks. The job is complete only after the final phase.

4. **Closing commit.** Copy `## Decisions` (the chosen approach, the rejected ones with their reasons, and the answers that shaped the work) and the `Out of scope:` line into the commit message body, with one `-m` per paragraph. When using a work file in the final phase, delete the work file with `git rm` in the same commit. For an intermediate phase using a work file, keep the work file and record the next phase in its checkpoint and `Step:`. Set its status to `approved` for the next approved phase and name its branch in `Branch:`. Draft the pull request description from the repository's template (AGT-08 in `docs/ai/standards.md`): the same decisions and out of scope under `## Decisions`, and under `## Needs a human call` each choice you are not confident in or a review disputed, deleting that section when there is none. Both, because squash settings differ: some repositories keep the branch's commit messages on merge, others keep only the pull request description. The commit goes through the project's hooks; never bypass them.

5. **Final message.** Say what was copied where, what happened to any work file, and that the branch is not pushed. Ask one question: push and open the pull request with the drafted description? Do it only on yes. On no, name the branch and say it is local only.

## Abandoned work

Never deleted automatically. When the person drops a job, set `Status: abandoned` and add the reason to `## Decisions`. Delete the file only when they ask: `git rm` in a commit for a durable file, a plain delete for a short one. When listing open work files, offer to delete any whose checkpoint is older than 30 days.
