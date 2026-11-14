#!/usr/bin/env python3
"""Generate per-harness invocation artifacts from docs/ai/invocations.yaml.

Maintainer-side compiler. Emits Claude skills (.claude/skills) and agent skills
(.agents/skills, read by Codex and Copilot) into starter/, each a thin pointer to
the source markdown, plus a pointer index in copilot-instructions.md. Idempotent
with manifest-based stale cleanup. Adopters never run this — they receive
prebuilt artifacts.

Run with --check to verify the committed artifacts still match the registry,
without writing anything. Exits non-zero on drift.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
STARTER = REPO_ROOT / "starter"
REGISTRY = STARTER / "docs" / "ai" / "invocations.yaml"
MARKER = "AUTO-GENERATED from docs/ai/invocations.yaml"
INDEX_BEGIN = "<!-- BEGIN GENERATED INVOCATION INDEX -->"
INDEX_END = "<!-- END GENERATED INVOCATION INDEX -->"

# Every surface this compiler owns. --check compares these, and only these,
# between the committed tree and a fresh regeneration. .github/prompts is no
# longer emitted (see docs/DECISIONS.md, Invocation Layer); it stays listed so a
# generated prompt file left there is deleted and reported as drift.
GENERATED_ROOTS = (
    Path(".claude") / "skills",
    Path(".agents") / "skills",
    Path(".github") / "prompts",
)
INDEX_TARGET = Path(".github") / "copilot-instructions.md"

# Emitted verbatim by every renderer so one repository gets the same fallback in
# every harness. The escape clause keeps workflows that route gaps elsewhere
# intact: a report record's Context section rejects any line but loaded:/missing:.
# The second paragraph's wording was settled by live runs; see docs/DECISIONS.md
# (Missing context and unknowns) before shortening it.
MISSING_CONTEXT_RULE = (
    "Where any is absent, use the nearest repository guidance (`AGENTS.md`, `CLAUDE.md`, "
    "`.github/copilot-instructions.md`, README, contributing docs) as the project context; "
    "an absent `docs/ai/` file is not a finding or a risk in itself. "
    "Without `ai-kit.yaml`, `sensitive_paths` and `review_escalators` are unknown; "
    "never assume none apply.\n"
    "\n"
    "Whether or not those files are present, open your answer with one `Context gaps:` line "
    "naming anything the workflow needs that no document supplies, and state each gap only "
    "there, unless the workflow source says where missing context goes. "
    "For a report record, that routing applies to the record only; "
    "the chat answer still opens with the line. "
    "The line sits above the workflow's own output format, which does not replace it; "
    "omit it only when nothing is missing. "
    "Every workflow needs the project's data sensitivity. "
    "A section still holding its `Fill in:` prompt supplies nothing, and "
    "`sensitive_paths: []` only says no globs are configured, so neither means \"none\". "
    "Unless `PROJECT-CONTEXT.md` section 7, or the guidance used in its place, itself names "
    "the sensitive data or says none exists, the line must say data sensitivity is unknown, "
    "never that none apply. "
    "The one exception is an unreviewed project: when section 7, or the guidance used in its "
    "place, holds the line `Sensitivity status: unreviewed`, neither of them answers data "
    "sensitivity, and `sensitive_paths` is not empty, the line carries, for data sensitivity, "
    "the entry `project data sensitivity unreviewed; kit safeguards apply` instead of unknown, "
    "and the workflow proceeds. "
    "Copy that entry verbatim, including its semicolon; do not paraphrase it. "
    "A section that still holds that status line is unreviewed, whatever else it says, and "
    "does not count as an answer. "
    "Never say or imply that no sensitive data exists in a project whose section 7, or the "
    "guidance used in its place, does not answer it. "
    "This includes claims about the reviewed function or diff: "
    "code inspection alone cannot classify runtime inputs. Describe observable operations instead. "
    "If either file, section 7 or the guidance used in its place, answers data sensitivity, "
    "add no data-sensitivity entry. "
    "A status line beside an empty `sensitive_paths` settles nothing: data sensitivity is "
    "unknown.\n"
    "\n"
    "Final response check: for the unreviewed state above, the first line of your final "
    "chat response must begin with this exact plain-text prefix:\n"
    "Context gaps: project data sensitivity unreviewed; kit safeguards apply\n"
    "Append other gaps after that prefix without changing it. Do not bold, capitalize or "
    "paraphrase it, and put no heading, preamble or report-save summary before it. "
    "Tool narration and intermediate messages do not satisfy this requirement. "
    "Keep this chat line outside the report record.\n"
)


def load_registry(path: Path) -> dict:
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict) or "workflows" not in data:
        raise ValueError(f"{path}: missing 'workflows'")
    return data


def validate(reg: dict, source_root: Path) -> None:
    reserved = reg.get("reserved_names", {})
    seen: set[str] = set()
    for wf in reg["workflows"]:
        for required in ("slug", "source", "harnesses", "description", "argument_hint"):
            if required not in wf:
                raise ValueError(f"workflow entry missing required key {required!r}: {wf!r}")
        slug = wf["slug"]
        if not slug.startswith("ai-"):
            raise ValueError(f"slug {slug!r} must start with 'ai-'")
        if slug in seen:
            raise ValueError(f"duplicate slug {slug!r}")
        seen.add(slug)
        if not (source_root / wf["source"]).is_file():
            raise ValueError(f"{slug}: source not found: {wf['source']}")
        for harness in wf["harnesses"]:
            if slug in reserved.get(harness, []):
                raise ValueError(f"{slug!r} collides with a reserved {harness} name")


def _frontmatter(fields: dict[str, object]) -> str:
    return "---\n" + yaml.safe_dump(fields, sort_keys=False).strip() + "\n---\n"


def _skill_body(wf: dict) -> str:
    return (
        f"<!-- {MARKER} — do not edit; run tools/generate_invocations.py -->\n"
        "From the current project root, first load `docs/ai/PROJECT-CONTEXT.md`, "
        "`docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md` when present.\n"
        + MISSING_CONTEXT_RULE
        + f"\nThen read [the workflow source](../../../{wf['source']}) and follow it exactly, "
        "below that line.\n"
    )


def render_claude_skill(wf: dict) -> str:
    return _frontmatter({
        "name": wf["slug"],
        "description": wf["description"],
        "argument-hint": wf["argument_hint"],
    }) + _skill_body(wf) + "Inputs: $ARGUMENTS\n"


def render_codex_skill(wf: dict) -> str:
    # Codex documents only name + description as required skill metadata.
    # No $ARGUMENTS line: Codex, the Copilot CLI, and VS Code all read
    # .agents/skills and pass it through literally; the text after the skill name
    # reaches the model in the user's message.
    return _frontmatter({
        "name": wf["slug"],
        "description": wf["description"],
    }) + _skill_body(wf)


def emit(reg: dict, out_root: Path) -> list[Path]:
    manifest: list[Path] = []

    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        manifest.append(path)

    for wf in reg["workflows"]:
        slug = wf["slug"]
        harnesses = wf["harnesses"]
        if "claude" in harnesses:
            _write(out_root / ".claude" / "skills" / slug / "SKILL.md",
                   render_claude_skill(wf))
        # Copilot reads .agents/skills too. A prompt file of the same name is
        # listed beside the skill in VS Code's Local harness, so none is emitted.
        if "codex" in harnesses or "copilot" in harnesses:
            _write(out_root / ".agents" / "skills" / slug / "SKILL.md",
                   render_codex_skill(wf))
    return manifest


def cleanup_stale(out_root: Path, manifest: list[Path]) -> list[Path]:
    keep = {p.resolve() for p in manifest}
    roots = [
        out_root / ".claude" / "skills",
        out_root / ".agents" / "skills",
        out_root / ".github" / "prompts",
    ]
    removed: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for f in root.rglob("*"):
            if f.is_file() and MARKER in f.read_text(encoding="utf-8", errors="replace") and f.resolve() not in keep:
                f.unlink()
                removed.append(f)
    # Prune now-empty skill directories.
    for root in roots:
        if not root.exists():
            continue
        for d in sorted(root.glob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
    return removed


def inject_index(reg: dict, out_root: Path) -> None:
    target = out_root / ".github" / "copilot-instructions.md"
    if not target.exists():
        return
    lines = [
        INDEX_BEGIN,
        "## Task workflows",
        "Copilot Chat skills (`.agents/skills/`):",
    ]
    lines += [f"- `/{wf['slug']}` — {wf['description']}" for wf in reg["workflows"]]
    lines.append(INDEX_END)
    block = "\n".join(lines)
    text = target.read_text()
    begin_count = text.count(INDEX_BEGIN)
    end_count = text.count(INDEX_END)
    if begin_count == 1 and end_count == 1:
        pre = text.split(INDEX_BEGIN)[0]
        post = text.split(INDEX_END)[1]
        text = pre + block + post
    elif begin_count == 0 and end_count == 0:
        text = text.rstrip() + "\n\n" + block + "\n"
    else:
        raise ValueError(
            f"{target}: mismatched or duplicate index markers "
            f"(BEGIN={begin_count}, END={end_count}); fix the file manually."
        )
    target.write_text(text)


def _generated_files(root: Path) -> dict[Path, bytes]:
    """Relative path -> bytes for every file on a generated surface under root.

    Hand-written, marker-less files under these roots are included, but they are
    copied verbatim into the comparison tree, so they always compare equal.
    """
    out: dict[Path, bytes] = {}
    for sub in GENERATED_ROOTS:
        base = root / sub
        if not base.exists():
            continue
        for f in base.rglob("*"):
            if f.is_file():
                out[f.relative_to(root)] = f.read_bytes()
    target = root / INDEX_TARGET
    if target.is_file():
        out[INDEX_TARGET] = target.read_bytes()
    return out


def check(reg: dict) -> int:
    """Fail if the committed artifacts do not match what the registry produces.

    Idempotency tests prove emit(emit(x)) == emit(x); they say nothing about
    whether what is committed equals emit(registry). This is that assertion:
    regenerate into a throwaway copy of starter/ and diff back against the tree.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "starter"
        shutil.copytree(STARTER, root)
        manifest = emit(reg, root)
        cleanup_stale(root, manifest)
        inject_index(reg, root)
        committed = _generated_files(STARTER)
        fresh = _generated_files(root)

    groups = (
        ("stale, delete it", sorted(committed.keys() - fresh.keys())),
        ("missing, add it", sorted((fresh.keys() | {INDEX_TARGET}) - committed.keys())),
        ("out of date", sorted(p for p in fresh.keys() & committed.keys()
                               if fresh[p] != committed[p])),
    )
    if not any(paths for _label, paths in groups):
        print("No drift: committed invocation artifacts match the registry.")
        return 0
    for label, paths in groups:
        for p in paths:
            print(f"drift ({label}): starter/{p}", file=sys.stderr)
    print("Run tools/generate_invocations.py to regenerate.", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    # ponytail: one flag does not need argparse; add it if a second one lands.
    args = sys.argv[1:] if argv is None else argv
    reg = load_registry(REGISTRY)
    validate(reg, STARTER)
    if "--check" in args:
        return check(reg)
    manifest = emit(reg, STARTER)
    cleanup_stale(STARTER, manifest)
    inject_index(reg, STARTER)
    print(f"Generated {len(manifest)} invocation artifacts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
