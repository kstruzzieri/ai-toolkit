import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STARTER = REPO_ROOT / "starter"


def _load_module():
    path = STARTER / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


def _example_record() -> str:
    """The worked example in the contract must itself be a valid record."""
    text = (STARTER / "docs" / "ai" / "report-format.md").read_text(encoding="utf-8")
    start = text.index("# Report: <one-line title>")
    return text[start:text.index("```", start)]


def test_the_contract_example_parses_and_derives_request_changes():
    rr = _load_module()
    rec = rr.parse_record(_example_record())
    assert len(rec.findings) == 2
    assert rr.derive_verdict(rec) == "REQUEST_CHANGES"
    assert rr.verdict_disagreement(rec) is None


def test_the_shipped_manifest_is_readable_by_the_shipped_tool():
    rr = _load_module()
    manifest = (STARTER / "docs" / "ai" / "ai-kit.yaml").read_text(encoding="utf-8")
    assert rr.read_sensitive_globs(manifest) == []


def test_the_shipped_manifest_does_not_present_an_empty_list_as_settled():
    # "Empty-but-present is valid" read as "none apply". The answer lives in section 7
    # and not in a sentinel here: --upgrade leaves an edited manifest alone, and a
    # missing sentinel would then read as "considered, none".
    manifest = (STARTER / "docs" / "ai" / "ai-kit.yaml").read_text(encoding="utf-8")
    assert "Empty-but-present is valid" not in manifest
    assert "PROJECT-CONTEXT.md section 7" in manifest


def test_an_installed_overlay_can_render_a_record(tmp_path):
    """Copy starter/. exactly as SETUP.md and install-overlay.sh do, then run the
    tool from the installed location. v2 put the tool outside starter/, so every
    adopter would have received a pack referencing a command they did not have."""
    project = tmp_path / "adopter"
    project.mkdir()
    shutil.copytree(STARTER, project, dirs_exist_ok=True)

    tool = project / "tools" / "render_report.py"
    assert tool.is_file(), "the renderer must ship inside the starter overlay"

    reports = project / "docs" / "ai" / "state" / "reports"
    reports.mkdir(parents=True)
    record = reports / "r.txt"
    record.write_text(_example_record(), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(tool), str(record), "--root", str(project)],
        capture_output=True, text=True, check=False)
    assert result.returncode == 1, result.stderr

    html = (reports / "r.html").read_text(encoding="utf-8")
    assert "<script" not in html.lower()
    assert 'class="hero-verdict">REQUEST_CHANGES' in html
