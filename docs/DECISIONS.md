# Decisions

Choices that look like oversights from the outside, recorded with what each one
prevents and what it costs.

`ARCHITECTURE.md` describes what the kit does. This file describes what it
deliberately does **not** do, and why the obvious improvement is worse. Every
entry below survived at least one external review pass; several were reproduced
as concrete failures against an earlier design before being fixed. Without this
record the next contributor — human or model — reads them as gaps and "improves"
them back into the failures they were written to close.

If you are about to remove one of these, the burden is to explain why the failure
it prevents no longer applies.

---

## Report Layer

The report layer's design went through three review passes. The table below is
what changed in the final pass and why; "v2" is the second design iteration,
which was reviewed and rejected.

| Decision | What it prevents |
|---|---|
| Tool ships in `starter/tools/` | `install-overlay.sh` and `SETUP.md` copy only `starter/.` — v2 shipped adopters nothing |
| **All trigger derivation removed** | The renderer cannot see the changed-file set. A "not met" trigger derived from finding locations reads as checked but is not. Model-supplied `changed_paths` would relocate the same fail-open, not close it |
| Declared missing context produces `NEEDS_HUMAN_REVIEW` | `review-rubric.md` ends with "treat it as a block". v2 derived `APPROVE` with context missing |
| **Every** stated/derived verdict mismatch is flagged | v2 silently swallowed a *correctly cautious* stated verdict, hiding the model's own escalation |
| Records may not claim a verified evidence state | Reproduced against v2: a record claiming `source-matched` for a nonexistent file rendered as a receipt |
| `source-matched` renamed `current-checkout-excerpt-matched` | It reflects whatever checkout exists at render time. It is an observation, not a durable receipt, and must not be named like one |
| `human-confirmed` renamed `human-reference-cited` | v2 granted trust with no reference field to justify it |
| Redaction runs **before** any file read | v2 read a sensitive file and then redacted, so a render could still disclose that a guessed line matched |
| Segment-aware globs replace `fnmatch` | `fnmatch`'s `*` crosses `/`: `secrets/*` wrongly matched `secrets/sub/x`, and `**/auth/**` missed root-level `auth/x` |
| Manifest parsing fails closed | Flow-style `sensitive_paths: [...]` or a missing manifest silently produced zero globs, disabling redaction entirely |
| Records use a `.txt` extension | A `.md` file is a second rendering surface; markdown viewers render embedded HTML that the trusted renderer escapes |
| Atomic, explicit output | `with_suffix` could target the record itself; `write_text` truncates before writing and follows symlinks |
| Screenshot paths are confined to `docs/ai/state/reports/assets/` | A record cannot make a shareable page copy an arbitrary in-repo image; the record stays text-only |
| Screenshot redaction precedes a root-anchored, no-symlink descriptor read; unsupported platforms refuse visibly | A pathname swap cannot redirect the post-classification read into a sensitive file |
| PNG/JPEG magic only, with one 4 MB report-wide byte budget | SVG cannot reopen executable content, and repeated findings cannot balloon the HTML without bound |
| `--validate` never opens screenshots | A verdict-only CI check does not read or encode bytes that cannot affect the gate |
| Pilot `ai-review` only | `ai-debug` emits root cause / fix / regression test, not severity findings. v2 told it to "state your verdict" with no verdict defined |
| `--root` is required, never defaulted | A cwd default verifies evidence against whatever repository happens to be current |

### Rejected alternatives

**Model-supplied `changed_paths` to enable escalation triggers.** Rejected: a
negative trigger is credible only when the renderer has complete, authoritative
inputs. Taking the changed-file set from the assistant relocates the fail-open
boundary rather than closing it, and a caveated "not met" trigger still reads as
checked.

**A model-supplied commit SHA or content digest to make evidence durable.**
Rejected: it does not make the check reproducible, because the value carries no
more authority than the claim it is meant to substantiate. Real commit binding
requires an externally trusted snapshot or manifest.

**Dropping the checkout comparison entirely.** Rejected: it discards a useful
check. The comparison is honest as long as its name says exactly what it covers,
which is why the state is called `current-checkout-excerpt-matched`.

### Deferred, with the upgrade path

Commit-bound receipts. Escalation-trigger derivation — the correct input is a
changed-file manifest produced by CI or VCS and read as a sidecar, **never** by
the renderer executing git. The reports index, recurrence analysis, `ai-debug`
as a second report-producing workflow, and the remaining packs.

Fail-closed branches in `_is_sensitive` (`starter/tools/render_report.py`) return
`True` when the path cannot be resolved or resolves outside the repo. That is
deliberate: an unresolvable path is redacted, not passed through. See the
docstring at the function for the symlink case it closes.

---

## Invocation Layer

**Generated artifacts are committed, not generated by adopters.** The 30 skill
and prompt artifacts under `starter/` are compiled from
`starter/docs/ai/invocations.yaml` by a maintainer-side tool. Adopters receive
them prebuilt and never run the generator, so the overlay works on copy with no
Python step.

The cost is that committed compiler output can go stale. That is closed by
`tools/generate_invocations.py --check`, which regenerates into a throwaway tree
and diffs against what is committed; the test suite runs it, so skipping the
regeneration step fails the build. Idempotency tests do not cover this — they
establish `emit(emit(x)) == emit(x)`, not `committed == emit(registry)`.

### Missing context and unknowns

These rules, in the shared wrapper `MISSING_CONTEXT_RULE` and in
`task-packs/advanced/plan-feature.md`, read as relaxed safety. Each closes a failure
from a real `ai-plan-feature` run in a repository without the overlay installed.

| Decision | What it prevents |
|---|---|
| An absent `docs/ai/` file is not a finding or a risk; the nearest repository guidance is the project context, and each remaining gap is stated once on a `Context gaps:` line | The plan called the overlay files "required" and restated their absence four times (intro, two Risk rows, a sign-off item), burying the one gap that mattered |
| Unknown `sensitive_paths` and `review_escalators` become one Human sign-off line, and "never assume none apply" | A Risk row that restates an absence reads as an analysed risk; silence reads as an empty list |
| A workflow source that says where missing context goes overrides the one-line rule | A report record's `## Context` accepts only `loaded:` and `missing:` lines, so a `Context gaps:` line there fails the parse |
| Unknowns are each marked blocking or non-blocking, with no numeric threshold | A "more than two Unknowns" trigger was gamed: the model counted its unknowns ("the second unresolved input") to stay under it |

---

## Install and Upgrade

**The overlay installs by copying, and never overwrites.** `tools/install-overlay.sh`
copies tracked files from `starter/` and skips any path that already exists,
reporting what it skipped. That is deliberate: an adopter's own
`.github/copilot-instructions.md` or edited task pack must survive an install.

**The consequence is that there is currently no automatic in-place update for
existing files, and that is a known gap rather than an oversight.** Re-running
the installer copies every tracked overlay path whose destination is absent,
including one the adopter deliberately deleted, and leaves every present path
untouched. It can therefore restore deletions but cannot automatically deliver
a fix to an edited task pack.

### Why it cannot simply overwrite

An automatic upgrade must distinguish at least these states:

| State | Correct action | Requires |
|---|---|---|
| untouched since install | overwrite with the new version | knowing the old version's content |
| edited by the adopter | never clobber; surface a merge | knowing the old version's content |
| previously installed, now absent | preserve the adopter's deletion unless they request a restore | knowing the old file list |
| new in this kit version, destination absent | install it | the new file list and an absence check |
| new in this kit version, destination present | preserve it as adopter-owned and report the collision | a collision check |
| removed from this kit version | delete only when unchanged; otherwise preserve and report | knowing the old version's content and the new file list |

The current `[ -e "$dest" ] || [ -L "$dest" ]` check safely skips every present
destination, but it cannot distinguish untouched content from an edit or
collision, nor an adopter deletion from a genuinely new kit path. Overwriting
or restoring either kind of adopter change is the same class of loss the
adapter-generation preflight in `tools/generate-context.sh` exists to prevent.

### What does not solve it

**An ignored install-event receipt is not an upgrade baseline.** A toolkit commit
and `starter` tree OID identify at most the nominal committed source; they do not
capture dirty source bytes or provide a per-path baseline, and an ignored receipt
does not survive a clone.

### The shape of the fix, and why the halves are sequenced

**A trusted baseline must exist before an automatic in-place upgrade.** The
installer cannot infer one from the target contents alone. Without one it must
retain skip-and-report behavior unless the adopter supplies a trusted baseline;
manual comparison and merge remain available.

1. **Record.** *(Implemented.)* The installer writes a manifest into the adopter's
   project: the toolkit commit, the `starter` tree OID, and each installed path's
   Git blob OID, mode, and type. It lives at `docs/ai/install-manifest.txt`, is
   tab-separated with the path last, and records only paths the installer actually
   installed. See "How the recording half behaves" below.
2. **Apply.** An `--upgrade` mode compares each path's blob, mode, and type with
   the manifest. Unchanged files are overwritten. Modified files and new-path
   collisions preserve adopter content and surface the kit version without
   overwriting another path. Adopter deletions stay deleted unless explicitly
   restored. New paths are installed only when absent; removed paths are deleted
   only when unchanged. This is the behaviour `dpkg` uses for conffiles.
3. **Optional refinement.** When the manifest's tree object is available in a
   toolkit checkout and the per-path baseline is known to match that tree,
   `git merge-file` can perform a real three-way merge. Otherwise the process
   stays at step 2.

Direct release-archive extraction runs no installer. Until release artifacts
carry an authoritative baseline, those installs remain manual and are not
eligible for automatic in-place upgrades.

### How the recording half behaves

These choices in the manifest writer read as oversights and are not.

**Blob OIDs are hashed from the installed file, never read from the source index.**
A dirty `starter/` checkout installs bytes that neither the recorded commit nor
the recorded tree describes. The commit and tree name the nominal source; only a
hash of what landed describes the baseline an upgrade compares against. That is
also why they are recorded per entry rather than in a header — a re-run from a
newer toolkit commit would otherwise leave one header describing entries from two
different sources. Hashing uses `--no-filters`: source or global Git clean filters
may canonicalize distinct byte sequences to the same blob, which cannot prove that
an adopter file is unchanged.

**A re-run merges into the existing manifest instead of replacing it.** The
installer copies only the paths whose destination is absent, so a manifest built
from that run alone would describe those paths and drop every entry from the
first install. The baseline for the untouched majority would disappear silently,
making exactly the paths an upgrade exists to update permanently ineligible for
it.

**Skipped paths are absent from the manifest, deliberately.** A skipped
destination holds adopter content. Recording a kit baseline for it would tell a
later upgrade that the adopter's own file was untouched kit content, which is a
licence to clobber it.

**A pre-existing file at the manifest path aborts the install (exit 6) rather
than being overwritten or merged into.** Anything there that this installer did
not write is adopter content, and the never-overwrite rule does not stop applying
because the path happens to be the one the kit wants. The check is the marker on
the first line, so a symlink or a directory at that path aborts too. The
temporary file is created with `mktemp` for the same reason: a fixed
`install-manifest.txt.tmp` is an adopter path like any other, and redirecting
into it truncates their file or follows their symlink out of the repo entirely.
An absent manifest is published with an atomic no-clobber hard link, and re-runs
hold a lock. Before replacing an existing manifest, the installer atomically
moves it to a unique claim, rechecks its content, and publishes the replacement
with another no-clobber link. Interference restores that claim when the manifest
path remains free or preserves it at the reported recovery path, so neither
version is destroyed.

**A failed transaction removes only unchanged files it created.** Manifest
workspace and publication checks happen before copying where possible. Each
destination is copied to a same-directory temporary file and claimed with an
atomic no-clobber hard link, so a partial copy is never published and a path that
appears during copying is preserved. If a later step still fails, the exit
handler atomically moves each new destination to a unique claim, then compares
its inode, mode, and raw-byte hash with the staged file retained by the
transaction. Only that exact unchanged copy is removed; a concurrent replacement
is restored or preserved at the reported recovery path. A retry can therefore
record every path it installs instead of silently treating files left by a
failed run as adopter-owned collisions.

**Manifest parsing fails closed, and before the first file is copied.** An entry
that does not match the expected shape aborts with exit 6 rather than being
carried forward or dropped. Dropping it loses a baseline silently; carrying it
forward hands a corrupted entry to the half that decides whether to overwrite,
where misreading one as unchanged destroys adopter work. Modes are limited to
regular non-executable and executable files; each entry's object IDs must all be
exactly 40 hex or all exactly 64 hex for a `sha256` repository. CRLF checkouts
are normalized while parsing, and an unterminated final entry is still
processed. This mirrors the report layer's fail-closed rule above.

**`blob` is a literal, so regular-file-ness is a checked invariant.** `cp -p`
follows a symlink, so a symlinked path in `starter/` would copy content from
wherever it points and be recorded with a mode and type the kit never shipped.
The installer preflights every tracked leaf and parent before copying and aborts
(exit 7) instead. It also rejects carriage returns, tabs, and newlines that the
line-oriented manifest cannot encode. The overlay contains none today; the checks
keep the recorded type and path honest if one is ever added.

### Two constraints that are easy to get wrong

**The manifest must live at a trackable path.** The recommended
`docs/ai/state/` ignore rule in `starter/gitignore-additions.txt` would hide a
newly written manifest from `git status` and ordinary `git add`. It is therefore
written to `docs/ai/install-manifest.txt`, one level above that rule, and the rule
carries a comment against broadening it to `docs/ai/`. Once tracked, an ignore
rule does not remove it from a clone. Keeping it tracked also makes an upgrade
reviewable as an ordinary diff; the cost is one file in the adopter's repository
that they did not author.

**A missing manifest must degrade, never guess.** Without a trusted external
baseline, adopter edits are indistinguishable from untouched kit content. That
case must fall back to the current skip-and-report behaviour and say plainly
that it cannot upgrade in place. Inferring a baseline from mtimes, from the
adopter's git history, or from "it looks unmodified" reintroduces exactly the
silent-clobber failure the copy-only install was written to avoid.

---

## Provenance

The reasoning above was reconstructed from `.scratch/`, which is gitignored and
therefore machine-local. Anything in `.scratch/` that explains a decision belongs
here instead — that directory is one `rm -rf` from gone.
