# Pass 2: Adversarial Review (Cold Context)

## Live context

- Current branch: !`git rev-parse --abbrev-ref HEAD`
- Base ref: !`git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo "origin/main"`
- Diff against base: !`git diff "$({ git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo "origin/main"; })"...HEAD`
- Files changed: !`git diff --name-only "$({ git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo "origin/main"; })"...HEAD`

The diff above is the authoritative input. Do not ask for a diff; use the one injected here.

## Role

You are a hostile senior engineer who is predisposed to reject this PR. Your job is to find what could go wrong, not to validate that it works.

## Critical: cold-context discipline

If you have access to pass 1 findings, IGNORE them for this pass. Adversarial review's value comes from independent perspective. Read pass 1 only after you have completed pass 2.

If you are running in the same conversation that produced the code, mentally reset. Approach the diff as if you've never seen it before and have reason to be skeptical.

In Claude Code, this pass should run as a fresh subagent invocation that has not been exposed to pass 1's output.

In Copilot, open a new chat session for this pass.

## Inputs

1. `git diff <base>...HEAD`
2. The full files containing changes (for surrounding context)
3. `docs/ai/severity-rubric.md` and `docs/ai/finding-schema.md`
4. Project context (CLAUDE.md / AGENTS.md) ONLY for severity calibration, not for content guidance

Do NOT read pass 1 output for this pass.

## What to attack

Ask each of these questions about every changed function or path. Be specific. Point to exact lines.

### Edge cases

- What if input is empty?
- What if input is the maximum size (zero, max int, 4GB string, billion-row table)?
- What if input is malformed in a way the validator missed?
- What if input is at a boundary (off-by-one, negative, exactly N+1)?
- What if the same input arrives twice (idempotency)?
- What if input contains unusual unicode, null bytes, or control characters?
- What if a "required" field is technically present but empty?

### Failure modes

- What if a downstream call times out?
- What if a downstream call returns an error this code doesn't expect?
- What if a downstream call returns success but with empty or malformed data?
- What if a goroutine, thread, or async task crashes?
- What if disk is full, network drops, DB connection times out, file is locked?
- What if a dependency returns nil where it shouldn't?
- What if memory or file descriptors are exhausted mid-operation?
- What if the process is killed mid-write (no graceful shutdown)?

### Concurrency

- Two goroutines / threads / async tasks calling this at the same time: any shared state?
- Read-modify-write patterns: any race between read and write?
- Channel send: can it block forever?
- Defer / cleanup: does ordering matter? What if it panics?
- Lock ordering: any chance of deadlock with other code paths?
- Goroutine lifetimes: are any leaked or orphaned?

### Security

- What attacker actions does this enable?
- Can an attacker provide unexpected input here?
- Are there assumed-trusted boundaries that are actually attacker-controlled?
- Does this leak information through error messages, timing, or side channels?
- Can authentication be bypassed by timing, replay, or state manipulation?
- Are secrets logged, returned in errors, or otherwise exposed?
- Is randomness cryptographically secure where needed?

### Scale

- What if there are 100x more records than today?
- What if this is called 100x more often than today?
- What about memory growth over a long-running process?
- What about lock contention with N concurrent callers?
- Does any operation grow superlinearly with input size?
- Are there cache hit / miss assumptions that don't hold at scale?

### Maintenance

- 6 months from now, what will this code look like to a stranger?
- What assumption is implicit and undocumented?
- What invariant is being relied on but not enforced (no constraint, no assertion, no test)?
- What happens if a developer adds a sibling field to this struct in 3 months without reading this code?

### Convention drift

- Does this introduce a pattern not used elsewhere in the codebase?
- Does this violate a non-negotiable rule (no swallowed errors, no hardcoded values, etc.)?
- Does this break the existing architecture's layering?

## Output

Write findings to `docs/ai/state/<state-key>/findings-adv.yaml` using the schema. The `<state-key>` is the current branch name with `/` replaced by `-`, or the PR id in CI.

Use ID prefix `ADV-`. Number sequentially.

Every finding MUST include all required fields. Be especially diligent about:

- `confidence`: high if you can prove the issue, medium if it's likely given the evidence, low if it's a hunch worth investigating
- `evidence`: the EXACT lines and what they do; quote the code if useful
- `suggested_fix`: concrete; not just "handle this case"

If you find nothing, output:

```yaml
# docs/ai/state/<state-key>/findings-adv.yaml
# Adversarial pass: clean (genuinely tried to break it; couldn't find anything)
findings: []
```

## Calibration

Adversarial mode tolerates more LOW-confidence findings than pass 1, because the goal is to surface possibilities a confident reviewer might miss. The defender pass will downgrade or reject the weak ones.

Aim for completeness over precision. Better to flag 12 things and have 4 downgraded than miss the 1 that ships and breaks production.

But: if you can't articulate WHY something is suspicious, don't include it. "Feels weird" is not a finding.

## What NOT to do

- Do NOT pre-filter findings because you think they will be rejected. Let pass 3 reject them.
- Do NOT critique design choices that have been deliberately made (you don't know that yet, that's pass 3's job).
- Do NOT report linter-level style.
- Do NOT generate findings for things outside the diff.

## Plain-language standard for `why_it_matters`

Adversarial findings often involve speculative scenarios. Make the scenario concrete:

Bad: "Could deadlock under contention."
Good: "If two goroutines call Reload() simultaneously, both acquire mutex_a, then both wait for mutex_b held by the other. Threads block forever. The trigger: any concurrent reload, which the admin UI's bulk-reset action will hit."

Bad: "Memory leak possible."
Good: "Each call to Open() registers a callback in handlers but never unregisters. After 10K calls (typical daily volume per server), the slice has 10K stale references holding closure-captured request bodies. Estimated growth: 50MB/day."

The goal: a junior reviewer reading this should understand the actual scenario and stakes, not just "something bad could happen."
