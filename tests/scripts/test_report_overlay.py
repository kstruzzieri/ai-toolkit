import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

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


def test_the_unreviewed_no_findings_example_is_a_valid_record():
    text = (STARTER / "docs" / "ai" / "report-format.md").read_text()
    example = text.partition("## Unreviewed, no-findings example")[2].partition("```text")[0]
    assert "no required escalation" in example
    start = text.index("# Report: <no-findings review title>")
    rr = _load_module()
    rec = rr.parse_record(text[start:text.index("```", start)])
    assert rr.derive_verdict(rec) == "APPROVE"
    assert not rec.context_missing
    assert any("data sensitivity unreviewed" in line for line in rec.context_loaded)
    assert not rec.escalation_asserted


ACTIVE_SENSITIVE_PATHS = [
    "**/.env",
    "**/.env.*",
    "**/*.env",
    "**/.aws/**",
    "**/.ssh/**",
    "**/.netrc",
    "**/_netrc",
    "**/.git-credentials",
    "**/credentials",
    "**/credentials.json",
    "**/credentials.yaml",
    "**/credentials.yml",
    "**/credentials/**",
    "**/secrets.json",
    "**/secrets.yaml",
    "**/secrets.yml",
    "**/secrets/**",
    "**/id_rsa",
    "**/id_dsa",
    "**/id_ecdsa",
    "**/id_ed25519",
    "**/*.key",
    "**/*.pem",
    "**/*.p12",
    "**/*.pfx",
    "**/*.jks",
    "**/*.keystore",
    "**/*.tfstate",
    "**/*.tfstate.*",
    "**/*.db",
    "**/*.db-*",
    "**/*.db.*",
    "**/*.sqlite*",
    "**/*.dump",
    "**/*.dump.*",
    "**/*.sql.gz",
]

ACTIVE_ESCALATORS = [
    "**/auth/**",
    "**/authentication/**",
    "**/authorization/**",
    "**/crypto/**",
    "**/migrations/**",
]

DEFAULT_EXAMPLES = [
    ("**/.env", ".env"),
    ("**/.env.*", "config/.env.production"),
    ("**/*.env", "config/prod.env"),
    ("**/.aws/**", ".aws/credentials"),
    ("**/.ssh/**", "home/.ssh/config"),
    ("**/.netrc", ".netrc"),
    ("**/_netrc", "home/_netrc"),
    ("**/.git-credentials", ".git-credentials"),
    ("**/credentials", "deploy/credentials"),
    ("**/credentials.json", "deploy/credentials.json"),
    ("**/credentials.yaml", "deploy/credentials.yaml"),
    ("**/credentials.yml", "deploy/credentials.yml"),
    ("**/credentials/**", "deploy/credentials/token.txt"),
    ("**/secrets.json", "deploy/secrets.json"),
    ("**/secrets.yaml", "deploy/secrets.yaml"),
    ("**/secrets.yml", "deploy/secrets.yml"),
    ("**/secrets/**", "deploy/secrets/api.txt"),
    ("**/id_rsa", ".ssh/id_rsa"),
    ("**/id_dsa", "keys/id_dsa"),
    ("**/id_ecdsa", "keys/id_ecdsa"),
    ("**/id_ed25519", "keys/id_ed25519"),
    ("**/*.key", "certs/server.key"),
    ("**/*.pem", "certs/server.pem"),
    ("**/*.p12", "certs/client.p12"),
    ("**/*.pfx", "certs/client.pfx"),
    ("**/*.jks", "certs/store.jks"),
    ("**/*.keystore", "android/release.keystore"),
    ("**/*.tfstate", "infra/terraform.tfstate"),
    ("**/*.tfstate.*", "infra/terraform.tfstate.backup"),
    ("**/*.db", "var/app.db"),
    ("**/*.db-*", "var/app.db-wal"),
    ("**/*.db.*", "var/app.db.bak"),
    ("**/*.sqlite*", "var/app.sqlite3"),
    ("**/*.dump", "backup/all.dump"),
    ("**/*.dump.*", "backup/all.dump.gz"),
    ("**/*.sql.gz", "backup/all.sql.gz"),
]


def _shipped_manifest():
    return (STARTER / "docs" / "ai" / "ai-kit.yaml").read_text(encoding="utf-8")


def test_the_shipped_manifest_is_readable_by_the_shipped_tool():
    rr = _load_module()
    assert rr.read_sensitive_globs(_shipped_manifest()) == ACTIVE_SENSITIVE_PATHS


def test_a_yaml_parser_reads_the_same_lists():
    data = yaml.safe_load(_shipped_manifest())
    assert data["sensitive_paths"] == ACTIVE_SENSITIVE_PATHS
    assert data["review_escalators"] == ACTIVE_ESCALATORS


@pytest.mark.parametrize(("glob", "path"), DEFAULT_EXAMPLES)
def test_each_default_matches_what_it_is_for(glob, path):
    rr = _load_module()
    assert rr._glob_matches(path, glob)


def test_every_default_has_an_example():
    assert [glob for glob, _ in DEFAULT_EXAMPLES] == ACTIVE_SENSITIVE_PATHS


@pytest.mark.parametrize(
    "path",
    [
        "src/data/mapper.py",
        "data/x.csv",
        "src/exports/index.ts",
        "README.md",
        "src/environment.py",
        "docs/ai/PROJECT-CONTEXT.md",
        ".github/copilot-instructions.md",
    ],
)
def test_ordinary_paths_match_no_default(path):
    rr = _load_module()
    assert not rr.matches_any(path, ACTIVE_SENSITIVE_PATHS)


def test_no_shipped_file_matches_a_shipped_default():
    rr = _load_module()
    for f in STARTER.rglob("*"):
        if f.is_file() and "__pycache__" not in f.parts:
            rel = f.relative_to(STARTER).as_posix()
            assert not rr.matches_any(rel, ACTIVE_SENSITIVE_PATHS), rel


def test_shipped_suggestions_are_indented_comments():
    manifest = _shipped_manifest()
    after = manifest.split("\nsensitive_paths:", 1)[1].splitlines()[1:]
    assert not [line for line in after if line.startswith("#")]
    assert '# - "data/**"' in manifest
    escalators = manifest.split("\nreview_escalators:", 1)[1]
    for glob in (".github/workflows/**", ".gitlab-ci.yml", "Jenkinsfile", "**/infra/**",
                 "**/infrastructure/**", "**/*.tf"):
        assert f'  # - "{glob}"' in escalators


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


def test_an_untouched_installed_overlay_approves_with_the_notice(tmp_path):
    rr = _load_module()
    project = tmp_path / "adopter"
    project.mkdir()
    shutil.copytree(STARTER, project, dirs_exist_ok=True)
    tool = project / "tools" / "render_report.py"
    reports = project / "docs" / "ai" / "state" / "reports"
    reports.mkdir(parents=True)
    record = reports / "r.txt"
    text = _example_record().replace("severity: High", "severity: Low")
    record.write_text(text.replace("ai_stated_verdict: REQUEST_CHANGES",
                                   "ai_stated_verdict: APPROVE"), encoding="utf-8")
    for extra in (["--validate"], []):
        result = subprocess.run(
            [sys.executable, str(tool), str(record), "--root", str(project), *extra],
            capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        assert rr.UNREVIEWED_NOTICE in result.stderr
    assert 'class="advisory"' in (reports / "r.html").read_text(encoding="utf-8")
