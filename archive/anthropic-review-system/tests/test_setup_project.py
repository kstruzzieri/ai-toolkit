"""Smoke tests for the adopter setup script.

These exercise the install matrix the A.4 handoff defines: which files land at
which adopter paths under which flags, plus the install-time path rewrites that
keep the local-CI scaffold from shipping toolkit-internal paths to adopters.

Guiding rule (locked in A.4): no installed file is immediately broken because a
required sibling file was not installed in the same operation.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_setup_in_project(
    project: Path,
    *args: str,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "setup-project.sh"), *args],
        cwd=project,
        check=check,
        capture_output=True,
        text=True,
    )


def _run_setup(tmp_path: Path, *args: str) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    subprocess.run(["git", "init"], cwd=project, check=True, capture_output=True)
    _run_setup_in_project(project, *args)
    return project


def _run_setup_capture(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the installer and return the completed process (for stdout assertions)."""
    project = tmp_path / "project"
    project.mkdir()
    subprocess.run(["git", "init"], cwd=project, check=True, capture_output=True)
    return _run_setup_in_project(project, *args)


def _fake_uv_env(tmp_path: Path) -> dict[str, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text("#!/usr/bin/env bash\nexit 0\n")
    uv.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    env.pop("UV_PROJECT_ENVIRONMENT", None)
    return env


def test_setup_installs_review_cycle_inputs(tmp_path: Path) -> None:
    project = _run_setup(tmp_path)

    assert (project / ".claude" / "commands" / "review-cycle.md").is_file()
    assert (project / "docs" / "ai" / "prompts" / "pass-1-best-practices.md").is_file()
    assert (project / "docs" / "ai" / "prompts" / "pass-4-synthesis-gate.md").is_file()
    assert (project / "docs" / "ai" / "config.yaml").is_file()
    assert (project / "docs" / "ai" / "severity-rubric.md").is_file()
    assert (project / "docs" / "ai" / "finding-schema.md").is_file()
    assert (project / "docs" / "ai" / "cross-tool-invocation.md").is_file()
    assert "docs/ai/state/" in (project / ".gitignore").read_text()


def test_setup_with_agnostic_installs_ai_review_package(tmp_path: Path) -> None:
    project = _run_setup(tmp_path, "--with-agnostic")

    assert (project / ".github" / "scripts" / "ai-review.py").is_file()
    assert (project / ".github" / "scripts" / "ai_review" / "cli.py").is_file()
    assert (project / ".github" / "scripts" / "ai_review" / "passes.py").is_file()
    assert (project / ".github" / "scripts" / "requirements.txt").is_file()


# ── Local-CI scaffold installs unconditionally (inert / fail-loud) ──────────


def test_setup_installs_local_ci_scaffold_always(tmp_path: Path) -> None:
    project = _run_setup(tmp_path)

    ci_local = project / "scripts" / "ci-local"
    assert ci_local.is_file()
    assert ci_local.stat().st_mode & 0o111, "ci-local must be executable"
    assert (project / ".githooks" / "pre-push.example").is_file()
    assert (project / "docs" / "ai" / "LOCAL-CI.md").is_file()
    assert (project / "pyproject.toml.template").is_file()
    assert (project / ".github" / "scripts" / "ai-review.py").is_file()
    assert (project / ".github" / "scripts" / "ai_review" / "cli.py").is_file()
    assert (project / ".github" / "scripts" / "requirements.txt").is_file()
    assert (project / ".github" / "scripts" / "requirements-dev.txt").is_file()


def test_basic_setup_omits_agnostic_review_cycle(tmp_path: Path) -> None:
    """A no-flag install must not ship active workflow/container integrations."""
    project = _run_setup(tmp_path)

    # Production workflow needs explicit --with-agnostic opt-in; must not ship here.
    assert not (project / ".github" / "workflows" / "ai-pr-review.yml").exists()
    assert not (project / ".github" / "workflows" / "ai-review-cleanup.yml").exists()
    # uv-project pieces are gated to --with-agnostic.
    assert not (project / "docker-compose.ci.yml").exists()
    assert not (project / "scripts" / "Dockerfile.ci").exists()
    # The test workflow auto-triggers, so it never ships as an active .yml.
    assert not (project / ".github" / "workflows" / "test-ai-review.yml").exists()


# ── Production review-cycle workflow is gated to --with-agnostic ────────────


def test_with_agnostic_installs_production_review_workflow(tmp_path: Path) -> None:
    project = _run_setup(tmp_path, "--with-agnostic")

    review = project / ".github" / "workflows" / "ai-pr-review.yml"
    assert review.is_file()
    body = review.read_text()
    # The agnostic production workflow (not the legacy claude-code-action one).
    assert "Prepare trusted review driver" in body
    assert "ai-review/gate" in body
    assert "anthropics/claude-code-action" not in body

    assert (project / ".github" / "workflows" / "ai-review-cleanup.yml").is_file()
    # Driver sibling required by the workflow preflight is installed in the
    # same operation (core rule: no installed file is born broken).
    assert (project / ".github" / "scripts" / "ai-review.py").is_file()


def test_with_actions_only_installs_legacy_review(tmp_path: Path) -> None:
    """--with-actions without --with-agnostic ships the lightweight workflow."""
    project = _run_setup(tmp_path, "--with-actions")

    review = project / ".github" / "workflows" / "ai-pr-review.yml"
    assert review.is_file()
    body = review.read_text()
    assert "anthropics/claude-code-action" in body
    assert "Prepare trusted review driver" not in body

    # Cleanup pairs with the agnostic cycle only.
    assert not (project / ".github" / "workflows" / "ai-review-cleanup.yml").exists()


def test_with_agnostic_refuses_to_skip_existing_legacy_review_workflow(tmp_path: Path) -> None:
    project = _run_setup(tmp_path, "--with-actions")

    result = _run_setup_in_project(project, "--with-agnostic", check=False)

    assert result.returncode == 1
    assert "legacy --with-actions workflow" in result.stderr
    body = (project / ".github" / "workflows" / "ai-pr-review.yml").read_text()
    assert "anthropics/claude-code-action" in body
    assert "Prepare trusted review driver" not in body


def test_with_agnostic_rerun_accepts_existing_production_review_workflow(
    tmp_path: Path,
) -> None:
    project = _run_setup(tmp_path, "--with-agnostic")

    result = _run_setup_in_project(project, "--with-agnostic")

    assert result.returncode == 0
    body = (project / ".github" / "workflows" / "ai-pr-review.yml").read_text()
    assert "Prepare trusted review driver" in body


# ── Heavier uv pieces ship under --with-agnostic, path-rewritten ────────────


def test_docker_compose_path_rewritten_on_install(tmp_path: Path) -> None:
    project = _run_setup(tmp_path, "--with-agnostic")

    compose = project / "docker-compose.ci.yml"
    assert compose.is_file()
    body = compose.read_text()
    assert "dockerfile: scripts/Dockerfile.ci" in body
    assert "templates/scripts/Dockerfile.ci" not in body
    assert (project / "scripts" / "Dockerfile.ci").is_file()


def test_test_workflow_installs_inert_as_example(tmp_path: Path) -> None:
    """test-ai-review.yml auto-triggers, so it ships as a non-active .example."""
    project = _run_setup(tmp_path, "--with-agnostic")

    assert (project / ".github" / "workflows" / "test-ai-review.yml.example").is_file()
    assert not (project / ".github" / "workflows" / "test-ai-review.yml").exists()


def test_ci_local_paths_rewritten_for_adopter(tmp_path: Path) -> None:
    project = _run_setup(tmp_path)

    body = (project / "scripts" / "ci-local").read_text()
    # check-deps compares against the adopter-installed requirements path.
    assert ".github/scripts/requirements.txt" in body
    # docker rebuild hint points at the adopter compose location.
    assert "-f docker-compose.ci.yml" in body
    # No toolkit-internal paths survive the rewrite.
    assert "templates/scripts/requirements.txt" not in body
    assert "templates/scripts/docker-compose.ci.yml" not in body
    assert "templates/scripts/ci-local" not in body


def test_basic_setup_check_deps_target_exists(tmp_path: Path) -> None:
    """A basic install must not leave check-deps pointing at a missing file."""
    project = _run_setup(tmp_path)
    (project / "pyproject.toml").write_text((project / "pyproject.toml.template").read_text())

    result = subprocess.run(
        [str(project / "scripts" / "ci-local"), "--mode", "check-deps"],
        cwd=project,
        env=_fake_uv_env(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


# ── pyproject.toml.template targets adopter paths, not toolkit paths ────────


def test_pyproject_template_uses_adopter_paths(tmp_path: Path) -> None:
    project = _run_setup(tmp_path)

    body = (project / "pyproject.toml.template").read_text()
    # mypy/ruff config must point at the adopter install path for ai_review.
    assert ".github/scripts/ai_review" in body
    # Toolkit-only source paths must not leak into the adopter template.
    assert "templates/scripts" not in body
    # Runtime + dev deps the driver needs.
    assert "anthropic" in body
    assert "pydantic" in body
    assert "PyYAML" in body
    assert "pytest" in body


def test_local_ci_docs_cover_agnostic_workflows_and_activation_order() -> None:
    docs = (REPO_ROOT / "templates" / "universal-docs" / "LOCAL-CI.md").read_text()

    assert ".github/workflows/ai-pr-review.yml" in docs
    assert ".github/workflows/ai-review-cleanup.yml" in docs
    assert "After step 3" in docs


# ── --dry-run advertises the new files ──────────────────────────────────────


def test_dry_run_lists_new_files(tmp_path: Path) -> None:
    result = _run_setup_capture(tmp_path, "--dry-run", "--with-agnostic")
    out = result.stdout
    assert "scripts/ci-local" in out
    assert "pyproject.toml.template" in out
    assert "docker-compose.ci.yml" in out
    assert "docs/ai/LOCAL-CI.md" in out
    assert ".github/scripts/ai-review.py" in out
    assert ".github/workflows/ai-pr-review.yml" in out


def test_setup_summary_tells_adopters_to_pin_python(tmp_path: Path) -> None:
    result = _run_setup_capture(tmp_path)

    assert "uv python pin 3.12" in result.stdout
    assert "uv lock" in result.stdout
