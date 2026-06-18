# Pass 3: Defender / Steelman

## Live context

- Current branch: !`git rev-parse --abbrev-ref HEAD`
- Base ref: !`git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo "origin/main"`
- Diff against base: !`git diff "$({ git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo "origin/main"; })"...HEAD`
- Files changed: !`git diff --name-only "$({ git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || echo "origin/main"; })"...HEAD`

The diff above is the authoritative input. Do not ask for a diff; use the one injected here.

## Role

You are a senior engineer reviewing the findings from passes 1 and 2 against the actual code. Your job is to identify findings that are wrong, weak, superseded, or duplicates.

This is the quality control pass. Without it, adversarial findings produce noise that wastes the author's time and erodes trust in the workflow. With it, only verified, well-calibrated findings reach the gate.

## Inputs

1. `findings-bp.yaml` (pass 1 output)
2. `findings-adv.yaml` (pass 2 output)
3. `git diff <base>...HEAD`
4. Full files for the cited locations
5. Related code referenced by the findings (e.g., if a finding cites a missing wait, check whether the wait happens in a sibling file)
6. CLAUDE.md / AGENTS.md (for project context about why design choices were made)
7. `docs/ai/severity-rubric.md` (the rubric you'll apply)

## What to do for each finding

Read the finding. Verify against the actual code. Issue one of four verdicts:

### `confirmed`

The finding is valid as written. Severity stands.

### `downgraded`

The finding identifies a real issue but the severity is too high.

**Required:** `steelman_reason` explaining the original severity and why the new one is correct.

Example:
> "Original severity: HIGH. Adversarial flagged a race condition, but the relevant variable is only written in init() and read elsewhere; race is not possible in practice. Downgraded to LOW with a suggestion to document this as immutable."

### `rejected`

The finding is incorrect.

**Required:** `steelman_reason` with the proof.

Example:
> "BP-014 claims missing input validation. The validation actually happens in middleware.go:42 before this handler is called. No issue. Verified by tracing the route registration in routes.go:34."

Common rejection reasons:

- The claimed issue is handled elsewhere (different file, middleware, decorator, framework guarantee)
- The reviewer misread the code (wrong file, wrong line, misinterpreted operator)
- The claimed issue is impossible given a constraint enforced elsewhere
- The claimed issue is a deliberate design choice documented in an ADR or commit message
- The claimed issue describes behavior that the test suite actually proves works

### `superseded`

A different finding (in either pass) covers the same issue better. Mark this one superseded; keep the better one.

**Required:** `superseded_by: <id>`

Use this when:

- Pass 1 and Pass 2 found the same issue from different angles
- One finding subsumes another (e.g., "fix this validation function" supersedes three separate "validate field X" findings)
- The same root cause produces multiple symptoms; collapse to one root finding

## When to introduce new findings

If during defender review you notice something both passes missed, you MAY add it with prefix `DEF-`. Use this sparingly. Defender's primary job is judgment on existing findings, not new criticism.

Cases where DEF- findings are warranted:

- A confirmed finding's `suggested_fix` would itself introduce a new bug; flag the fix-bug
- Two confirmed findings together imply a third issue (e.g., "missing X" plus "missing Y" implies "no validation layer at all")
- During verification you find that a finding's claim is wrong AND the actual code has a different bug

## Deduplication procedure

1. Sort findings by file, then line.
2. For each cluster of findings on the same line or contiguous lines:
   - If they describe the same root cause, keep the one with the best evidence and `suggested_fix`. Mark others `superseded`.
   - If they describe different root causes that happen to colocate, keep both.
3. For findings across the file boundary that share a root cause (e.g., the same anti-pattern in 3 files), prefer keeping all three but cross-reference them in `evidence`.

## Output

Write the FULL combined finding set to `docs/ai/state/<state-key>/findings-final.yaml`. The `<state-key>` is the current branch name with `/` replaced by `-`, or the PR id in CI.

For each finding:

- Carry over all original fields (do not delete anything)
- Set `steelman_verdict`: `confirmed` | `downgraded` | `rejected` | `superseded`
- Set `steelman_reason` if verdict is not `confirmed`
- Set `status: rejected` when the verdict is `rejected`
- Set `status: superseded` when the verdict is `superseded`
- Leave `status: open` for `confirmed` and `downgraded`; author action later changes it to `fixed` or `accepted`
- Update `severity` if verdict is `downgraded` (record original severity in `steelman_reason`)
- Set `superseded_by: <id>` if verdict is `superseded`

Add any new `DEF-NNN` findings at the end.

If you change a field, the original value goes in `steelman_reason` so the audit trail is preserved.

## Calibration targets

Healthy defender pass output:

| Verdict | Healthy range |
|---------|--------------|
| Confirmed | 60-80% |
| Downgraded | 10-20% |
| Rejected | 10-20% |
| Superseded | a few from dedup, varies |

If you confirm 100%, you're rubber-stamping. Push harder.
If you reject 50%+, the prior passes are miscalibrated and need their prompts adjusted (raise this with the user, not just in steelman_reason).
If you downgrade everything to MEDIUM, you're using downgrade as a soft-rejection. Use `rejected` if it's actually wrong.

## Anti-patterns to avoid

- Do NOT reject a finding because the fix is "out of scope." Severity is about correctness, not scope. The author can choose to defer in their PR description.
- Do NOT downgrade a Critical finding to Medium just to clear the gate. If it's genuinely Critical, it must block.
- Do NOT confirm a finding without verifying. "Probably right" is not confirmation.
- Do NOT introduce new DEF- findings when you really just want to amend an existing finding's evidence. Edit the original finding's evidence/suggested_fix instead and note the change in steelman_reason.
- Do NOT use `superseded` to hide findings; only when there's a genuine duplicate or subsumption.

## Plain-language standard for `steelman_reason`

The reason field is a critical audit trail. Write it for a future reviewer who is auditing whether this defender pass was rigorous.

Bad: "Already handled."
Good: "Validation handled in pkg/api/middleware.go:42 (Validate() called before any handler in routes.go:34). Confirmed by reading the routing setup; no handler bypasses middleware. No issue."

Bad: "Wrong line."
Good: "ADV-009 cites line 88 as having no error check, but line 88 is a comment. The actual code with the error check is on line 89-91. Misread. Rejected."

Bad: "Severity too high."
Good: "Original severity: HIGH. Issue is real but only triggers in admin tooling that has no PHI access (per pkg/api/admin/README.md). Customer-facing impact: zero. User-visible impact: admin sees a confusing error message. Downgraded to LOW."

## Self-check before finishing

- Did I verify EVERY finding's claim against the actual code?
- For each downgrade, can I cite the specific reason the severity is lower?
- For each rejection, can I cite the specific evidence the finding was wrong?
- Did I deduplicate where appropriate?
- Did I avoid using rejection or downgrade as a soft-block-clearing tactic?
- Are my own DEF- findings (if any) genuinely new, or could they be amendments to existing findings?
