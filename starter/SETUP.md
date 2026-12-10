# Overlay Setup Guide

Four steps to install the AI toolkit overlay into an existing project.

## Requirements

- **macOS or Linux:** Git and Bash. The installer runs on the Bash 3.2 that macOS ships.
- **Windows:** Git for Windows. Run the commands in this guide from Git Bash. The optional
  report renderer runs under WSL or in a dev container, not on native Windows Python.
- **Commit guard (Step 3):** Git 2.22 or newer, released in 2019. With an older Git the
  guard cannot read the staged changes, so it blocks every commit and says why. It works
  with GNU grep, macOS grep and BusyBox grep, the `grep` of Alpine Linux; the rest of the
  kit is not tested on Alpine.
- **Report renderer (optional):** Python 3.11 or newer, standard library only.

## Step 1: Copy the overlay into your project root

From a Git checkout of this toolkit, run the installer:

```bash
path/to/ai-toolkit/tools/install-overlay.sh your-project
```

It copies only tracked files, preserves executable bits, and reports existing files instead of
overwriting them. Alternatively, download a release zip and extract the **contents** of `starter/`
at your project root. That install records no manifest, so `--upgrade` cannot update it later;
clone the toolkit if you want upgrades.

The installer also writes `docs/ai/install-manifest.txt`, recording the toolkit commit, the `starter`
tree, and the ownership, Git blob OID, and mode of each path it observed. **Commit it.** It is the
baseline that lets an upgrade tell untouched kit content from a file you edited; nothing can
reconstruct it from the installed files afterwards. Paths the installer skipped are recorded as
`unmanaged` — yours, never overwritten. Do not edit it by hand, and do not move it under
`docs/ai/state/`, which `gitignore-additions.txt` ignores. If you installed from a release archive
instead, there is no manifest, and upgrades stay manual.

New manifests use v3 and record whether each hash is raw or ignores CRLF differences.
Released v2 manifests are upgraded automatically. Unreleased previews that recorded
normalized hashes under the v2 marker need a pre-preview manifest or manual review
of each entry's hash scheme before upgrading; that distinction cannot be inferred.

If the installer warns that Git ignores installed paths, `git add -A` will skip them and teammates
will not get them. A personal `.claude/` rule in a global ignore file is the usual cause. Stage each
listed path with `git add -f -- <path>`; forcing the whole directory also stages anything else
ignored in it, such as personal settings. Once tracked, those paths upgrade like any other, but
naming one in `git add` still prints the ignore warning and exits 1 even though it staged the
file, so `git add ... && git commit` stops there. `git add -u` or `git commit -a` does not.

**To pick up a newer toolkit, run the upgrade — a plain re-run refuses once a manifest exists**
(it would restore paths you deliberately deleted). Update your toolkit checkout first: `git pull`,
or on a checkout made at a tag, `git fetch --tags` and check out the newer tag (or
`git checkout main && git pull`).

```bash
path/to/ai-toolkit/tools/install-overlay.sh --upgrade your-project
```

Add `--dry-run` to see the plan without changing anything. The upgrade updates files you never
touched, deletes files the kit dropped (only if you never touched them), and installs new kit
files. Anything you edited, deleted, or created yourself is preserved; where the kit has a newer
version of a file you edited, it is offered beside it as `<path>.kit-new` to merge and delete.
Each version is offered once: deleting the sidecar dismisses it until the kit changes that file
again.
Commit or stash changes to installed files first — the upgrade refuses to run over uncommitted
changes to the paths it manages, so that afterwards `git status` shows exactly what it did.
After merging a `.kit-new` for `docs/ai/PROJECT-CONTEXT.md`, rerun
`path/to/ai-toolkit/tools/generate-context.sh` from your project root if you use generated adapters.

The upgrade prints one line for each path it changed or that differs from the kit; other paths
are silent. A `note:` line gives the specifics for a path. Line endings do not count as an edit,
so a teammate on Windows, where Git checks files out with CRLF, can upgrade an install made on
macOS or Linux, and the reverse.

| Line | What happened | What to do |
|---|---|---|
| `UPDATED` | You never touched it and the kit changed it, so it was replaced. | Review and commit. |
| `ADDED` | The kit ships a new file, and it was installed. | Review and commit. If a `note:` says Git ignores it, stage it with `git add -f`. |
| `REMOVED` | The kit dropped a file you never touched, so it was deleted. | Review and commit. |
| `ALIGNED` | Your file already equals the kit's new version. | Commit the manifest. |
| `LOCAL` | Your version stands, and the kit has nothing newer to offer. | Nothing. |
| `DELETED` | You deleted it, and it stays deleted. | Nothing. |
| `CONFLICT` | You edited it and the kit changed it. Yours is kept, with the kit's version beside it as `<path>.kit-new`. | Merge what you want, delete the sidecar, commit. |
| `TEMPLATE` | Same as `CONFLICT`, for a file you are expected to fill in: `docs/ai/PROJECT-CONTEXT.md`, `docs/ai/ai-kit.yaml`, or `.github/copilot-instructions.md`. A generated `.github/copilot-instructions.md` gets no sidecar. | Merge what you want, delete the sidecar, commit. For a generated file, rerun `path/to/ai-toolkit/tools/generate-context.sh` instead. |
| `COLLISION` | The kit now ships a path you already have, or cannot install one because of a file of yours. Yours is kept and stays yours, and a differing kit version is offered as `<path>.kit-new`. | Merge what you want from any sidecar, delete it, commit. |
| `ORPHANED` | The kit dropped a file you edited. Yours is kept and is now yours. | Move what you still need (Step 4 says where for a prompt file), then delete it, or keep it. |

Exit status `9` is not a failure: the upgrade was applied, but at least one path printed above
needs your decision before you commit: one of the last four lines in the table, a sidecar that
could not be written or is still on disk, a new file Git ignores, or a preserved recovery path. `0` means nothing needs
you; any other nonzero status means the upgrade was refused or rolled back. In a script, accept 9
explicitly: `... --upgrade your-project || [ $? -eq 9 ]`.

If a sidecar could not be written because something already sits at `<path>.kit-new`, move that
file away and rerun the upgrade to get the kit's version. Merging by hand from the kit's
`starter/` works too, but the next upgrade then offers that same version once more; delete that
sidecar and commit the manifest.

To undo an upgrade before committing it, `git restore` the paths it changed (the manifest
included), delete the sidecars and any `ADDED` files, and the next run plans the same changes again.

The other statuses help diagnose a refusal. Treat every status except `0` and `9` as a failure;
the specific number may be refined in a minor release, and a failed system command can exit with
its own status.

| Status | Refused because |
|---|---|
| `2` | The arguments are not `<project>`, `--local <project>`, `--upgrade <project>`, or `--upgrade --dry-run <project>`. |
| `3` | The target is not the root of a Git repository. |
| `4` | The toolkit is not usable as a source: not the root of a Git checkout with a commit and a tracked `starter/`, or the POSIX `link` utility is missing. |
| `5` | A destination directory is a symlink, or exists spelled differently from the kit's (`Docs/` for `docs/`). |
| `6` | The manifest or the project is not in a state the run can trust: no manifest for `--upgrade`, a manifest already there for a plain install, a manifest this installer did not write (v1 included), one from another Git object format or malformed, uncommitted changes to managed paths, another run holding the lock, or a local install removing exclusions shared with other worktrees. |
| `7` | The kit's `starter/` holds something the installer cannot record exactly, such as a symlink, an unmerged path, or a name with a tab or line break. |
| `8` | A file in the project or the kit changed while the run was writing; it rolled back what it had written. |

Commit the result, including `docs/ai/install-manifest.txt`, before the next upgrade; it refuses
to run while that file has uncommitted changes.

### Installing without committing kit files

If the overlay is for you alone and no kit file should reach the project's history, install
with `--local`:

```bash
path/to/ai-toolkit/tools/install-overlay.sh --local your-project
```

It installs the same files and the same manifest, then lists every path it installed in a
marked block of the project's `.git/info/exclude` (the shared one, in a linked worktree), so
`git status` stays clean and nothing needs committing. Each pattern names one file, so your own
files in `docs/`, `tools/`, or `.claude/` stay visible. It skips the commit guard,
`.githooks/pre-commit`, because a project whose `core.hooksPath` is already `.githooks` would
start running it at once; to use it, copy it from the toolkit's `starter/.githooks/` into your
hooks directory. Append `gitignore-additions.txt` below the block if you want its rules too.

The installer checks that Git actually ignores the installed paths and manifest. A
`.gitignore` negation can override `info/exclude`; if any path remains visible, the install
is applied but exits `9` and names the exposed paths. Adjust those rules before staging files.
Real upgrades check their installed paths and new sidecars too.

Upgrade the same way as any install, with `--upgrade` and no `--local`: the block marks the
install as local. The upgrade then does not ask for anything to be committed, rewrites the block
to match what it installed, and keeps `.kit-new` sidecars out of `git status`. Because Git
does not see the kit files, it cannot show you what the upgrade changed; the plan lines are the
record. An edited file is still never overwritten. Leave the block alone: deleting it makes the
next upgrade treat the install as committed and refuse. Adapters written by
`generate-context.sh` (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`) are not in the block; add them
below it if you generate them.

If the kit drops a file you edited, its existing exclusion stays while the orphaned file
remains on disk, including on later upgrades. Existing adopter files the installer skipped
keep their original visibility.

An upgrade retains the old exclusions until its manifest is published, so a rollback
also keeps restored files private. Obsolete patterns are pruned after a successful upgrade.

With multiple registered worktrees, install and upgrade (including `--dry-run`) refuse with
exit `6` if the new block would remove an existing pattern. Another worktree may still need
it. Review the shared block across all worktrees, remove only patterns none still needs,
then rerun. Adding patterns and installing the same inventory remain supported.

Real local installs and upgrades hold a shared exclude lock across worktrees. A competing
run refuses with exit `6`; rerun when the other finishes. If a killed run leaves the lock
named in the error, remove it only after confirming no local install or upgrade is running.

## Step 2: Fill in your project context

Open `docs/ai/PROJECT-CONTEXT.md` and fill in the project-specific sections (name, stack, architecture, off-limits paths, etc.). Every AI tool that reads this file will use it as grounding context.

Answer section 7, Data sensitivity, even if the answer is that the project holds no such data.
Section 7 also names the AI policy that applies to the project: link it, or say none applies.
The shipped section 7 holds the line `Sensitivity status: unreviewed`. The configured
`sensitive_paths` and `review_escalators` apply immediately. The renderer can derive `APPROVE`
on these defaults when the record has no blocking findings or unresolved required checks. An
escalation trigger still needs a person, but the renderer cannot see changed paths, so its
exit status does not enforce that.
Unfilled template sections are disclosed; they block only when their answers are needed to
evaluate a concrete concern or complete a required check. The report carries a notice that
data sensitivity is unreviewed and does not establish that sensitive data is absent.
Every workflow is instructed to open its answer with a `Context gaps:` line saying so.
Check that line and the record: model compliance varies. To clear the notice,
write your answer in section 7 and delete the status line and the `Fill in:` prompt. A section
that still holds the status line is unreviewed, whatever else it says, and does not count as an
answer. `/ai-commit-msg` prints the `Context gaps:` line above the message; leave it out of the commit.

The shipped `docs/ai/ai-kit.yaml` has active entries that route reviews: a diff touching a path
in `sensitive_paths` escalates to a deep review, and a diff under an auth, crypto, or migrations
directory listed in `review_escalators` needs a person. Commented suggestions inside each list
cover data folders, data formats, and CI and infrastructure files; switch on the ones that fit
the project.

If you only use GitHub Copilot and do not need multi-tool context, you may edit
`.github/copilot-instructions.md` directly instead and skip `PROJECT-CONTEXT.md`.
Answer its `## Data sensitivity` section and keep that heading: the report renderer reads it.
Its template also holds `Sensitivity status: unreviewed`; until one of the two files answers,
reports carry the unreviewed notice while `sensitive_paths` is not empty, and block while it
is empty. An answer in either file clears it, once that file no longer holds the status line.

VS Code applies `.github/copilot-instructions.md` to Copilot Chat only while the setting
`github.copilot.chat.codeGeneration.useInstructionFiles` is enabled (it is by default).
To confirm VS Code found the file, run **Chat: Open Customizations** from the Command Palette;
it should be listed. To confirm Copilot uses it, ask about something stated only in that file.
As of VS Code 1.144, responses no longer show a **References** list to check. If the answer
ignores the file, check that setting first. If the setting does not appear in Settings at all,
Copilot is disabled in your VS Code profile: open the Extensions view, search
`@builtin copilot`, and enable **GitHub Copilot**.

For a multi-tool project, run the context adapter generator from the project root:

```bash
cd your-project
path/to/ai-toolkit/tools/generate-context.sh
```

It updates `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and
`.github/copilot-instructions.md`. Previously generated adapters are disposable and may be
replaced even if edited directly; an unchanged starter Copilot template from any kit release may
also be replaced, whatever its line endings.
Any other existing destination or symlink makes the script exit before changing anything;
merge or remove that file deliberately, then rerun. Every generated adapter is built from
`docs/ai/PROJECT-CONTEXT.md`, so merging a hand-written `AGENTS.md` or `CLAUDE.md` means moving
its project rules into `PROJECT-CONTEXT.md` and then deleting it.

## Step 3: Enable the commit guard

**If your project already uses husky, pre-commit, or any other hook manager, stop.** Setting
`core.hooksPath` makes Git ignore every hook in `.git/hooks`, where the pre-commit framework
installs its hook, and husky owns `core.hooksPath` itself. Either way their checks stop
silently and `git status` looks fine. Check both places first (the installer already did, and
warned in place of its `Next:` line if it found a hook):

```bash
git config --get core.hooksPath
ls "$(git rev-parse --git-path hooks)" | grep -v '\.sample$'
```

If neither prints anything, register the bundled hook directory and extend your `.gitignore`:

```bash
git config core.hooksPath .githooks
cat gitignore-additions.txt >> .gitignore
```

If either prints anything, a hook is already installed. Leave `core.hooksPath` alone, append
`gitignore-additions.txt` as above, and call the kit's guard from your existing hook instead:

```bash
# inside your existing pre-commit hook
.githooks/pre-commit || exit 1
```

A hook generated by the pre-commit framework (its second line is
`# File generated by pre-commit`) is rewritten by `pre-commit install`, so add the guard to
`.pre-commit-config.yaml` instead, under `repos:`:

```yaml
  - repo: local
    hooks:
      - id: ai-toolkit-secret-scan
        name: ai-toolkit staged-secret scan
        entry: .githooks/pre-commit
        language: script
        pass_filenames: false
        always_run: true
        stages: [pre-commit]
```

Or skip the commit guard and rely on server-side push protection (see the limitation note below).

Appending can override exceptions already in your `.gitignore`, because the later line wins: the
kit's `.env.*` ignores a file that your earlier `!.env.defaults` had un-ignored. If your
`.gitignore` has `!` lines, check each file they cover:

```bash
git check-ignore --no-index -v .env.defaults
```

The output names the rule that decides. If that rule does not start with `!`, the file is now
ignored: move its `!` line below the kit's block.

### Verify it works

Stage a fake secret and confirm the commit is blocked. Build it from separate fragments so
the setup guide itself can be committed with the guard enabled:

```bash
printf 'API_KEY=%s%s\n' 'sk-fake' '0000000000000000000000' > /tmp/fake_secret.txt
cp /tmp/fake_secret.txt .
git add fake_secret.txt
git commit -m "test guard"   # should be blocked by the pre-commit hook
git restore --staged fake_secret.txt && rm fake_secret.txt
```

You should see the pre-commit hook fire and refuse the commit. If the commit succeeds instead,
the guard did not run: undo the test commit with `git reset HEAD~1` (the last line has already
deleted the file), then recheck the hook setup above.

### Important limitation

The hook is **local-only** and **bypassable** (`git commit --no-verify`, or `SKIP_SECRET_SCAN=1 git commit` for one commit it flags by mistake). To enforce secret scanning across all contributors and pushes, turn on server-side push protection in your repository host settings (GitHub: Settings > Code security > Push protection).

It scans only the lines a commit adds, and it does not scan:

- what a file already held: a key committed before the guard was enabled stays where it is;
- lockfiles, by name (`*.lock`, `package-lock.json`, `pnpm-lock.yaml`);
- binary content, which is a file with a NUL byte in its first 8000 bytes, the same test Git
  uses. That covers images and archives, but also text with a stray NUL near the top, and
  text saved as UTF-16 without a byte-order mark. UTF-16 that starts with the mark is
  scanned: that is what Windows PowerShell 5.1 writes with `>` and `Out-File`. Marking a
  text file `binary` or `-diff` in `.gitattributes` does not hide it: its content decides;
- the content of a file stored with Git LFS, only the pointer Git commits in its place.

## Step 4: Use the workflow commands

The overlay ships callable workflows:

- Claude Code: type `/ai-debug`, `/ai-review`, `/ai-plan-feature`, `/ai-build`, `/ai-frontend`, `/ai-audit-platform`, `/ai-close-merged-work`, or `/ai-commit-msg` (test/refactor/explain helpers remain available).
- OpenAI Codex: mention the matching `$ai-*` skill or select it from `/skills`.
- GitHub Copilot Chat in VS Code: type `/` and select the matching `/ai-*` skill. Copilot and
  Local harness sessions both read the overlay's `.agents/skills/<ai-name>/SKILL.md` files;
  `.claude/skills/` is also a supported location, and a skill found in both is listed once.
  Slash commands need VS Code 1.125.0 or later. Versions from 1.109.3 to 1.124.2 also run
  them, but list each command twice in the `/` menu, because they do not merge a skill
  found in both folders; either entry runs the same skill. If the skills are
  missing from the menu, confirm the files exist in the open project and `chat.useAgentSkills`
  is enabled.

The overlay ships no prompt files. In a **Local harness session**, VS Code lists a prompt file
and a skill with the same name as two entries, so kit versions that also shipped
`.github/prompts/` showed every `/ai-*` command twice there. `--upgrade` deletes those prompt
files unless you edited them; an edited one is kept, and its command stays listed twice until
you delete it. On a manual install, delete `.github/prompts/ai-*.prompt.md` yourself.

Before deleting an edited prompt file, move its project rules to `docs/ai/PROJECT-CONTEXT.md`
(Conventions), which every workflow loads first. The files under `.claude/skills/` and
`.agents/skills/` are generated pointers to the workflow source and are the wrong place for
project rules: an edit there becomes a `CONFLICT` each time the kit changes that file.

These routes follow the November 2026 VS Code documentation for
[agent skills](https://code.visualstudio.com/docs/agent-customization/agent-skills),
[prompt files](https://code.visualstudio.com/docs/agent-customization/prompt-files), and
[AI settings](https://code.visualstudio.com/docs/agents/reference/ai-settings). The minimum
slash-command version, 1.125.0, is the oldest version run by hand that lists each command once.

Each runs the matching workflow in `docs/ai/`.

### Adding your own workflow

Create `.claude/skills/<your-slug>/SKILL.md`:

````markdown
---
name: ai-your-slug
description: One line describing when to use it.
argument-hint: "<inputs>"
---
Read `docs/ai/task-packs/core/your-pack.md` from the project root and follow it.
First load docs/ai/PROJECT-CONTEXT.md, docs/ai/ai-kit.yaml, and docs/ai/safety-rules.md.
Inputs: $ARGUMENTS
````

Use the `ai-` prefix to avoid collisions with built-in commands.

For Codex and Copilot, put the same `SKILL.md` content under `.agents/skills/<your-slug>/`,
without the `argument-hint` and `Inputs: $ARGUMENTS` lines: those tools do not substitute
`$ARGUMENTS`, and the text you type after the skill name reaches them as part of your message.
Do not also add a `.github/prompts/<your-slug>.prompt.md`: VS Code's Local harness would list
it beside the skill.

## Optional: report records

`/ai-plan-feature` includes a **report record** with every plan. `/ai-review` and
`/ai-debug` can also produce one. Records use the plain-text grammar in
`docs/ai/report-format.md` and print in chat by default. Ask explicitly to save one.

Saved records live in `docs/ai/state/reports/`, already covered by the `docs/ai/state/`
line in `gitignore-additions.txt`. Records may quote source, so they stay out of git by
default. If your team needs audit evidence, publish a reviewed, excerpt-free summary to
your approved records system instead.

Records use a `.txt` extension deliberately: a `.md` file is a second rendering surface,
and a generic markdown viewer will render embedded HTML that the trusted renderer escapes.

To render a record as an HTML view (optional, stdlib Python 3.11+, no install):

```bash
python3 tools/render_report.py docs/ai/state/reports/2026-07-26-ai-review.txt --root .
```

On Windows, run it under WSL or in a dev container. Native Windows Python cannot open a file
without following symlinks, so there the renderer cannot read section 7 or embed screenshots,
every verdict stays blocked, and its output says so.

The renderer derives the verdict from the findings and from any declared missing context,
and shows a banner whenever that differs from the assistant's stated verdict. It also reads
`docs/ai/PROJECT-CONTEXT.md` section 7 and `.github/copilot-instructions.md`. An answer in either
lets the verdict stand, but a section that still holds the status line is unreviewed, whatever
else it says, and does not count as an answer; while the shipped `Sensitivity status: unreviewed`
line stands and `sensitive_paths` lists at least one glob, the verdict also stands but the page
and stderr carry a notice that data sensitivity is unreviewed. Anything else blocks the verdict,
as missing context does. It derives **no** escalation triggers — it cannot see which files the
run touched, so it makes no claim about what did or did not fire. Apply the pack's escalation triggers yourself.

Use `--validate` to check a record without writing anything. The HTML goes beside the record
with an `.html` extension unless `--output PATH` names another file. The renderer refuses to
write through a symlink, over the record itself, or over a file it did not generate.

Exit codes, whether run as `--validate` or a normal render, so either can gate CI:
`0` the derived verdict is `APPROVE`, `1` the derived verdict blocks
(`NEEDS_HUMAN_REVIEW`, `REQUEST_CHANGES`, or `CRITICAL_FINDINGS_PRESENT`; a normal render
still writes the HTML), `2` the record or tool failed (malformed record, unreadable
manifest, unsafe output path, write error, wrong arguments, or Python older than 3.11).
An unexpected error exits 1 with a Python traceback on stderr, so treat only `0` as approved.

To list every saved record on one page:

```bash
python3 tools/render_report.py --index --root .
```

This rescans `docs/ai/state/reports/*.txt` on every run and rewrites
`docs/ai/state/reports-index.html`; there is no cache to go stale. Each row shows the file
name, the workflow, the verdict re-derived exactly as `--validate` would, and marks that
explain it, such as `1 High` or `1 blocking unknown`. Titles, locations and excerpts are
left out. A file that is a symlink, is not a regular file, matches `sensitive_paths` or
does not parse is listed as `NOT DERIVED`, its reason is printed on stderr, and the run exits
`2`. Otherwise it exits `0`, whatever the verdicts are: the index lists records, and each
record's own `--validate` is what gates CI.

## Optional: pull request template

The overlay ships an example pull request template, `docs/ai/pr-template.md`, with a
plain-language summary, the change, validation, and a manual testing checklist. GitHub never
reads it there, so installing or upgrading the kit leaves your pull requests as they were.
A repository's own template, or one your organization sets as a default, keeps working.

Agents drafting a pull request description follow rule AGT-08 in `docs/ai/standards.md`: they
use your repository's own template when it has one, and the kit's example otherwise. Every
generated adapter, and the shipped `.github/copilot-instructions.md`, points to
`docs/ai/safety-rules.md`, which links the standards.

To make the example what people see on GitHub, pick one of these. GitHub uses a template only
once it is on the default branch.

1. **Make it the default.** With no template yet, copy it to
   `.github/pull_request_template.md` and delete its opening comment.
2. **Merge it into yours.** With a template already, copy the sections you want into it.
   Agents keep using yours, so its sections are the ones they fill.
3. **Keep yours and add the kit's as a second choice.** Copy the example to
   `.github/PULL_REQUEST_TEMPLATE/ai-toolkit.md` and leave your
   `.github/pull_request_template.md` where it is. New pull requests still open with yours,
   and agents use yours unless asked for the kit's.
   To start one from the kit's, add `template=ai-toolkit.md` to the compare URL, as in
   `https://github.com/OWNER/REPO/compare/main...BRANCH?expand=1&template=ai-toolkit.md`.
