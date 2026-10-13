# Overlay Setup Guide

Four steps to install the AI toolkit overlay into an existing project.

## Step 1: Copy the overlay into your project root

From a Git checkout of this toolkit, run the installer:

```bash
path/to/ai-toolkit/tools/install-overlay.sh your-project
```

It copies only tracked files, preserves executable bits, and reports existing files instead of
overwriting them. Alternatively, download a release zip and extract the **contents** of `starter/`
at your project root — that is the recommended path for new projects that do not have this repo
checked out.

**Re-running the installer later does not update existing paths.** It copies every tracked overlay
path whose destination is absent — including one you deliberately deleted — and leaves every present
path untouched. To pick up changes safely, compare the newer `starter/` tree with your installed copy
and merge by hand.

The installer also writes `docs/ai/install-manifest.txt`, recording the toolkit commit, the `starter`
tree, and the Git blob OID and mode of each file it installed. **Commit it.** It is the baseline that
lets a future upgrade tell untouched kit content from a file you edited; nothing can reconstruct it
from the installed files afterwards. Paths the installer skipped are deliberately absent from it —
those are yours. Do not edit it by hand, and do not move it under `docs/ai/state/`, which
`gitignore-additions.txt` ignores. If you installed from a release archive instead, there is no
manifest and no installer run to write one.

## Step 2: Fill in your project context

Open `docs/ai/PROJECT-CONTEXT.md` and fill in the project-specific sections (name, stack, architecture, off-limits paths, etc.). Every AI tool that reads this file will use it as grounding context.

If you only use GitHub Copilot and do not need multi-tool context, you may edit `.github/copilot-instructions.md` directly instead and skip `PROJECT-CONTEXT.md`.

VS Code applies `.github/copilot-instructions.md` to Copilot Chat only while the setting
`github.copilot.chat.codeGeneration.useInstructionFiles` is enabled (it is by default).
To confirm it is being read, expand the **References** list on any Copilot Chat response —
the file should appear there. If it does not, check that setting first.

For a multi-tool project, run the context adapter generator from the project root:

```bash
cd your-project
path/to/ai-toolkit/tools/generate-context.sh
```

It updates `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, and
`.github/copilot-instructions.md`. Previously generated adapters are disposable and may be
replaced even if edited directly; the unchanged starter Copilot template may also be replaced.
Any other existing destination or symlink makes the script exit before changing anything;
merge or remove that file deliberately, then rerun.

## Step 3: Enable the commit guard

Register the bundled hook directory and extend your `.gitignore`:

```bash
git config core.hooksPath .githooks
cat gitignore-additions.txt >> .gitignore
```

**If your project already uses husky, pre-commit, or any other hook manager, stop.** Those tools work by owning `core.hooksPath` too, so setting it here disables them silently — `git status` looks fine and their checks simply stop running. Check first:

```bash
git config --get core.hooksPath
```

If that prints anything, either call the kit's guard from your existing hook instead of taking over the path:

```bash
# inside your existing pre-commit hook
.githooks/pre-commit || exit 1
```

or skip the commit guard and rely on server-side push protection (see the limitation note below).

### Verify it works

Stage a fake secret and confirm the commit is blocked:

```bash
echo "API_KEY=sk-fake1234" >> /tmp/fake_secret.txt
cp /tmp/fake_secret.txt .
git add fake_secret.txt
git commit -m "test guard"   # should be blocked by the pre-commit hook
git restore --staged fake_secret.txt && rm fake_secret.txt
```

You should see the pre-commit hook fire and refuse the commit.

### Important limitation

The hook is **local-only** and **bypassable** (`git commit --no-verify`). To enforce secret scanning across all contributors and pushes, turn on server-side push protection in your repository host settings (GitHub: Settings > Code security > Push protection).

## Step 4: Use the workflow commands

The overlay ships callable workflows:

- Claude Code: type `/ai-debug`, `/ai-review`, `/ai-plan-feature`, `/ai-frontend`, `/ai-audit-platform`, or `/ai-close-merged-work` (test/refactor/explain helpers remain available).
- OpenAI Codex: mention the matching `$ai-*` skill or select it from `/skills`.
- GitHub Copilot Chat: type the matching `/ai-*` name; each workflow is available as a prompt
  file. Prompt files are governed by the VS Code setting `chat.promptFiles` (enabled by
  default); if no `/ai-*` entries appear after typing `/` in the chat input, check that
  setting, then confirm the files exist under `.github/prompts/`.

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

For Codex, put the same `SKILL.md` content under `.agents/skills/<your-slug>/`.
For Copilot, create `.github/prompts/<your-slug>.prompt.md` with the same pointer
body and Copilot frontmatter (`name`, `agent`, `description`, `argument-hint`).

## Optional: report records

`/ai-review` can end by producing a **report record** — a durable plain-text summary of
that run, in the grammar at `docs/ai/report-format.md`. Records are printed in chat by
default; ask explicitly to save one.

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

The renderer derives the verdict from the findings and from any declared missing context,
and shows a banner whenever that differs from the assistant's stated verdict. It derives
**no** escalation triggers — it cannot see which files the run touched, so it makes no
claim about what did or did not fire. Apply the pack's escalation triggers yourself.

Use `--validate` to check a record without writing anything.

Exit codes, whether run as `--validate` or a normal render, so either can gate CI:
`0` the derived verdict is `APPROVE`, `1` the derived verdict blocks
(`NEEDS_HUMAN_REVIEW`, `REQUEST_CHANGES`, or `CRITICAL_FINDINGS_PRESENT`; a normal render
still writes the HTML), `2` the record or tool failed (malformed record, unreadable
manifest, unsafe output path, or write error).
