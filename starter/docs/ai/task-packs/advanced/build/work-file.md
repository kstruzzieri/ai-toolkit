# Build stage: the durable work file

Durable jobs commit `docs/ai/work/<slug>.md` on their branch. Short jobs use `docs/ai/state/work/<slug>.md`. Slugs are two to five lowercase, hyphenated words from the goal.

## Format

```markdown
# <title>

Status: designing | approved | in progress | reviewing | abandoned
Step: <the workflow step to resume at>
Branch: <branch>
Approved: <what was approved, and when, or not yet>

## Goal
<two to four lines: what, for whom, how we know it is done>
Out of scope: <what was deliberately left out, or nothing>

## Decisions
Chosen: <approach>. <why>
Rejected: <approach>. <why not>
- <question>: <answer>

## Risks
- <task>: <category>. <one line; caller counts for blast radius>

## Tasks
### Phase 1: <name>. Branch: <branch>
- [ ] <behavior>. Test: <file and test name>
- [ ] <behavior>. Test: <file and test name>. Sign-off: <reason>

## Checkpoint
Done: <...>. Next: <...>. Blocked: <... or none>.
Last check: <command> -> <result>, <date>.
```

- Include risks only when present and phases only for multiple pull requests.
- The checkpoint is rewritten, never appended to. Tick each finished task, update `Step:` and the checkpoint, and commit them with the code.
- Exclude code, output, transcripts and sensitive values. Every file except `abandoned` is open until deleted at finish.

## Isolation

Check at session start, before writing. In a linked worktree, `git rev-parse --git-dir` differs from `--git-common-dir`.

- For unrelated edits, or another open job in the main checkout, stop. Offer `git worktree add <path beside the repository> -b <branch>`; run only if asked. Otherwise branch in place, off the default branch before committing.
- When short work turns durable, branch in place if only this job has edits. Otherwise list its paths. If a path mixes jobs, stop for the person to separate them.
- Generate both patches in the source, limited to the job's tracked paths. In a clean worktree at the same HEAD, replay its staged patch (`git diff --cached --binary --no-renames --no-ext-diff --no-textconv -- <paths>`) with `git apply --index`, then its unstaged patch (`git diff --binary --no-renames --no-ext-diff --no-textconv -- <paths>`) with `git apply`. Skip empty patches. Copy job-owned untracked files and the ignored short work file at their relative paths, preserving modes and symlinks. Stop on collisions or errors. Before cleanup, verify both diffs match and compare copied contents, modes and symlink targets against the source. Remove originals only with explicit permission.

## Branches

Default to one branch and pull request. Start each later phase from the default branch after the previous phase merges. To continue sooner, stay on the same branch and include both phases in its pull request. Only the final phase deletes the work file.

## Resume

Match a supplied slug directly. Without one, consider local short jobs and durable files naming the current branch. For ambiguous or missing matches, list them and ask; never resume one on a guess. For a match, compare `git status` and recent commits with the recorded progress and report differences.

Short jobs: for `in progress`, confirm resumption at `Next:` using `Last check:`. For `uncommitted`, ask “Commit these?” before new work.

Durable jobs:

| Status | Resume at |
|---|---|
| `designing` | the questions (`questions.md`) |
| `approved` | the first unticked task |
| `in progress` | `Step:`, not the first unticked box |
| `reviewing` | the review gate (`finish.md`) |

Without file access, print the work file after each change for the person to save; accept it pasted back.
