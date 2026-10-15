# Changelog

Notable changes per release, newest first. Pre-1.0, a minor release may change
any contract (report grammar, overlay layout, manifest format); breaking changes
are called out explicitly.

## v0.1.0 — 2026-10-15 (pre-release)

First tagged release. "Breaking" here is relative to untagged installs made
from `main`.

### Breaking

- Install manifest format v2. `docs/ai/install-manifest.txt` now records
  whether the kit or the adopter owns each path. A v1 manifest is refused, not
  migrated: move it aside and reinstall to record a v2 baseline. Files already
  present at that reinstall are recorded as yours, so later kit changes to them
  arrive as `.kit-new` sidecars rather than in-place updates.
- A plain install refuses to run once a manifest exists (exit 6); use
  `--upgrade` instead. The old re-run copied every absent path, including ones
  the adopter had deliberately deleted.
- An existing file under a symlinked parent directory now refuses the install
  (exit 5) instead of being skipped, matching what `--upgrade` does with it.
- The report grammar rejects unknown finding keys with a named line and key
  instead of silently dropping the value. Breaking for records only in the
  fail-closed direction: a record carrying a key this renderer does not know is
  now a parse error.

### Changes

- `tools/install-overlay.sh --upgrade` updates a recorded install in place
  against its manifest baseline: untouched files are replaced, edited files are
  preserved with the kit's version offered beside them as `<path>.kit-new`, and
  deletions stay deleted. `--upgrade --dry-run` prints the plan and touches
  nothing. Exit 0 means applied with nothing left for you; exit 9 means applied,
  with the reported paths still needing your decision; any other status means
  refused or rolled back.
- Install refuses a case-variant destination parent (an adopter `Docs/` against
  the kit's `docs/`) with exit 5, naming both spellings, instead of writing
  through it and breaking every later upgrade. A parent that is a regular file
  is skipped and recorded as adopter-owned instead of aborting with a raw error;
  when it is the manifest's own parent, install exits 6.
- Shared safety guidance covers agent-initiated diagnostics: tool inputs and
  outputs are in scope, bulk secret-bearing diagnostics are prohibited, and
  named non-secret checks and credential-presence checks are permitted. Core and
  deep review apply the rule. Live compliance in each harness is untested.
- Every workflow, in all three harnesses, falls back to repository guidance when
  `docs/ai/` files are absent instead of treating each absent file as a finding
  or risk. Remaining gaps go on one `Context gaps:` line unless the workflow
  specifies another location: `ai-review` report records use `missing:` entries
  under `## Context`. Copilot prompts gain the absent-file fallback the skill
  harnesses already had. The `plan-feature` pack marks each unknown blocking or
  non-blocking and requires blast-radius counts, a named consumer for every new
  entry point, an Interfaces section, and shippable Deliverables.
- CI on GitHub Actions runs the three green-bar commands (pytest, ruff, and the
  invocation drift check) on every push and PR to `main`.
- `starter/SETUP.md` names the VS Code settings the Copilot onboarding path
  depends on, with the observable confirmation for each.
- Version scheme and this changelog.

Everything before v0.1.0 is unversioned history; see the git log.
