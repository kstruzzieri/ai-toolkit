# PROJECT-CONTEXT.md

<!-- This is the context contract for the ai-toolkit repository itself -- the
     same contract the kit ships to adopters in starter/docs/ai/, filled in for
     this project.

     Note what is deliberately absent: generated root adapters. CLAUDE.md,
     AGENTS.md, and .github/copilot-instructions.md are hand-written pointers;
     GEMINI.md is absent, and tools/generate-context.sh is NOT run here. starter/
     IS the overlay; installing it at the root would duplicate 22 generated
     artifacts, every task pack, and the review docs, creating a second copy that
     drifts from the shipped one. This file is the durable home for facts about
     working in this repo -- not a demo of the adapter step. -->

---

## 1. Project overview

An LLM-agnostic, security-first AI toolkit. It ships an overlay that a team
copies into an existing project so that AI assistance there is grounded in
project context, bounded by safety rules, and reviewable.

Two audiences, and confusing them is the most common mistake:

- **Adopters** copy `starter/` into their project root. They receive every
  workflow artifact prebuilt and never run the Python invocation generator or
  install Python dependencies. Multi-tool teams may run the Bash context
  adapter generator from their project root.
- **Maintainers** work in this repository, where the generators, tests, and kit
  guides live.

The kit is deliberately **harness-agnostic**. Claude Code, OpenAI Codex, and
GitHub Copilot are peers; no harness is primary, and Copilot may well have the
most users. Adopter output must never vary by which harness a maintainer
happens to use.

---

## 2. Architecture

- `starter/` — the overlay adopters copy. Contains the `docs/ai/` contract
  (PROJECT-CONTEXT, ai-kit.yaml, safety-rules, task-packs, review), the
  `.githooks/pre-commit` staged-secret scanner, the stdlib-only report renderer
  in `starter/tools/`, and prebuilt invocation artifacts for all three harnesses
  (`.claude/skills/` for Claude Code, `.agents/skills/` for Codex and Copilot).
- `docs/` — kit guides: ARCHITECTURE, DECISIONS, SAFETY, AI-POLICY, PITFALLS,
  CONTEXT-IS-KING.
- `tools/` — checkout-side utilities. `install-overlay.sh` installs the overlay,
  records the baseline in the adopter's `docs/ai/install-manifest.txt`, and
  upgrades a recorded install in place (`--upgrade`, `--dry-run` to preview;
  `--local` installs without committing anything to the target);
  `generate-context.sh` builds adapters in an adopter project;
  `generate_invocations.py` is the maintainer-only compiler for
  `starter/docs/ai/invocations.yaml`. `build-cheatsheet.sh` is also here.
- `tests/scripts/` — the self-test suite.
- `fixtures/demo/` — golden fixtures shaped like real adopter code, not like kit
  code, so demos are representative.
- `archive/` — a quarantined provider-bound legacy review system, kept intact.

Three layers build on each other: context adapters make a harness *aware* of the
project, the invocation layer makes workflows *callable*, and the report layer
makes a run's outcome *durable* with the gate derived rather than asserted. See
`docs/ARCHITECTURE.md`.

---

## 3. Build / run commands

```
uv sync
uv run --frozen <command>
```

Always `--frozen`. No environment variables or secrets are required to build,
test, or run anything in this repo.

`uv` itself is pinned in `pyproject.toml` (`required-version = ">=0.10.4,<0.11"`)
so the toolkit cannot emit a lockfile schema newer than the version baked into
the CI image. Bumping it means updating every pin site together; the comment at
that pin is the authoritative list, so the count is not repeated here.

---

## 4. Test flow

```
uv run --frozen pytest tests/ -q
uv run --frozen ruff check .
uv run --frozen python tools/generate_invocations.py --check
```

Green means zero failures, ruff clean, and no artifact drift.
The drift check also runs inside the suite, so a registry edit committed without
regenerating fails the build rather than reaching an adopter.

`testpaths = ["tests"]`, so `fixtures/` is never collected — its files are
deliberately shaped like an adopter's code, including a `unittest.TestCase` that
the debug demo needs.

---

## 5. Conventions

- **No emojis anywhere.** Not in code, docs, commit messages, PR bodies, or
  trailers.
- **Path-specific `git add` only.** Never `git add -A` or `git add .` —
  `.scratch/` and `drafts/` must never be committed, and a blanket add is the
  way they get in.
- Removing a `.gitkeep` must be **staged**: `git rm`, not a plain `rm`.
- **Branches are `<type>/<short-topic>`**, in kebab case: `fix/stale-revision-ids`,
  `feat/design-handoff`. Never a harness name (`claude`, `codex`) or a generated
  name. A harness that starts on one renames it with `git branch -m` before the
  first push: renaming on GitHub later closes any open pull request from it.
- **Harness parity.** A workflow added for one harness is added for all three,
  in the same change.
- Generated artifacts are committed. Regenerate and commit them; never hand-edit
  a file carrying an `AUTO-GENERATED` marker.
- Decisions that would read as oversights go in `docs/DECISIONS.md`, with the
  concrete failure each one prevents.
- **Compatibility is pinned.** A change that removes or loosens a test in
  `tests/scripts/test_compatibility.py`, or one its docstring names, is breaking:
  follow "Breaking changes" in `README.md`. Adding to a frozen list is not.
- **Only files the repo needs in order to work.** One-off records, such as dated
  check or trial write-ups and plans, stay out of the repo. A live run's results
  go in the issue or pull request it settles.
- **No organization, client, or private project names.** The kit is agnostic. This
  covers tracked files, commit messages, and issue and pull request text, because
  a diff that removes a name still shows it.
- **Pull request bodies follow `.github/pull_request_template.md`.** An assistant
  drafting one fills every section, or replaces a section's body with one line saying
  why it is left out. `gh pr create --body` skips the template, so apply it yourself.
  That template is the kit's own; adopters get the inactive example in
  `starter/docs/ai/pr-template.md` and rule AGT-08 in `starter/docs/ai/standards.md`.
- **Never bypass the `main` ruleset.** No `gh pr merge --admin`, no merging a
  pull request whose required checks are red or still running. The bypass is
  the maintainer's alone; see `docs/DECISIONS.md` (Merging to Main).

---

## 6. Code standards

- **ruff**, configured in `pyproject.toml` under `[tool.ruff]`: line length 100,
  target `py312`. `archive/` is excluded wholesale. Rule families and the reasons
  for the omitted ones are documented inline at `[tool.ruff.lint]`.
- Fixtures are linted, not excluded, but carry targeted per-file ignores so they
  can stay shaped like real adopter code.
- **`starter/tools/render_report.py` must stay stdlib-only.** It ships standalone
  into adopter projects that install nothing. It also carries a `UP036` per-file
  ignore because a copied-out file may run under an older Python than this
  repo's own floor, which makes its version guard live code rather than dead.
- Python floor for this repo: 3.12.

---

## 7. Data sensitivity

No regulated, client-owned, or confidential data lives in this repository.

One deliberate exception: **`fixtures/demo/leaky.env.sample` contains fake AWS
and GitHub credentials, committed on purpose** so the pre-commit secret scanner
has something real to block during a demo. The `.sample` suffix keeps it clear
of this repo's own `*.env` ignore rule. Do not "clean it up" and do not treat it
as a leak.

This repo has no `docs/ai/ai-kit.yaml` of its own; the `sensitive_paths` contract
is a template that ships to adopters in `starter/docs/ai/`.

---

## 8. Gotchas / footguns

- **A global gitignore for `.claude/` silently breaks the overlay.** A personal
  `excludesFile` containing `.claude/` also matches `starter/.claude/`. Already
  tracked skills keep working, so nothing looks wrong and `git status` reads
  clean — only *new* skills silently fail to add, and which harness breaks
  depends on whose machine ran the commit. The repo `.gitignore` now negates all
  three overlay directories; the full explanation is in that file's
  overlay-protection block.
- **Committed compiler output can go stale.** Editing
  `starter/docs/ai/invocations.yaml` without rerunning the generator ships a
  stale skill. `--check` catches it; idempotency tests do not, because they
  establish `emit(emit(x)) == emit(x)`, not `committed == emit(registry)`.
- **`.scratch/` is gitignored and machine-local.** Anything in there that
  explains a decision belongs in `docs/DECISIONS.md` instead.
- **`.remember/remember.md` is a one-shot briefing.** The remember plugin's
  session-start hook clears it immediately after injecting it, on *every* session
  start including abandoned ones. It is fine for "what the next session needs"
  and wrong for anything durable. Consumption is not configurable.
- **`.scratch/STATUS.md` carries its own "updated" date — trust that, not memory.**
  It went stale once by nine days and was wrong about the repo having no remote,
  which is the failure mode to watch for: it is gitignored, so no review pass and
  no CI check ever sees it drift.
- **`tools/generate-context.sh` must not be run at this repo's root.** The script
  refuses outright: the root pointers are hand-written and the complete adopter
  contract (`safety-rules.md`, `ai-kit.yaml`, `task-packs/`, and `review/`) exists
  only under `starter/`. Run it only with an adopter project as the current
  directory.
- **This repo does not install its own overlay at root.** Root `CLAUDE.md`,
  `AGENTS.md`, and `.github/copilot-instructions.md` are hand-written pointers,
  not generated adapters; there is no root `GEMINI.md`, and
  `generate-context.sh` is not run here. See the note at the top of this file.
