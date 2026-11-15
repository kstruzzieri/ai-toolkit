# Build stage: the durable work file

A durable job keeps its state in `docs/ai/work/<slug>.md`, committed on its branch so it follows the job to any worktree, machine or tool. Short jobs use `docs/ai/state/work/<slug>.md`, in the entry pack's format; resuming checks both folders. Slug: two to five lowercase, hyphenated words from the goal.

## Format

```markdown
# <title>

Status: designing | approved | in progress | reviewing | abandoned
Step: <the workflow step to resume at>
Branch: <branch>
Approved: <what was approved, and when, or not yet>

## Goal
<two to four lines: what, for whom, how we know it is done>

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

- `## Risks` only when there are risks; phase headings only with several pull requests.
- `## Checkpoint` is rewritten, never appended to: git history keeps the progress record. After each task, tick it, rewrite the checkpoint and `Step:`, and commit them with the task's code.
- No code, tool output, transcripts, or secret or sensitive values. Paths may be named.
- There is no done status: a finished job's file is deleted (`finish.md`). Every file that is not `abandoned` is open.

## Isolation

Check when the session starts, before the work file is first written; never mid-session. In a linked worktree, `git rev-parse --git-dir` differs from `--git-common-dir`.

- Stop when the checkout holds uncommitted changes that are not this job's, or when it is the main checkout and another open work file exists. Give the person `git worktree add <path beside the repository> -b <branch>` to open their tool in; run it only if asked.
- Otherwise branch in place. Durable work never commits on the default branch.
- Short work that turns durable: with only this job's changes in the checkout, branch in place. Otherwise stop, list this job's files, and give commands that carry them and the short work file to a new worktree (a patch from `git diff -- <files>`, applied there); remove them here only when the person says so.

## Branches

One branch and pull request by default. With several, each phase is a branch, and phase N+1 starts from the default branch after phase N merges; to continue before then, stay on the same branch, and its pull request covers both. The last phase's pull request deletes the work file.

## Resume

Run with no request, or with a slug. When exactly one open file applies (a durable file whose `Branch:` names the current branch, or the slug given), first compare `git status` and the latest commits with its checkpoint, and say what differs. Then resume by status:

| Status | Resume at |
|---|---|
| `designing` | the questions (`questions.md`) |
| `approved` | the first unticked task |
| `in progress` | `Step:`, not the first unticked box |
| `reviewing` | the review gate (`finish.md`) |

When more than one applies (an uncommitted short job and a durable file for this branch, say), or none does, list them and ask; never resume one on a guess, since an open file on the default branch may be a teammate's.

Without file access, print the work file after each change for the person to save; accept it pasted back.
