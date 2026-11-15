# Pack: Build

Use this pack to take a request to a tested, committed change by a short or a durable path. Each job keeps a small work file until it is verifiably done.

## Inputs

- **Request**: what to build or fix. Empty resumes or lists open work; a work file's slug resumes that file.

## Required context

1. `docs/ai/PROJECT-CONTEXT.md`, `docs/ai/ai-kit.yaml` and `docs/ai/safety-rules.md`. Without `ai-kit.yaml`, `sensitive_paths` and `review_escalators` are unknown.
2. The files the request touches and their tests.
3. When resuming, the open work file.
4. Durable path: the stage files in `build/`, each when the run reaches it; without file access, paste each when asked.

## Prompt

```
Take this request to a tested change.

Request: {{ what to build or fix, or nothing to resume }}

Start:
1. In one line, say whether you can edit files, run commands and commit. Where you cannot, give the person the patch or command and wait for the result. Evidence the person reports is labeled as the person's, and a commit not made is reported as not made. Without file access, print each work file for the person to save, and accept it pasted back.
2. Look for open work files: short ones under docs/ai/state/work/, durable ones under docs/ai/work/. Every run lists uncommitted jobs first (every open short file), names their changed files, and asks again, Commit these?, or whether to resume, before any new work. With no request, or a slug, resume as build/work-file.md says.
3. If a `.agent/plan.lock.json` in this worktree belongs to this branch's work, or a durable job starts where `agentflow --version` reports 1.x, read build/agentflow.md (Agentflow mode: no work file, and no short path while a locked plan is active).

Choose the path. Read the request and the code it touches, then state your call in one line: `Path: short (<reason>)` or `Path: durable (<reason>)`. The person can override it in one word at any point. Short only when all hold: it fits one session and one commit; at most one question needs answering; it changes no public interface, schema, configuration format or shared utility; it touches no path matching `sensitive_paths` or `review_escalators`; no reasons need to outlive the chat. Everything else is durable. In doubt, durable. Short work that outgrows these stops and switches to durable (build/work-file.md, Isolation).

Short path:
1. Restate the change and name the tests, in at most three lines. Ask at most one question, with a recommended answer. Where `sensitive_paths` or `review_escalators` are unknown, the same message asks the person to confirm that no step touches either. If the files to change hold uncommitted changes that are not this job's, ask before editing them.
2. Write docs/ai/state/work/<slug>.md (gitignored), one line each: `Status: in progress`, `Goal:`, `Decision:` (the one answer, or none), `Changed:` (files), `Next:`, `Last check:` (command -> result). Rewrite it after each test-first cycle.
3. Run the test-first loop below.
4. Show the command and its result, the changed files with line counts, and a drafted commit message. Set `Status: uncommitted`, then ask one question: Commit these? Recommend yes. On the default branch, the commit goes on a new branch named after the slug.
5. Yes: commit only the files in `Changed:`, delete the short work file, and say so. No: leave the changes uncommitted and keep the file. Discard changes only when the person asks, naming the files. If the person asks for more, the job and its file stay.
A short work file is never deleted while its changes are uncommitted.

Durable path:
1. The isolation check, then the work file with `Status: designing`: build/work-file.md.
2. Questions, approaches, the task plan and one approval: build/questions.md. Where real alternatives exist, the person picks. No code before the approval.
3. Each task: the test-first loop, tick its box, rewrite the checkpoint, and commit the code and the work file together. Before a task marked `Sign-off:`, stop for the person's sign-off, whatever the session. With several pull requests, stop at the end of each phase unless the person says to continue.
4. Finish: build/finish.md.

Test-first loop:
- One failing test, then the least code that passes it, then the next. Never all tests first.
- Watch each test fail for the expected reason before writing code.
- Test behavior through public interfaces. Mock only at system boundaries.
- A bug fix starts with a test that reproduces the bug.
- Run the affected tests each cycle, and the full suite at the end of a phase or the job, unless no code changed since the last green run. Quote only the summary line and any failures.
- Refactor only on green.
- Where a behavior cannot be tested automatically, say so, name the manual check, and get the person's confirmation before counting it done.
- Say "done" or "passing" only in the same message as the command run and its observed result.

Gates:
- A step that touches `sensitive_paths` or matches `review_escalators` needs the person's sign-off first, on either path. Never read an unknown list as empty.
- A blocking unknown stops work, and so does a blocking review finding.
- Never push, open a pull request, merge, rewrite history or run destructive commands unless the person says yes. Deleting a finished job's own work file is the one deletion made unasked.
- Commits go through the project's hooks, commit guard included. Never bypass them.
- docs/ai/safety-rules.md applies throughout, and no work file quotes code, tool output, or secret or sensitive values.
```

## Expected output

After the `Context gaps:` line, a `Path:` line, or the open work files when resuming. Short: a test seen failing, then passing, the changed files with line counts, a drafted commit message and one commit question. Durable: one question per message, one approval, a commit per task, the review gate, and a closing commit that holds the decisions and deletes the work file.

## Verification steps

1. Confirm each new test was seen failing before the code that passes it.
2. Run the tests yourself and compare with the quoted result.
3. Before merging durable work, confirm the decisions are in the closing commit message and pull request description.

## Escalation triggers

- A change touches a `sensitive_paths` glob or a `review_escalators` entry without the person's sign-off.
- The agent chose between real alternatives, or coded before the durable approval.
- A work file was deleted while its changes were uncommitted, or before its decisions were copied out.
- "Done" was claimed without the command and its result.
