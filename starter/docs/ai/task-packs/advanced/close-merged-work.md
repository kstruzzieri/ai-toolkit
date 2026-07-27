# Pack: Close Merged Work

Use this pack after a pull request merges to verify the merge, close its tracker loop, reuse Agentflow proof when available, and hand off only concrete remaining work.

---

## Inputs

- **Pull request**: URL or repository and number.
- **Tracker item**: optional issue or ticket key; omit when the PR has an authoritative link.
- **Worktree**: local repository path containing any Agentflow run artifacts.

## Required context

1. Authoritative pull-request metadata, including state, base branch, head SHA, merge commit, and linked issues.
2. The tracker item and its acceptance criteria, comments, and current status.
3. Current branch, HEAD, working-tree status, and repository guidance.
4. `.agent/plan.lock.json`, execution ledgers, and proof artifacts when this work used Agentflow.

## Prompt

```text
Close the merged work in this order:

Pull request: {{ URL or repository and number }}
Tracker item: {{ optional issue or ticket key, or `omit` }}
Worktree: {{ local repository path }}

1. Verify the pull request is merged using authoritative repository-host metadata. Record the PR URL, base branch, merged time, and merge commit. If it is not merged, stop without changing the tracker.

2. Resolve the tracker item from explicit input, linked issues, branch or commit references, and repository guidance. Do not invent or guess a ticket. If no unique item can be established, ask before making an external change.

3. Use Agentflow as an optional proof gate, not as the tracker:
   - If a locked `.agent/plan.lock.json` exists and the current worktree corresponds to this PR and plan, run `agentflow finish-run --strict --json`. If the console command is unavailable, use the repository's documented no-install invocation.
   - If the gate fails, record the diagnostics. Add a tracker note that the PR merged but proof is incomplete; do not mark the tracker item done.
   - If no locked plan applies, report Agentflow as not applicable. Never manufacture proof from unrelated worktree state.

4. Update the tracker only after merge and proof state are known. Add the PR URL, merge commit, concise delivered scope, verification evidence, and any residual risk. Transition to Done only when the tracker acceptance criteria are satisfied; otherwise use the appropriate active or follow-up state.

5. Determine whether concrete work remains. When Agentflow applies, run `agentflow next-step --json`. If it returns an incomplete step, run `agentflow export-handoff --step <id> --format markdown` and report the created path. Produce a one-sentence handoff prompt naming the next objective and authoritative artifact. If no work remains, output `None — work closed.` Do not invent follow-up tasks.
```

## Expected output

- **Merge**: verified PR, base branch, merged time, and merge commit; or `Not merged — <reason>`.
- **Agentflow**: passed, failed with diagnostics, unavailable, not applicable, or `Not evaluated — <reason>`.
- **Tracker**: item updated, resulting status, and the exact note added; or `Not updated — <reason>`.
- **Handoff**: Agentflow packet path plus one sentence, `None — work closed.`, or `Not evaluated — <reason>`.

## Verification steps

1. Re-read pull-request metadata. When merged, confirm the merge commit; when not merged, confirm the recorded reason and that the tracker was unchanged.
2. When applicable, preserve and inspect the JSON result from `finish-run --strict --json`.
3. Re-read the tracker only when it was updated, then confirm the intended status and comment.
4. Confirm any exported handoff names a real incomplete plan step.
5. Confirm no unrelated files, tickets, or project state changed.

## Escalation triggers

- Pull-request state, merge commit, or local worktree identity does not agree.
- Multiple tracker items are plausible or the acceptance criteria are incomplete.
- Agentflow proof fails, is stale, or belongs to another plan.
- Updating the tracker requires credentials, permissions, or a transition not already authorized.
