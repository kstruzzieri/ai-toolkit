"""Regression tests for the local CI scaffold."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_LOCAL = REPO_ROOT / "templates" / "scripts" / "ci-local"
WORKFLOW = REPO_ROOT / "templates" / "github-actions" / "test-ai-review.yml"
DOCKERFILE = REPO_ROOT / "templates" / "scripts" / "Dockerfile.ci"


def _fake_uv_project(tmp_path: Path) -> tuple[Path, dict[str, str], Path]:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\nname = 'fake'\nversion = '0'\n")

    capture = tmp_path / "uv-args.log"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text(
        "#!/usr/bin/env bash\n"
        "printf '%s\\n' \"$*\" >> \"$UV_CAPTURE\"\n"
        "exit 0\n"
    )
    uv.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    env["UV_CAPTURE"] = str(capture)
    # When running inside the Dockerfile.ci container, the runtime inherits
    # UV_PROJECT_ENVIRONMENT=/opt/venv, which triggers ci-local's
    # check_image_freshness against /opt/venv/.build-manifest.sha256. The
    # fake test project does not contain a matching uv.lock / .python-version,
    # so the freshness check would fail and the dispatch logic under test
    # would never run. We exercise the arg-parsing + dispatch surface here,
    # not the freshness check (which has its own dedicated coverage).
    env.pop("UV_PROJECT_ENVIRONMENT", None)
    return project, env, capture


def test_ci_local_required_uses_frozen_uv_for_each_tool(tmp_path: Path) -> None:
    project, env, capture = _fake_uv_project(tmp_path)

    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "required"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert capture.read_text().splitlines() == [
        "run --frozen pytest --strict-markers --strict-config",
        "run --frozen ruff check .",
        "run --frozen mypy",
    ]


def test_ci_local_single_mode_forwards_args_after_frozen(tmp_path: Path) -> None:
    project, env, capture = _fake_uv_project(tmp_path)

    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "test", "--", "-k", "path_resolution", "-x"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert capture.read_text().splitlines() == [
        "run --frozen pytest --strict-markers --strict-config -k path_resolution -x"
    ]


def test_ci_local_missing_mode_value_is_usage_error(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(CI_LOCAL), "--mode"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "missing value for --mode" in result.stderr
    assert "Usage:" in result.stderr


def test_workflow_path_filters_cover_ci_templates() -> None:
    workflow = WORKFLOW.read_text()

    assert '"templates/scripts/**"' in workflow
    assert '"templates/githooks/**"' in workflow
    assert '"templates/github-actions/test-ai-review.yml"' in workflow


def test_ci_supply_chain_refs_are_immutable() -> None:
    workflow = WORKFLOW.read_text()
    dockerfile = DOCKERFILE.read_text()

    assert re.search(r"uses: actions/checkout@[a-f0-9]{40}", workflow)
    assert re.search(r"uses: astral-sh/setup-uv@[a-f0-9]{40}", workflow)
    assert 'version: "0.10.4"' in workflow
    assert "FROM python:3.12-slim@sha256:" in dockerfile
    assert "ghcr.io/astral-sh/uv:0.10.4@sha256:" in dockerfile
    assert "ghcr.io/astral-sh/uv:latest" not in dockerfile


def test_ci_local_unknown_mode_is_usage_error(tmp_path: Path) -> None:
    project, env, _ = _fake_uv_project(tmp_path)
    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "no-such-mode"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "unknown mode 'no-such-mode'" in result.stderr
    assert "Usage:" in result.stderr


def test_ci_local_unknown_top_level_arg_is_usage_error(tmp_path: Path) -> None:
    project, env, _ = _fake_uv_project(tmp_path)
    result = subprocess.run(
        [str(CI_LOCAL), "--bogus"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "unknown argument '--bogus'" in result.stderr


def test_ci_local_help_exits_zero(tmp_path: Path) -> None:
    project, env, _ = _fake_uv_project(tmp_path)
    result = subprocess.run(
        [str(CI_LOCAL), "--help"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Usage:" in result.stdout
    assert "test" in result.stdout
    assert "lint" in result.stdout
    assert "check-deps" in result.stdout


def test_ci_local_equals_syntax_for_mode_value(tmp_path: Path) -> None:
    project, env, capture = _fake_uv_project(tmp_path)
    result = subprocess.run(
        [str(CI_LOCAL), "--mode=lint"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert capture.read_text().splitlines() == ["run --frozen ruff check ."]


def test_ci_local_composite_rejects_extra_args(tmp_path: Path) -> None:
    project, env, capture = _fake_uv_project(tmp_path)
    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "pre-push", "--", "--foo"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "'--' arg forwarding is not supported" in result.stderr
    # No uv calls should have been made — composite rejects before dispatching.
    # The fake-uv script appends to capture; if it never ran, the file does
    # not exist.
    assert not capture.exists()


def test_ci_local_stub_modes_exit_one(tmp_path: Path) -> None:
    project, env, _ = _fake_uv_project(tmp_path)
    for stub_mode in (
        "review-triage",
        "review-pass-1",
        "review-pass-2",
        "review-pass-2.5",
        "review-pass-3",
        "review-pass-4",
        "review-cycle",
        "full",
    ):
        result = subprocess.run(
            [str(CI_LOCAL), "--mode", stub_mode],
            cwd=project,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 1, f"{stub_mode}: expected exit 1, got {result.returncode}"
        assert f"mode '{stub_mode}' is a stub" in result.stderr


def test_ci_local_missing_uv_is_environment_error(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\nname = 'fake'\nversion = '0'\n")
    # Construct an env with a PATH that contains no uv binary.
    env = {"PATH": "/usr/bin:/bin"}
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "test"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 3
    assert "'uv' not on PATH" in result.stderr


def test_ci_local_missing_pyproject_is_environment_error(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "test"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 3
    assert "pyproject.toml not found" in result.stderr
    assert "uv project" in result.stderr


def test_ci_local_check_deps_passes_on_match() -> None:
    """check-deps is an integration test against the real toolkit files."""
    result = subprocess.run(
        [str(CI_LOCAL), "--mode", "check-deps"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_ci_local_check_deps_uses_image_freshness_guard() -> None:
    script = CI_LOCAL.read_text()
    mode_start = script.index("mode_check_deps() {")
    mode_end = script.index("\n}\n\nreject_extra_args_for_composite", mode_start)
    mode_body = script[mode_start:mode_end]

    assert mode_body.index("check_image_freshness") < mode_body.index("uv run --frozen")


def test_pre_push_hook_honors_ci_local_path_env() -> None:
    """The pre-push example hook reads CI_LOCAL_PATH before probing."""
    hook = (REPO_ROOT / "templates" / "githooks" / "pre-push.example").read_text()

    assert 'CI_LOCAL_PATH' in hook
    assert 'exec "$CI_LOCAL_PATH"' in hook
    # Probe locations should still be present as fallback.
    assert "scripts/ci-local" in hook
    assert "templates/scripts/ci-local" in hook
    assert ".github/scripts/ci-local" in hook
