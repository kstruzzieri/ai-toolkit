# Overlay Setup Guide

Three steps to install the AI toolkit overlay into an existing project.

## Step 1: Copy the overlay into your project root

Copy the **contents** of `starter/` into your project root (not the `starter/` directory itself):

```bash
cp -Rn path/to/ai-kit/starter/. your-project/
```

The `-n` flag prevents clobbering any files you already have. Alternatively, download a release zip and extract it at your project root — that is the recommended path for new projects that do not have this repo checked out.

## Step 2: Fill in your project context

Open `docs/ai/PROJECT-CONTEXT.md` and fill in the project-specific sections (name, stack, architecture, off-limits paths, etc.). Every AI tool that reads this file will use it as grounding context.

If you only use GitHub Copilot and do not need multi-tool context, you may edit `.github/copilot-instructions.md` directly instead and skip `PROJECT-CONTEXT.md`.

## Step 3: Enable the commit guard

Register the bundled hook directory and extend your `.gitignore`:

```bash
git config core.hooksPath .githooks
cat gitignore-additions.txt >> .gitignore
```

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

- Claude Code: type `/ai-debug` (or `/ai-write-tests`, `/ai-refactor`, `/ai-explain`, `/ai-commit-msg`, `/ai-review`).
- OpenAI Codex: mention `$ai-debug` or select the skill from `/skills`.
- GitHub Copilot Chat: type `/ai-debug`; the names are available as prompt files.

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
