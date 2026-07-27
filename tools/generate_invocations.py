#!/usr/bin/env python3
"""Generate per-harness invocation artifacts from docs/ai/invocations.yaml.

Maintainer-side compiler. Emits Claude skills, Codex skills, and Copilot prompt
files into starter/, each a thin pointer to the source markdown, plus a pointer
index in copilot-instructions.md. Idempotent with manifest-based stale cleanup.
Adopters never run this — they receive prebuilt artifacts.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
STARTER = REPO_ROOT / "starter"
REGISTRY = STARTER / "docs" / "ai" / "invocations.yaml"
MARKER = "AUTO-GENERATED from docs/ai/invocations.yaml"
INDEX_BEGIN = "<!-- BEGIN GENERATED INVOCATION INDEX -->"
INDEX_END = "<!-- END GENERATED INVOCATION INDEX -->"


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
        f"Read [the workflow source](../../../{wf['source']}) and follow it exactly.\n"
        "From the current project root, first load `docs/ai/PROJECT-CONTEXT.md`, "
        "`docs/ai/ai-kit.yaml`, and `docs/ai/safety-rules.md` when present; "
        "otherwise use the nearest repository guidance and state what context is missing.\n"
        "Inputs: $ARGUMENTS\n"
    )


def render_claude_skill(wf: dict) -> str:
    return _frontmatter({
        "name": wf["slug"],
        "description": wf["description"],
        "argument-hint": wf["argument_hint"],
    }) + _skill_body(wf)


def render_codex_skill(wf: dict) -> str:
    # Codex documents only name + description as required skill metadata.
    return _frontmatter({
        "name": wf["slug"],
        "description": wf["description"],
    }) + _skill_body(wf)


def render_copilot_prompt(wf: dict) -> str:
    # From .github/prompts/<slug>.prompt.md the project root is two levels up.
    # No $ARGUMENTS line: Copilot passes args after the /command invocation and
    # surfaces argument-hint in the chat input, rather than substituting $ARGUMENTS.
    return _frontmatter({
        "name": wf["slug"],
        "agent": "agent",
        "description": wf["description"],
        "argument-hint": wf["argument_hint"],
    }) + (
        f"<!-- {MARKER} — do not edit; run tools/generate_invocations.py -->\n"
        f"Read [{wf['slug']} source](../../{wf['source']}) and follow it exactly.\n"
        "First load [PROJECT-CONTEXT.md](../../docs/ai/PROJECT-CONTEXT.md), "
        "[ai-kit.yaml](../../docs/ai/ai-kit.yaml), and "
        "[safety-rules.md](../../docs/ai/safety-rules.md).\n"
    )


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
        if "codex" in harnesses:
            _write(out_root / ".agents" / "skills" / slug / "SKILL.md",
                   render_codex_skill(wf))
        if "copilot" in harnesses:
            _write(out_root / ".github" / "prompts" / f"{slug}.prompt.md",
                   render_copilot_prompt(wf))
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
        "Copilot Chat prompt files:",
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


def main() -> int:
    reg = load_registry(REGISTRY)
    validate(reg, STARTER)
    manifest = emit(reg, STARTER)
    cleanup_stale(STARTER, manifest)
    inject_index(reg, STARTER)
    print(f"Generated {len(manifest)} invocation artifacts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
