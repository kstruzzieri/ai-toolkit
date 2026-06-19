#!/usr/bin/env python3
"""Generate per-harness invocation artifacts from docs/ai/invocations.yaml.

Maintainer-side compiler. Emits Claude skills, Codex skills, and Copilot prompt
files into starter/, each a thin pointer to the source markdown, plus a pointer
index in copilot-instructions.md. Idempotent with manifest-based stale cleanup.
Adopters never run this — they receive prebuilt artifacts.
"""
from __future__ import annotations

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
        for required in ("slug", "source", "harnesses"):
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
