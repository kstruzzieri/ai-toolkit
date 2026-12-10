"""The renderer on native Windows Python, run for real by the `windows` CI job.

The other report tests simulate a platform without secure no-follow opens by
patching `os`. These confirm the premise and the refusal on the platform itself.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="native Windows only")

TOOL = Path(__file__).resolve().parents[2] / "starter" / "tools" / "render_report.py"
PNG = b"\x89PNG\r\n\x1a\nfakepixels"
RECORD = """# Report: t

workflow: ai-review
pack: docs/ai/review/core-review.md
target: branch feat/x
assistant: Claude Code / claude-opus-5
generated: 2026-07-26T14:32:00Z
ai_stated_verdict: NEEDS_HUMAN_REVIEW

## Context

loaded: docs/ai/PROJECT-CONTEXT.md

## Findings

### F1
severity: Low
location: src/a.py:1
why_it_matters: w
suggested_fix: f
screenshot: docs/ai/state/reports/assets/f1.png

## Verification

- human: Read the diff.

## Escalation

- asserted: nothing mechanical to report.

## Next

- /ai-review again after changes
"""


def test_native_windows_refuses_and_names_the_platform(tmp_path):
    (tmp_path / "docs" / "ai" / "state" / "reports" / "assets").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text("sensitive_paths: []\n")
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\nNone. This project holds no regulated data.\n")
    (tmp_path / "docs" / "ai" / "state" / "reports" / "assets" / "f1.png").write_bytes(PNG)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    record = tmp_path / "r.txt"
    record.write_text(RECORD)

    result = subprocess.run([sys.executable, str(TOOL), str(record), "--root", str(tmp_path)],
                            capture_output=True, text=True, check=False)

    html = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert result.returncode == 1, result.stderr
    assert "cannot open files without following symlinks" in result.stderr
    assert "answer it in either file" not in result.stderr
    assert html.count("cannot open files without following symlinks") == 2  # gap, screenshot
    assert "data:image/png" not in html


def test_native_windows_index_refuses_and_names_the_platform(tmp_path):
    (tmp_path / "docs" / "ai" / "state" / "reports").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text("sensitive_paths: []\n")
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\nNone. This project holds no regulated data.\n")
    (tmp_path / "docs" / "ai" / "state" / "reports" / "r.txt").write_text(RECORD)

    result = subprocess.run([sys.executable, str(TOOL), "--index", "--root", str(tmp_path)],
                            capture_output=True, text=True, check=False)

    assert result.returncode == 2
    assert "cannot open files without following symlinks" in result.stderr
    assert "WSL" in result.stderr
    assert not (tmp_path / "docs" / "ai" / "state" / "reports-index.html").exists()
