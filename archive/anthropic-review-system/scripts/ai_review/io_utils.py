"""Filesystem utilities shared across the ai_review package.

Centralizes write helpers so the manifest writer (run.yaml + per-pass
provenance), the pass executor (findings YAML files), and the gate
writer (synthesis.md, ready-for-pr.md) share one implementation. Lives
here rather than in `manifest.py` or `passes.py` because every module
imports it and a sibling utility module avoids the appearance of a
one-way dependency between domain modules.

Named `io_utils` rather than `io` so it does not shadow the stdlib
`io` module on case-insensitive filesystems (macOS, Windows).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


def _atomic_replace(path: Path, content: str) -> None:
    """Write `content` to `path` via a sibling temp file then POSIX
    `os.replace`. Same-filesystem atomicity: readers either see the old
    file or the complete new file, never a half-written one.

    Creates parent directories on demand. Both callers (`atomic_write_yaml`
    and `atomic_write_text`) need this exact sequence; centralizing it
    keeps the temp-name convention and the replace order in one place.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    os.replace(tmp, path)


def atomic_write_yaml(path: Path, data: Any) -> None:
    """Atomically write `data` as YAML to `path`.

    YAML formatting is fixed: `sort_keys=False` to preserve the order
    the caller built the dict in (manifests, findings files, and gate.yaml
    are auditable artifacts where field order is part of the design), and
    `default_flow_style=False` to keep the output block-style instead of
    collapsing nested structures onto one line.
    """
    _atomic_replace(
        path,
        yaml.safe_dump(data, sort_keys=False, default_flow_style=False),
    )


def atomic_write_text(path: Path, content: str) -> None:
    """Atomically write `content` as plain text to `path`.

    Used for markdown outputs (`synthesis.md`, `ready-for-pr.md`) where
    YAML serialization would mangle the content. Shares the temp-file +
    replace discipline of `atomic_write_yaml` so readers never see a
    partial markdown file mid-write.
    """
    _atomic_replace(path, content)


__all__ = ["atomic_write_text", "atomic_write_yaml"]
