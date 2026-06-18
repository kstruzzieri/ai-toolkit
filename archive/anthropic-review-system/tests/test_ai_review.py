"""Tests for templates/scripts/ai-review.py — A.2.1 scope.

A.2.1 covers: argparse contract, CLI invariants, branch sanitization,
path resolution precedence, config loading and validation.

Subsequent sub-units (A.2.2 onward) extend this file rather than create
parallel test modules.
"""

from __future__ import annotations

import random
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml  # type: ignore[import-untyped]

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = _REPO_ROOT / "templates" / "scripts"
_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINIMAL_CONFIG_PATH = _FIXTURES / "minimal-config.yaml"
SAMPLE_CONFIG_PATH = _FIXTURES / "sample-config.yaml"
SAMPLE_DIFF_PATH = _FIXTURES / "sample-diff.txt"

# Make the `ai_review` package importable without installing it. This mirrors
# what the `ai-review.py` wrapper does at runtime. ruff's E402 is suppressed
# for this file via [tool.ruff.lint.per-file-ignores] in pyproject.toml; the
# sys.path mutation has to happen before the import, so the rule cannot apply
# here without breaking the test harness.
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import ai_review

MINIMAL_CONFIG_YAML = MINIMAL_CONFIG_PATH.read_text()


# ---------------------------------------------------------------------------
# argparse contract
# ---------------------------------------------------------------------------


class TestArgparseArgs:
    def test_no_pass_means_cycle_mode(self):
        args = ai_review.build_parser().parse_args([])
        assert args.pass_id is None

    def test_default_depth_is_auto(self):
        args = ai_review.build_parser().parse_args([])
        assert args.depth == "auto"

    @pytest.mark.parametrize("pass_id", ["0", "1", "2", "2.5", "3", "4"])
    def test_each_pass_id_accepted(self, pass_id):
        args = ai_review.build_parser().parse_args([f"--pass={pass_id}"])
        assert args.pass_id == pass_id

    def test_invalid_pass_rejected(self):
        with pytest.raises(SystemExit):
            ai_review.build_parser().parse_args(["--pass=5"])

    @pytest.mark.parametrize(
        "depth", ["quick", "standard", "thorough", "paranoid", "auto"]
    )
    def test_each_depth_accepted(self, depth):
        args = ai_review.build_parser().parse_args([f"--depth={depth}"])
        assert args.depth == depth

    def test_invalid_depth_rejected(self):
        with pytest.raises(SystemExit):
            ai_review.build_parser().parse_args(["--depth=ludicrous"])

    def test_cold_flag(self):
        args = ai_review.build_parser().parse_args(["--pass=2", "--cold"])
        assert args.cold is True

    def test_cold_defaults_false(self):
        args = ai_review.build_parser().parse_args([])
        assert args.cold is False

    def test_override_elevators_flag(self):
        args = ai_review.build_parser().parse_args(["--override-elevators"])
        assert args.override_elevators is True

    def test_cache_flags_are_independent(self):
        args = ai_review.build_parser().parse_args(["--no-prompt-cache"])
        assert args.no_prompt_cache is True
        assert args.no_diff_cache is False

        args = ai_review.build_parser().parse_args(["--no-diff-cache"])
        assert args.no_prompt_cache is False
        assert args.no_diff_cache is True

    def test_model_pass_2_5_uses_hyphenated_cli_and_underscored_attr(self):
        args = ai_review.build_parser().parse_args(
            ["--model-pass-2-5=claude-opus-4-7"]
        )
        assert args.model_pass_2_5 == "claude-opus-4-7"

    def test_global_model_override(self):
        args = ai_review.build_parser().parse_args(["--model=claude-opus-4-7"])
        assert args.model == "claude-opus-4-7"

    @pytest.mark.parametrize("flag", ["-v", "--verbose"])
    def test_verbose_flag(self, flag):
        args = ai_review.build_parser().parse_args([flag])
        assert args.verbose is True


# ---------------------------------------------------------------------------
# CLI invariants enforced in main()
# ---------------------------------------------------------------------------


class TestCLIInvariants:
    def test_pass_2_without_cold_fails(self):
        args = ai_review.build_parser().parse_args(["--pass=2"])
        msg = ai_review.validate_cli_invariants(args)
        assert msg is not None
        assert "--cold" in msg

    def test_pass_2_5_without_cold_fails(self):
        args = ai_review.build_parser().parse_args(["--pass=2.5"])
        msg = ai_review.validate_cli_invariants(args)
        assert msg is not None
        assert "--cold" in msg

    def test_pass_2_with_cold_passes(self):
        args = ai_review.build_parser().parse_args(["--pass=2", "--cold"])
        assert ai_review.validate_cli_invariants(args) is None

    def test_pass_1_without_cold_passes(self):
        args = ai_review.build_parser().parse_args(["--pass=1"])
        assert ai_review.validate_cli_invariants(args) is None

    def test_no_pass_without_cold_passes(self):
        args = ai_review.build_parser().parse_args([])
        assert ai_review.validate_cli_invariants(args) is None


# ---------------------------------------------------------------------------
# Branch sanitization
# ---------------------------------------------------------------------------


class TestBranchSanitization:
    @pytest.mark.parametrize(
        ("branch", "expected"),
        [
            ("main", "main"),
            ("feature/abc", "feature-abc"),
            ("hotfix/urgent/fix", "hotfix-urgent-fix"),
            ("release/v2.0", "release-v2.0"),
            ("spike/POC", "spike-POC"),
        ],
    )
    def test_sanitize(self, branch, expected):
        assert ai_review.sanitize_branch(branch) == expected


# ---------------------------------------------------------------------------
# Path resolution precedence
# ---------------------------------------------------------------------------


class TestPathResolution:
    @staticmethod
    def _make_installed(repo_root: Path, body: str) -> Path:
        path = repo_root / "docs" / "ai" / "config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return path

    @staticmethod
    def _make_fallback(repo_root: Path, body: str) -> Path:
        path = repo_root / "templates" / "universal-docs" / "config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return path

    def test_cli_override_wins(self, tmp_path):
        installed = self._make_installed(tmp_path, "schema_version: 1\n")
        override = tmp_path / "custom.yaml"
        override.write_text("schema_version: 1\n")
        resolved = ai_review.resolve_config_path(override, tmp_path)
        assert resolved == override
        assert resolved != installed

    def test_installed_preferred_over_fallback(self, tmp_path):
        installed = self._make_installed(tmp_path, "schema_version: 1\n")
        fallback = self._make_fallback(tmp_path, "schema_version: 1\n")
        resolved = ai_review.resolve_config_path(None, tmp_path)
        assert resolved == installed
        assert resolved != fallback

    def test_fallback_used_when_installed_missing(self, tmp_path):
        fallback = self._make_fallback(tmp_path, "schema_version: 1\n")
        resolved = ai_review.resolve_config_path(None, tmp_path)
        assert resolved == fallback

    def test_neither_present_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            ai_review.resolve_config_path(None, tmp_path)

    def test_cli_override_must_exist(self, tmp_path):
        missing = tmp_path / "missing.yaml"
        with pytest.raises(FileNotFoundError):
            ai_review.resolve_config_path(missing, tmp_path)

    def test_prompts_dir_resolves_to_installed_first(self, tmp_path):
        installed = tmp_path / "docs" / "ai" / "prompts"
        installed.mkdir(parents=True)
        fallback = tmp_path / "templates" / "universal-docs" / "prompts"
        fallback.mkdir(parents=True)
        assert ai_review.resolve_prompts_dir(None, tmp_path) == installed

    def test_state_root_default(self, tmp_path):
        resolved = ai_review.resolve_state_root(None, tmp_path)
        assert resolved == tmp_path / "docs" / "ai" / "state"

    def test_state_root_cli_override(self, tmp_path):
        custom = tmp_path / "elsewhere"
        resolved = ai_review.resolve_state_root(custom, tmp_path)
        assert resolved == custom


# ---------------------------------------------------------------------------
# setup-project installer smoke test
# ---------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")
class TestSetupProjectInstall:
    def test_with_agnostic_installs_review_driver_package_and_assets(self, tmp_path):
        repo = tmp_path / "adopter"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)

        result = subprocess.run(
            [
                "bash",
                str(_REPO_ROOT / "scripts" / "setup-project.sh"),
                "--with-agnostic",
            ],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

        assert (repo / ".github" / "scripts" / "ai-review.py").is_file()
        assert (repo / ".github" / "scripts" / "ai_review" / "cli.py").is_file()
        assert (repo / ".github" / "scripts" / "requirements.txt").is_file()
        assert (repo / "docs" / "ai" / "config.yaml").is_file()
        assert (repo / "docs" / "ai" / "prompts" / "pass-1-best-practices.md").is_file()

        smoke = subprocess.run(
            [sys.executable, ".github/scripts/ai-review.py", "--depth=quick"],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        assert smoke.returncode == 0, smoke.stderr


# ---------------------------------------------------------------------------
# Config loading and validation
# ---------------------------------------------------------------------------


class TestConfigLoad:
    def _write(self, tmp_path: Path, body: str) -> Path:
        path = tmp_path / "config.yaml"
        path.write_text(body)
        return path

    def test_minimal_valid_config(self, tmp_path):
        path = self._write(tmp_path, MINIMAL_CONFIG_YAML)
        config = ai_review.load_config(path)
        assert config.schema_version == 1
        assert config.provider.default == "anthropic"
        assert config.provider.prompt_cache.static_ttl == "1h"
        assert config.models.default == "claude-sonnet-4-6"

    def test_pass_2_5_key_present_in_models(self, tmp_path):
        path = self._write(tmp_path, MINIMAL_CONFIG_YAML)
        config = ai_review.load_config(path)
        assert config.models.pass_["2.5"] == "claude-opus-4-7"

    def test_paranoid_depth_includes_pass_2_5(self, tmp_path):
        path = self._write(tmp_path, MINIMAL_CONFIG_YAML)
        config = ai_review.load_config(path)
        assert "2.5" in config.depths["paranoid"]

    def test_elevator_round_trip(self, tmp_path):
        path = self._write(tmp_path, MINIMAL_CONFIG_YAML)
        config = ai_review.load_config(path)
        assert len(config.elevators) == 1
        assert config.elevators[0].id == "auth"
        assert config.elevators[0].minimum_depth == "thorough"
        assert config.elevators[0].severity_floor == "high"

    def test_branch_modifier_round_trip(self, tmp_path):
        path = self._write(tmp_path, MINIMAL_CONFIG_YAML)
        config = ai_review.load_config(path)
        assert config.branch_modifiers["hotfix/*"].gate == "critical_only"
        assert config.branch_modifiers["hotfix/*"].require_hotfix_debt is True
        assert config.branch_modifiers["feature/*"].require_hotfix_debt is False

    def test_unsupported_schema_version_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace("schema_version: 1", "schema_version: 99")
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"schema_version"):
            ai_review.load_config(path)

    def test_unknown_depth_key_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML + "\n  ludicrous: [\"1\"]\n"
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"ludicrous|unknown depth"):
            ai_review.load_config(path)

    def test_unknown_pass_id_in_depths_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace(
            'quick: ["1"]', 'quick: ["1", "99"]'
        )
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"99|unknown pass"):
            ai_review.load_config(path)

    def test_bad_severity_floor_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace(
            "severity_floor: high", "severity_floor: catastrophic"
        )
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"severity_floor|catastrophic"):
            ai_review.load_config(path)

    def test_bad_minimum_depth_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace(
            "minimum_depth: thorough", "minimum_depth: nuclear"
        )
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"minimum_depth|nuclear"):
            ai_review.load_config(path)

    def test_bad_gate_mode_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace("gate: full", "gate: yolo", 1)
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"gate|yolo"):
            ai_review.load_config(path)

    def test_bad_provider_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace("default: anthropic", "default: openai", 1)
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"provider.default|openai"):
            ai_review.load_config(path)

    def test_bad_prompt_cache_static_ttl_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace("static_ttl: 1h", "static_ttl: 2h")
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"static_ttl|2h"):
            ai_review.load_config(path)

    def test_bad_prompt_cache_diff_mode_rejected(self, tmp_path):
        body = MINIMAL_CONFIG_YAML.replace("diff_cache: default", "diff_cache: forever")
        path = self._write(tmp_path, body)
        with pytest.raises(ValueError, match=r"diff_cache|forever"):
            ai_review.load_config(path)


# ---------------------------------------------------------------------------
# main() entrypoint smoke tests
# ---------------------------------------------------------------------------


class TestMainSmoke:
    def test_help_does_not_error(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            ai_review.main(["--help"])
        # argparse exits 0 on --help.
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "ai-review.py" in captured.out
        assert "--pass" in captured.out
        assert "--depth" in captured.out

    def test_pass_2_without_cold_returns_script_error(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        rc = ai_review.main(["--pass=2"])
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_cycle_in_non_git_directory_returns_script_error(self, tmp_path, monkeypatch):
        """Cycle mode now actually invokes git; without a git repo, base-ref
        resolution fails and main() exits with EXIT_SCRIPT_ERROR rather
        than the placeholder EXIT_OK it returned before A.2.6.

        A.2.6 supersedes the earlier placeholder smoke test: the cycle is
        now real, so the path-resolution-only smoke is exercised by the
        dedicated path tests below.
        """
        path = tmp_path / "templates" / "universal-docs" / "config.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(MINIMAL_CONFIG_YAML)
        prompts = tmp_path / "templates" / "universal-docs" / "prompts"
        prompts.mkdir(parents=True)
        monkeypatch.chdir(tmp_path)
        rc = ai_review.main([])
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_missing_prompts_dir_returns_script_error(self, tmp_path, monkeypatch):
        path = tmp_path / "templates" / "universal-docs" / "config.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(MINIMAL_CONFIG_YAML)
        monkeypatch.chdir(tmp_path)
        rc = ai_review.main([])
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_prompts_dir_override_must_exist(self, tmp_path, monkeypatch):
        path = tmp_path / "templates" / "universal-docs" / "config.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(MINIMAL_CONFIG_YAML)
        monkeypatch.chdir(tmp_path)
        rc = ai_review.main(["--prompts-dir", str(tmp_path / "missing-prompts")])
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_missing_config_returns_script_error(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        rc = ai_review.main([])
        assert rc == ai_review.EXIT_SCRIPT_ERROR


# ===========================================================================
# A.2.2 — Diff/base resolution, elevators, severity-floor normalization
# ===========================================================================


def _load_sample_config():
    return ai_review.load_config(SAMPLE_CONFIG_PATH)


def _fake_git_runner(responses):
    """Return a git_runner stub that maps arg tuples to canned stdout strings.

    `responses` is a dict where keys are tuples of git args (e.g.
    ("diff", "main...HEAD")) and values are either:
      - str:   stdout to return
      - Exception: raised when those args are invoked
    Unmatched args raise RuntimeError (not AssertionError) so the failure
    surfaces even when production code catches `except Exception`.
    """

    def _runner(args):
        key = tuple(args)
        if key not in responses:
            raise RuntimeError(f"unexpected git invocation: {key}")
        value = responses[key]
        if isinstance(value, Exception):
            raise value
        return value

    return _runner


def _called_process_error(args, returncode=128, stderr=""):
    """Build a CalledProcessError with stderr populated for diagnostic tests."""
    return subprocess.CalledProcessError(
        returncode=returncode, cmd=["git", *args], stderr=stderr
    )


# ---------------------------------------------------------------------------
# Base ref resolution
# ---------------------------------------------------------------------------


class TestBaseRefResolution:
    def test_cli_base_wins(self):
        env = {"GITHUB_BASE_REF": "develop"}
        runner = _fake_git_runner({})
        assert ai_review.resolve_base_ref("custom", env, runner) == "custom"

    def test_github_base_ref_when_no_cli(self):
        env = {"GITHUB_BASE_REF": "develop"}
        runner = _fake_git_runner({})
        assert ai_review.resolve_base_ref(None, env, runner) == "develop"

    def test_origin_head_when_no_env(self):
        env = {}
        runner = _fake_git_runner(
            {("symbolic-ref", "refs/remotes/origin/HEAD"): "refs/remotes/origin/main\n"}
        )
        assert ai_review.resolve_base_ref(None, env, runner) == "main"

    def test_fallback_to_main(self):
        env = {}
        err = subprocess.CalledProcessError(returncode=128, cmd=["git"])
        runner = _fake_git_runner(
            {("symbolic-ref", "refs/remotes/origin/HEAD"): err}
        )
        assert ai_review.resolve_base_ref(None, env, runner) == "main"

    def test_normalize_local_ref(self):
        runner = _fake_git_runner({("rev-parse", "--verify", "main"): "abc123\n"})
        assert ai_review.normalize_base_ref("main", runner) == "main"

    def test_normalize_origin_fallback(self):
        err = subprocess.CalledProcessError(returncode=128, cmd=["git"])
        runner = _fake_git_runner(
            {
                ("rev-parse", "--verify", "develop"): err,
                ("rev-parse", "--verify", "origin/develop"): "def456\n",
            }
        )
        assert ai_review.normalize_base_ref("develop", runner) == "origin/develop"

    def test_normalize_unresolvable_raises_after_fetch_attempt(self):
        """When neither local nor origin/<base> exists, the function attempts a
        fetch and then retries the origin lookup before giving up.
        """
        err = _called_process_error(
            ("rev-parse", "--verify", "ghost"),
            stderr="fatal: Needed a single revision\nghost is unknown\n",
        )
        runner = _fake_git_runner(
            {
                ("rev-parse", "--verify", "ghost"): err,
                ("rev-parse", "--verify", "origin/ghost"): err,
                ("fetch", "origin", "ghost"): err,  # fetch also fails
            }
        )
        with pytest.raises(ValueError, match=r"not resolvable.*git stderr"):
            ai_review.normalize_base_ref("ghost", runner)

    def test_normalize_succeeds_via_fetch_retry(self):
        """Shallow CI clones: origin/<base> missing initially but appears after fetch."""
        err = _called_process_error(("rev-parse", "--verify", "main"))
        verify_calls = {"count": 0}

        def runner(args):
            key = tuple(args)
            if key == ("rev-parse", "--verify", "main"):
                raise err
            if key == ("fetch", "origin", "main"):
                return ""
            if key == ("rev-parse", "--verify", "origin/main"):
                verify_calls["count"] += 1
                if verify_calls["count"] == 1:
                    # First call (before fetch) — origin/main missing
                    raise err
                # Second call (after fetch) — origin/main now exists
                return "abc123\n"
            raise RuntimeError(f"unexpected git invocation: {key}")

        assert ai_review.normalize_base_ref("main", runner) == "origin/main"
        assert verify_calls["count"] == 2

    def test_normalize_rejects_dash_prefix(self):
        with pytest.raises(ValueError, match=r"must not start with '-'"):
            ai_review.normalize_base_ref("-foo", _fake_git_runner({}))

    def test_normalize_rejects_empty_base(self):
        with pytest.raises(ValueError, match=r"must be non-empty"):
            ai_review.normalize_base_ref("", _fake_git_runner({}))

    def test_normalize_error_includes_stderr(self):
        err = _called_process_error(
            ("rev-parse", "--verify", "ghost"),
            stderr="fatal: bad revision 'ghost'",
        )
        runner = _fake_git_runner(
            {
                ("rev-parse", "--verify", "ghost"): err,
                ("rev-parse", "--verify", "origin/ghost"): err,
                ("fetch", "origin", "ghost"): err,
            }
        )
        with pytest.raises(ValueError, match=r"bad revision 'ghost'"):
            ai_review.normalize_base_ref("ghost", runner)

    def test_resolve_base_ref_logs_stderr_on_symbolic_ref_failure(self, caplog):
        env = {}
        err = _called_process_error(
            ("symbolic-ref", "refs/remotes/origin/HEAD"),
            stderr="fatal: ref refs/remotes/origin/HEAD is not a symbolic ref",
        )
        runner = _fake_git_runner(
            {("symbolic-ref", "refs/remotes/origin/HEAD"): err}
        )
        with caplog.at_level("DEBUG", logger="root"):
            assert ai_review.resolve_base_ref(None, env, runner) == "main"
        assert any(
            "not a symbolic ref" in r.getMessage() for r in caplog.records
        ), "expected stderr surfaced in DEBUG log"


# ---------------------------------------------------------------------------
# Diff and changed-files extraction
# ---------------------------------------------------------------------------


class TestDiffAndChangedFiles:
    def test_get_diff_returns_text_and_size(self):
        raw = SAMPLE_DIFF_PATH.read_text()
        runner = _fake_git_runner({("diff", "main...HEAD"): raw})
        truncated, original = ai_review.get_diff("main", runner)
        assert truncated == raw
        assert original == len(raw)

    def test_get_diff_truncates(self):
        oversized = "x" * (ai_review.DIFF_TRUNCATION_CHARS + 5_000)
        runner = _fake_git_runner({("diff", "main...HEAD"): oversized})
        truncated, original = ai_review.get_diff("main", runner)
        assert len(truncated) == ai_review.DIFF_TRUNCATION_CHARS
        assert original == len(oversized)
        assert original > len(truncated)

    def test_get_diff_logs_warning_on_truncation(self, caplog):
        oversized = "x" * (ai_review.DIFF_TRUNCATION_CHARS + 1_000)
        runner = _fake_git_runner({("diff", "main...HEAD"): oversized})
        with caplog.at_level("WARNING", logger="root"):
            ai_review.get_diff("main", runner)
        warnings = [r for r in caplog.records if r.levelname == "WARNING"]
        assert any("truncated" in r.getMessage() for r in warnings), (
            f"expected a truncation warning, got: {[r.getMessage() for r in warnings]}"
        )

    def test_get_diff_no_warning_when_under_cap(self, caplog):
        runner = _fake_git_runner({("diff", "main...HEAD"): "small diff\n"})
        with caplog.at_level("WARNING", logger="root"):
            ai_review.get_diff("main", runner)
        warnings = [r for r in caplog.records if r.levelname == "WARNING"]
        assert warnings == []

    def test_get_changed_files_parses_name_status(self):
        runner = _fake_git_runner(
            {
                ("diff", "--name-status", "main...HEAD"): (
                    "M\tsrc/auth/login.go\n"
                    "A\tmigrations/0042_user_email_unique.sql\n"
                    "M\tgo.mod\n"
                    "M\tREADME.md\n"
                    "\n"
                ),
            }
        )
        files = ai_review.get_changed_files("main", runner)
        assert [(cf.path, cf.status, cf.old_path) for cf in files] == [
            ("src/auth/login.go", "M", None),
            ("migrations/0042_user_email_unique.sql", "A", None),
            ("go.mod", "M", None),
            ("README.md", "M", None),
        ]

    def test_get_changed_files_handles_rename(self):
        runner = _fake_git_runner(
            {
                ("diff", "--name-status", "main...HEAD"): (
                    "R100\tsrc/auth/login.go\tsrc/auth/authenticate.go\n"
                ),
            }
        )
        files = ai_review.get_changed_files("main", runner)
        assert len(files) == 1
        assert files[0].path == "src/auth/authenticate.go"
        assert files[0].old_path == "src/auth/login.go"
        assert files[0].status == "R"
        assert files[0].similarity == 100

    def test_get_changed_files_handles_delete(self):
        runner = _fake_git_runner(
            {
                ("diff", "--name-status", "main...HEAD"): (
                    "D\tsrc/auth/legacy.go\n"
                    "A\tsrc/auth/replacement.go\n"
                ),
            }
        )
        files = ai_review.get_changed_files("main", runner)
        assert [(cf.path, cf.status) for cf in files] == [
            ("src/auth/legacy.go", "D"),
            ("src/auth/replacement.go", "A"),
        ]

    def test_get_changed_files_handles_copy(self):
        runner = _fake_git_runner(
            {
                ("diff", "--name-status", "main...HEAD"): (
                    "C75\tsrc/auth/login.go\tsrc/auth/login_v2.go\n"
                ),
            }
        )
        files = ai_review.get_changed_files("main", runner)
        assert files[0].path == "src/auth/login_v2.go"
        assert files[0].old_path == "src/auth/login.go"
        assert files[0].status == "C"
        assert files[0].similarity == 75

    def test_get_changed_files_skips_malformed_lines(self, caplog):
        runner = _fake_git_runner(
            {
                ("diff", "--name-status", "main...HEAD"): (
                    "M\tsrc/auth/login.go\n"
                    "R50\tonly-one-tab\n"  # malformed rename (only one path)
                    "M\tgo.mod\n"
                ),
            }
        )
        with caplog.at_level("WARNING", logger="root"):
            files = ai_review.get_changed_files("main", runner)
        assert [cf.path for cf in files] == ["src/auth/login.go", "go.mod"]
        assert any("malformed" in r.getMessage() for r in caplog.records)

    def test_changed_file_iter_paths(self):
        m = ai_review.ChangedFile(path="src/x.go", status="M")
        r = ai_review.ChangedFile(
            path="src/new.go", status="R", old_path="src/old.go", similarity=100
        )
        assert m.iter_paths() == ("src/x.go",)
        assert r.iter_paths() == ("src/new.go", "src/old.go")

    def test_hash_diff_is_stable_and_distinct(self):
        a = ai_review.hash_diff("hello")
        b = ai_review.hash_diff("hello")
        c = ai_review.hash_diff("hello!")
        assert a == b
        assert a != c
        # sha256 produces 64 hex chars
        assert len(a) == 64

    def test_hash_diff_is_post_truncation(self):
        long_diff = "x" * (ai_review.DIFF_TRUNCATION_CHARS + 100)
        runner = _fake_git_runner({("diff", "main...HEAD"): long_diff})
        truncated, _ = ai_review.get_diff("main", runner)
        digest = ai_review.hash_diff(truncated)
        # Hashing the un-truncated input would produce a different digest.
        assert digest != ai_review.hash_diff(long_diff)


# ---------------------------------------------------------------------------
# Path matching
# ---------------------------------------------------------------------------


class TestPathMatching:
    @pytest.mark.parametrize(
        ("file_path", "rule_path", "expected"),
        [
            # exact filename
            ("go.mod", "go.mod", True),
            ("go.sum", "go.mod", False),
            ("vendor/go.mod", "go.mod", False),
            # directory prefix
            ("src/auth/login.go", "src/auth/", True),
            ("src/auth/", "src/auth/", True),
            ("src/auth", "src/auth/", False),
            ("src/billing/login.go", "src/auth/", False),
            ("src/auth/sub/dir/file.go", "src/auth/", True),
            # fnmatch glob
            (".github/workflows/ci.yml", ".github/workflows/*.yml", True),
            (".github/workflows/ci.yaml", ".github/workflows/*.yml", False),
            (".github/workflows/sub/ci.yml", ".github/workflows/*.yml", True),
        ],
    )
    def test_is_file_match(self, file_path, rule_path, expected):
        assert ai_review.is_file_match(file_path, rule_path) is expected


# ---------------------------------------------------------------------------
# Elevator matching against changed files
# ---------------------------------------------------------------------------


def _files(*specs):
    """Build a list of ChangedFile, accepting either `path` (M default) or
    `(path, status)` tuples, or `(path, status, old_path)` for renames.
    """
    out = []
    for spec in specs:
        if isinstance(spec, str):
            out.append(ai_review.ChangedFile(path=spec, status="M"))
        elif len(spec) == 2:
            out.append(ai_review.ChangedFile(path=spec[0], status=spec[1]))
        else:
            out.append(
                ai_review.ChangedFile(
                    path=spec[0], status=spec[1], old_path=spec[2]
                )
            )
    return out


class TestElevatorMatching:
    def test_match_elevators_picks_correct_rules(self):
        config = _load_sample_config()
        changed = _files(
            "src/auth/login.go",
            "migrations/0042_user_email_unique.sql",
            "go.mod",
            "README.md",
        )
        matches = ai_review.match_elevators(changed, config.elevators)
        matched_ids = sorted(m.rule.id for m in matches)
        assert matched_ids == ["auth", "dependencies", "migrations"]

    def test_match_elevators_returns_empty_when_no_overlap(self):
        config = _load_sample_config()
        changed = _files("docs/architecture/overview.md", "README.md")
        assert ai_review.match_elevators(changed, config.elevators) == []

    def test_match_elevators_captures_matched_files(self):
        config = _load_sample_config()
        changed = _files("src/auth/login.go", "src/auth/session.go", "go.mod")
        matches = {m.rule.id: m for m in ai_review.match_elevators(changed, config.elevators)}
        assert {cf.path for cf in matches["auth"].matched_files} == {
            "src/auth/login.go",
            "src/auth/session.go",
        }
        assert [cf.path for cf in matches["dependencies"].matched_files] == ["go.mod"]

    def test_glob_elevator_matches(self):
        config = _load_sample_config()
        changed = _files(".github/workflows/ci.yml", ".github/workflows/release.yml")
        matches = ai_review.match_elevators(changed, config.elevators)
        assert any(m.rule.id == "workflows" for m in matches)

    def test_match_elevators_fires_on_rename_source_path(self):
        """A rename out of an elevator-watched directory still triggers the
        elevator on the source path. The destination is unrelated, so without
        considering the source the elevator would silently miss the change.
        """
        config = _load_sample_config()
        changed = _files(
            ("lib/auth/login.go", "R", "src/auth/login.go"),
        )
        matches = ai_review.match_elevators(changed, config.elevators)
        assert any(m.rule.id == "auth" for m in matches)

    def test_match_elevators_fires_on_deleted_file(self):
        """Deleting a security-critical file is itself a security-relevant
        change. The elevator should fire on the deleted path.
        """
        config = _load_sample_config()
        changed = _files(("src/auth/critical.go", "D"))
        matches = ai_review.match_elevators(changed, config.elevators)
        assert any(m.rule.id == "auth" for m in matches)


# ---------------------------------------------------------------------------
# Depth ranking and minimum-depth calculation
# ---------------------------------------------------------------------------


class TestDepthFloor:
    @pytest.mark.parametrize(
        ("lower", "higher"),
        [
            ("quick", "standard"),
            ("standard", "thorough"),
            ("thorough", "paranoid"),
        ],
    )
    def test_depth_rank_ordering(self, lower, higher):
        assert ai_review.depth_rank(lower) < ai_review.depth_rank(higher)

    def test_depth_rank_unknown_raises(self):
        with pytest.raises(ValueError, match=r"unknown depth"):
            ai_review.depth_rank("ludicrous")

    def test_minimum_depth_none_when_no_matches(self):
        assert ai_review.minimum_depth_from_matches([]) is None

    def test_minimum_depth_picks_highest_floor(self):
        config = _load_sample_config()
        # auth (thorough), dependencies (standard) -> floor is thorough
        changed = _files("src/auth/login.go", "go.mod")
        matches = ai_review.match_elevators(changed, config.elevators)
        assert ai_review.minimum_depth_from_matches(matches) == "thorough"

    def test_minimum_depth_picks_paranoid_when_payments_touched(self):
        config = _load_sample_config()
        changed = _files("src/payments/charge.go", "go.mod")
        matches = ai_review.match_elevators(changed, config.elevators)
        assert ai_review.minimum_depth_from_matches(matches) == "paranoid"


# ---------------------------------------------------------------------------
# Severity-floor normalization
# ---------------------------------------------------------------------------


def _make_finding(**overrides) -> ai_review.Finding:  # type: ignore[name-defined]
    defaults = {
        "id": "BP-001",
        "severity": "medium",
        "category": "security",
        "file": "src/auth/login.go",
        "line": 10,
        "claim": "example",
        "evidence": "evidence",
        "why_it_matters": "reason",
        "confidence": "medium",
    }
    defaults.update(overrides)
    defaults.setdefault("pass", "best-practices")
    return ai_review.Finding(**defaults)


class TestSeverityFloorNormalization:
    def test_severity_rank_ordering(self):
        assert ai_review.severity_rank("low") < ai_review.severity_rank("medium")
        assert ai_review.severity_rank("medium") < ai_review.severity_rank("high")
        assert ai_review.severity_rank("high") < ai_review.severity_rank("critical")

    def test_no_match_is_noop(self):
        config = _load_sample_config()
        finding = _make_finding(file="docs/overview.md", severity="medium")
        changed = _files("docs/overview.md")
        matches = ai_review.match_elevators(changed, config.elevators)
        out = ai_review.apply_severity_floor(finding, matches)
        assert out is finding  # exact same object — no-op short-circuit
        assert out.normalization is None

    def test_already_above_floor_is_noop(self):
        config = _load_sample_config()
        # auth elevator floor is "high"; this finding is already "critical"
        finding = _make_finding(file="src/auth/login.go", severity="critical")
        changed = _files("src/auth/login.go")
        matches = ai_review.match_elevators(changed, config.elevators)
        out = ai_review.apply_severity_floor(finding, matches)
        assert out.severity == "critical"
        assert out.normalization is None

    def test_upgrade_records_normalization(self):
        config = _load_sample_config()
        finding = _make_finding(file="src/auth/login.go", severity="medium")
        changed = _files("src/auth/login.go")
        matches = ai_review.match_elevators(changed, config.elevators)
        out = ai_review.apply_severity_floor(finding, matches)
        assert out.severity == "high"
        assert out.normalization is not None
        assert out.normalization.original_severity == "medium"
        assert out.normalization.elevator_applied is True
        assert out.normalization.elevator_rule_id == "auth"
        assert out.normalization.severity_floor == "high"
        assert "src/auth/login.go" in out.normalization.reason

    def test_rename_destination_gets_source_path_floor(self):
        """A rename out of an elevator path must keep the floor on the destination.

        match_elevators records the source path for depth selection; severity
        normalization must carry that context through to findings on the new
        filename as well.
        """
        config = _load_sample_config()
        finding = _make_finding(file="lib/auth/login.go", severity="medium")
        changed = _files(("lib/auth/login.go", "R", "src/auth/login.go"))
        matches = ai_review.match_elevators(changed, config.elevators)

        out = ai_review.apply_severity_floor(finding, matches)

        assert out.severity == "high"
        assert out.normalization is not None
        assert out.normalization.elevator_rule_id == "auth"

    def test_picks_highest_applicable_floor(self):
        config = _load_sample_config()
        # payments elevator floor is "critical"; auth would be "high".
        # File is under payments only, so floor is "critical".
        finding = _make_finding(file="src/payments/charge.go", severity="low")
        changed = _files("src/payments/charge.go")
        matches = ai_review.match_elevators(changed, config.elevators)
        out = ai_review.apply_severity_floor(finding, matches)
        assert out.severity == "critical"
        assert out.normalization.elevator_rule_id == "payments"

    def test_finding_unrelated_to_elevator_paths_is_noop(self):
        """A finding whose file does not match any matched rule is not raised.

        Even if other files in the diff triggered elevators, a finding on an
        unrelated file should be left alone.
        """
        config = _load_sample_config()
        finding = _make_finding(file="docs/overview.md", severity="medium")
        changed = _files("src/auth/login.go", "docs/overview.md")
        matches = ai_review.match_elevators(changed, config.elevators)
        out = ai_review.apply_severity_floor(finding, matches)
        assert out is finding
        assert out.normalization is None

    def test_idempotent_on_already_normalized(self):
        """Re-applying severity floor to a pre-normalized finding is a no-op.

        Protects against a regression that would re-derive `normalization` on
        every call and lose the audit trail of the original upgrade.
        """
        config = _load_sample_config()
        finding = _make_finding(
            file="src/auth/login.go",
            severity="medium",
        )
        changed = _files("src/auth/login.go")
        matches = ai_review.match_elevators(changed, config.elevators)
        # First pass: upgrade medium -> high with normalization metadata.
        first = ai_review.apply_severity_floor(finding, matches)
        assert first.severity == "high"
        assert first.normalization is not None
        assert first.normalization.original_severity == "medium"
        # Second pass on the already-normalized finding: no-op, metadata preserved.
        second = ai_review.apply_severity_floor(first, matches)
        assert second is first
        assert second.normalization is first.normalization
        assert second.normalization.original_severity == "medium"


# ---------------------------------------------------------------------------
# Branch modifier matching
# ---------------------------------------------------------------------------


class TestBranchModifierMatching:
    def test_feature_branch(self):
        config = _load_sample_config()
        pattern, mod = ai_review.match_branch_modifier(
            "feature/new-thing", config.branch_modifiers
        )
        assert pattern == "feature/*"
        assert mod.gate == "full"

    def test_hotfix_branch_carries_debt_flag(self):
        config = _load_sample_config()
        pattern, mod = ai_review.match_branch_modifier(
            "hotfix/urgent-fix", config.branch_modifiers
        )
        assert pattern == "hotfix/*"
        assert mod.gate == "critical_only"
        assert mod.require_hotfix_debt is True

    def test_release_branch(self):
        config = _load_sample_config()
        pattern, mod = ai_review.match_branch_modifier(
            "release/2026-Q2", config.branch_modifiers
        )
        assert pattern == "release/*"
        assert mod.gate == "strict_medium_blocks"

    def test_unknown_branch_falls_back_to_star(self):
        config = _load_sample_config()
        pattern, mod = ai_review.match_branch_modifier(
            "ad-hoc-branch", config.branch_modifiers
        )
        assert pattern == "*"
        assert mod.gate == "full"

    def test_no_star_no_match_raises(self):
        modifiers = {"hotfix/*": ai_review.BranchModifier(gate="critical_only")}
        with pytest.raises(KeyError, match=r"no branch modifier"):
            ai_review.match_branch_modifier("feature/abc", modifiers)

    def test_first_pattern_wins_when_multiple_match(self):
        """When two patterns both match, the first one in insertion order wins.

        Documented in `match_branch_modifier`'s docstring; this test pins the
        behavior so silent reordering would surface as a test failure.
        """
        modifiers = {
            "feature/*": ai_review.BranchModifier(gate="full"),
            "feature/legacy/*": ai_review.BranchModifier(
                gate="advisory_only"
            ),
        }
        pattern, mod = ai_review.match_branch_modifier(
            "feature/legacy/abc", modifiers
        )
        assert pattern == "feature/*"
        assert mod.gate == "full"

        # Reverse order: more-specific pattern declared first now wins.
        modifiers_reordered = {
            "feature/legacy/*": ai_review.BranchModifier(gate="advisory_only"),
            "feature/*": ai_review.BranchModifier(gate="full"),
        }
        pattern, mod = ai_review.match_branch_modifier(
            "feature/legacy/abc", modifiers_reordered
        )
        assert pattern == "feature/legacy/*"
        assert mod.gate == "advisory_only"


# ---------------------------------------------------------------------------
# Finding model field validators (cover beyond severity floor)
# ---------------------------------------------------------------------------


class TestFindingModel:
    def test_minimal_finding_round_trip(self):
        f = _make_finding()
        # pass_ is reachable via alias
        d = f.model_dump(by_alias=True)
        assert d["pass"] == "best-practices"
        assert d["severity"] == "medium"

    def test_bad_pass_name_rejected(self):
        with pytest.raises(ValueError, match=r"Finding.pass"):
            _make_finding(**{"pass": "not-a-pass"})

    def test_bad_severity_rejected(self):
        with pytest.raises(ValueError, match=r"Finding.severity"):
            _make_finding(severity="catastrophic")

    def test_bad_confidence_rejected(self):
        with pytest.raises(ValueError, match=r"Finding.confidence"):
            _make_finding(confidence="absolute")

    def test_bad_status_rejected(self):
        with pytest.raises(ValueError, match=r"Finding.status"):
            _make_finding(status="pending-forever")

    def test_bad_steelman_verdict_rejected(self):
        with pytest.raises(ValueError, match=r"Finding.steelman_verdict"):
            _make_finding(steelman_verdict="maybe")

    @pytest.mark.parametrize(
        ("valid_id", "pass_name"),
        [
            ("BP-001", "best-practices"),
            ("BP-999", "best-practices"),
            ("ADV-042", "adversarial"),
            ("SEC-003", "adversarial-security"),
            ("DEF-001", "defender"),
        ],
    )
    def test_well_formed_id_accepted(self, valid_id, pass_name):
        f = _make_finding(id=valid_id, **{"pass": pass_name})
        assert f.id == valid_id

    @pytest.mark.parametrize(
        "bad_id",
        [
            "",                # empty
            "BP-1",            # too few digits
            "BP-1000",         # too many digits
            "bp-001",          # lowercase prefix
            "TEST-001",        # unknown prefix
            "BP_001",          # underscore instead of hyphen
            "BP-001 ",         # trailing whitespace
            " BP-001",         # leading whitespace
            "BP-001-extra",    # trailing garbage
            "BPADV-001",       # malformed prefix
            "SYN-007",         # pass 4 writes synthesis/gate files, not findings
        ],
    )
    def test_malformed_id_rejected(self, bad_id):
        with pytest.raises(ValueError, match=r"Finding.id must match"):
            _make_finding(id=bad_id)

    @pytest.mark.parametrize("bad_line", [0, -1, -100])
    def test_line_must_be_positive(self, bad_line):
        with pytest.raises(ValueError, match=r"greater than 0"):
            _make_finding(line=bad_line)

    def test_line_end_must_be_positive(self):
        with pytest.raises(ValueError, match=r"greater than 0"):
            _make_finding(line=5, line_end=0)

    def test_line_end_must_be_ge_line(self):
        with pytest.raises(ValueError, match=r"line_end .* must be >= line"):
            _make_finding(line=10, line_end=5)

    def test_line_end_equal_to_line_ok(self):
        f = _make_finding(line=10, line_end=10)
        assert f.line_end == 10

    def test_line_end_omitted_ok(self):
        f = _make_finding(line=10)
        assert f.line_end is None


# ---------------------------------------------------------------------------
# Elevator config validators (ADV-A.2.2-004)
# ---------------------------------------------------------------------------


class TestElevatorPathValidation:
    """Directory-shaped paths missing a trailing slash must be rejected at
    config-load time, not silently zero-match at runtime.
    """

    def _config_with_paths(self, paths_yaml: str) -> str:
        base = MINIMAL_CONFIG_YAML
        # Replace the auth elevator's paths line for this test.
        return base.replace('paths: ["src/auth/"]', f"paths: {paths_yaml}")

    def test_directory_without_trailing_slash_rejected(self, tmp_path):
        body = self._config_with_paths('["src/auth"]')
        path = tmp_path / "config.yaml"
        path.write_text(body)
        with pytest.raises(ValueError, match=r"trailing '/'"):
            ai_review.load_config(path)

    def test_directory_with_trailing_slash_accepted(self, tmp_path):
        body = self._config_with_paths('["src/auth/"]')
        path = tmp_path / "config.yaml"
        path.write_text(body)
        config = ai_review.load_config(path)
        assert config.elevators[0].paths == ["src/auth/"]

    def test_exact_file_path_with_extension_accepted(self, tmp_path):
        body = self._config_with_paths('["src/auth/login.go"]')
        path = tmp_path / "config.yaml"
        path.write_text(body)
        config = ai_review.load_config(path)
        assert config.elevators[0].paths == ["src/auth/login.go"]

    def test_top_level_filename_accepted(self, tmp_path):
        body = self._config_with_paths('["go.mod"]')
        path = tmp_path / "config.yaml"
        path.write_text(body)
        config = ai_review.load_config(path)
        assert config.elevators[0].paths == ["go.mod"]

    def test_glob_path_accepted(self, tmp_path):
        body = self._config_with_paths('[".github/workflows/*.yml"]')
        path = tmp_path / "config.yaml"
        path.write_text(body)
        config = ai_review.load_config(path)
        assert config.elevators[0].paths == [".github/workflows/*.yml"]

    def test_empty_path_rejected(self, tmp_path):
        body = self._config_with_paths('[""]')
        path = tmp_path / "config.yaml"
        path.write_text(body)
        with pytest.raises(ValueError, match=r"non-empty"):
            ai_review.load_config(path)


# ---------------------------------------------------------------------------
# YAML chain test for branch modifier ordering (ADV-A.2.2-013)
# ---------------------------------------------------------------------------


class TestBranchModifierYamlOrder:
    """Pin the YAML -> PyYAML -> Pydantic -> match_branch_modifier chain so a
    dependency upgrade that reorders dict keys would fail this test loudly.
    """

    def test_yaml_insertion_order_drives_match_precedence(self, tmp_path):
        # Write YAML with the more-specific pattern declared FIRST.
        body = MINIMAL_CONFIG_YAML.replace(
            '"feature/*":\n    gate: full',
            '"feature/legacy/*":\n    gate: advisory_only\n  "feature/*":\n    gate: full',
        )
        path = tmp_path / "config.yaml"
        path.write_text(body)
        config = ai_review.load_config(path)
        pattern, mod = ai_review.match_branch_modifier(
            "feature/legacy/abc", config.branch_modifiers
        )
        assert pattern == "feature/legacy/*"
        assert mod.gate == "advisory_only"

    def test_yaml_general_first_means_general_wins(self, tmp_path):
        """Inverse: declaring the general pattern first means it wins, demonstrating
        order-dependence and the documented first-match-wins contract.
        """
        path = tmp_path / "config.yaml"
        path.write_text(MINIMAL_CONFIG_YAML)
        config = ai_review.load_config(path)
        # MINIMAL_CONFIG_YAML has "feature/*" before "*". feature/legacy/abc matches
        # feature/* first.
        pattern, _mod = ai_review.match_branch_modifier(
            "feature/legacy/abc", config.branch_modifiers
        )
        assert pattern == "feature/*"


# ---------------------------------------------------------------------------
# Integration test: real git subprocess (ADV-A.2.2-012)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")
class TestRealGitIntegration:
    """One end-to-end test against the actual `git` binary to confirm the
    subprocess plumbing (`_run_git` + UTF-8 encoding + check=True) actually
    works. All other A.2.2 tests use the injectable git_runner stub; this
    sanity check exists because the stub could be perfectly correct while
    the real subprocess invocation is broken.
    """

    @staticmethod
    def _init_repo(repo: Path) -> None:
        run = lambda *args: subprocess.run(  # noqa: E731
            args, cwd=repo, check=True, capture_output=True, text=True,
            encoding="utf-8",
        )
        run("git", "init", "-q", "-b", "main")
        run("git", "config", "user.email", "test@example.com")
        run("git", "config", "user.name", "Test")
        run("git", "config", "commit.gpgsign", "false")

    @staticmethod
    def _commit_all(repo: Path, message: str) -> None:
        subprocess.run(
            ["git", "add", "-A"], cwd=repo, check=True, capture_output=True,
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "commit", "-q", "-m", message],
            cwd=repo, check=True, capture_output=True, encoding="utf-8",
        )

    def test_real_git_diff_against_base_commit(self, tmp_path, monkeypatch):
        repo = tmp_path / "real-repo"
        repo.mkdir()
        self._init_repo(repo)
        # Base commit on main.
        (repo / "hello.txt").write_text("hello\n", encoding="utf-8")
        self._commit_all(repo, "base")
        # Move forward with the changes we want to review.
        (repo / "hello.txt").write_text("hello world\n", encoding="utf-8")
        (repo / "src" / "auth").mkdir(parents=True)
        (repo / "src" / "auth" / "login.go").write_text(
            "package auth\n", encoding="utf-8"
        )
        self._commit_all(repo, "head")

        monkeypatch.chdir(repo)
        # Diff HEAD against the prior commit using triple-dot (matches the script).
        diff, original_size = ai_review.get_diff("HEAD~1", ai_review._run_git)
        assert "hello world" in diff
        assert "src/auth/login.go" in diff
        assert original_size == len(diff)

        changes = ai_review.get_changed_files("HEAD~1", ai_review._run_git)
        statuses = {cf.path: cf.status for cf in changes}
        assert statuses["hello.txt"] == "M"
        assert statuses["src/auth/login.go"] == "A"

    def test_real_git_diff_with_utf8_content(self, tmp_path, monkeypatch):
        """Non-ASCII content must not crash `_run_git` regardless of locale.

        This is the regression test for ADV-A.2.2-001: the script must decode
        git output as UTF-8 with replacement, not fall back to the system
        encoding.
        """
        repo = tmp_path / "utf8-repo"
        repo.mkdir()
        self._init_repo(repo)
        (repo / "greet.txt").write_text("hello\n", encoding="utf-8")
        self._commit_all(repo, "base")
        (repo / "greet.txt").write_text(
            "你好世界 — Καλημέρα — привет мир — مرحبا — 🌍\n",
            encoding="utf-8",
        )
        self._commit_all(repo, "head")
        monkeypatch.chdir(repo)
        # Force locale to POSIX so the test exposes the encoding bug if it returns.
        monkeypatch.setenv("LC_ALL", "C")
        monkeypatch.setenv("LANG", "C")
        diff, _ = ai_review.get_diff("HEAD~1", ai_review._run_git)
        # The diff must contain the UTF-8 content. Without the encoding fix in
        # `_run_git`, this assertion (or the call itself) would fail on a
        # POSIX-locale system.
        assert "你好世界" in diff or "Καλημέρα" in diff or "🌍" in diff, (
            f"expected non-ASCII content in diff, got: {diff!r}"
        )


# ===========================================================================
# A.2.3 — Anthropic tool-use client, prompt caching, tool-use schemas
# ===========================================================================


# ---------------------------------------------------------------------------
# Tool-use I/O schemas (Triage, FindingsFile subclasses, SynthesisDraft)
# ---------------------------------------------------------------------------


class TestTriageSchema:
    def test_minimal_round_trip(self):
        t = ai_review.Triage(
            recommended_depth="thorough",
            reasoning="Touches auth and migrations.",
        )
        assert t.schema_version == 1
        assert t.recommended_depth == "thorough"
        assert t.risk_signals == []

    def test_unknown_depth_rejected(self):
        with pytest.raises(ValueError, match=r"recommended_depth"):
            ai_review.Triage(
                recommended_depth="ludicrous", reasoning="x"
            )

    def test_schema_version_must_be_1(self):
        with pytest.raises(ValueError, match=r"schema_version"):
            ai_review.Triage(
                schema_version=2,
                recommended_depth="quick",
                reasoning="x",
            )

    def test_json_schema_generation(self):
        schema = ai_review.tool_input_schema(ai_review.Triage)
        assert schema["type"] == "object"
        assert "recommended_depth" in schema["properties"]
        assert "reasoning" in schema["properties"]


class TestFindingsFileSchemas:
    def test_empty_findings_file(self):
        f = ai_review.Pass1Findings()
        assert f.findings == []
        assert f.schema_version == 1

    def test_round_trip_with_finding(self):
        finding_dict = {
            "id": "BP-001",
            "pass": "best-practices",
            "severity": "high",
            "category": "security",
            "file": "src/auth/login.go",
            "line": 42,
            "claim": "test",
            "confidence": "high",
        }
        f = ai_review.Pass1Findings.model_validate({"findings": [finding_dict]})
        assert len(f.findings) == 1
        assert f.findings[0].id == "BP-001"

    def test_pass25_findings_schema(self):
        f = ai_review.Pass25Findings.model_validate(
            {
                "findings": [
                    {
                        "id": "SEC-007",
                        "pass": "adversarial-security",
                        "severity": "critical",
                        "category": "security",
                        "file": "src/auth/session.go",
                        "line": 91,
                        "claim": "Timing attack on token compare",
                        "confidence": "high",
                    }
                ]
            }
        )
        assert f.findings[0].id == "SEC-007"
        assert f.findings[0].pass_ == "adversarial-security"

    def test_subclasses_inherit_schema(self):
        for cls in (
            ai_review.Pass1Findings,
            ai_review.Pass2Findings,
            ai_review.Pass25Findings,
            ai_review.Pass3Findings,
        ):
            inst = cls()
            assert inst.findings == []


class TestPassFindingsInvariants:
    """A.2.4: per-pass FindingsFile subclasses enforce pass/id consistency."""

    def _finding(self, **overrides):
        defaults = {
            "id": "BP-001",
            "severity": "high",
            "category": "security",
            "file": "src/auth/login.go",
            "line": 10,
            "claim": "x",
            "confidence": "medium",
        }
        defaults.setdefault("pass", "best-practices")
        defaults.update(overrides)
        return ai_review.Finding(**defaults)

    def test_pass1_rejects_wrong_pass_name(self):
        bad = self._finding(id="BP-002", **{"pass": "adversarial"})
        with pytest.raises(ValueError, match=r"Pass1Findings.findings.*pass"):
            ai_review.Pass1Findings(findings=[bad])

    def test_pass1_rejects_wrong_id_prefix(self):
        bad = self._finding(id="ADV-002", **{"pass": "best-practices"})
        with pytest.raises(ValueError, match=r"Pass1Findings.findings.*expected prefix"):
            ai_review.Pass1Findings(findings=[bad])

    def test_pass1_accepts_well_formed_finding(self):
        ok = self._finding(id="BP-007", **{"pass": "best-practices"})
        f = ai_review.Pass1Findings(findings=[ok])
        assert len(f.findings) == 1

    def test_pass2_rejects_bp_finding(self):
        bad = self._finding(id="BP-002", **{"pass": "best-practices"})
        with pytest.raises(ValueError, match=r"Pass2Findings"):
            ai_review.Pass2Findings(findings=[bad])

    def test_pass2_accepts_adv_finding(self):
        ok = self._finding(id="ADV-007", **{"pass": "adversarial"})
        f = ai_review.Pass2Findings(findings=[ok])
        assert f.findings[0].pass_ == "adversarial"

    def test_pass25_requires_sec_prefix(self):
        ok = self._finding(id="SEC-003", **{"pass": "adversarial-security"})
        ai_review.Pass25Findings(findings=[ok])
        bad_prefix = self._finding(
            id="ADV-003", **{"pass": "adversarial-security"}
        )
        with pytest.raises(ValueError, match=r"Pass25Findings.*prefix"):
            ai_review.Pass25Findings(findings=[bad_prefix])
        bad_pass = self._finding(
            id="SEC-003", **{"pass": "adversarial"}
        )
        with pytest.raises(ValueError, match=r"Pass25Findings.*pass"):
            ai_review.Pass25Findings(findings=[bad_pass])

    def test_pass3_rejects_pending_verdict(self):
        bad = self._finding(steelman_verdict="pending")
        with pytest.raises(ValueError, match=r"must resolve every finding"):
            ai_review.Pass3Findings(findings=[bad])

    def test_pass3_accepts_confirmed_without_reason(self):
        ok = self._finding(
            steelman_verdict="confirmed", steelman_reason=""
        )
        f = ai_review.Pass3Findings(findings=[ok])
        assert f.findings[0].steelman_verdict == "confirmed"

    @pytest.mark.parametrize(
        "verdict", ["downgraded", "rejected", "superseded"]
    )
    def test_pass3_requires_reason_when_not_confirmed(self, verdict):
        kwargs = {"steelman_verdict": verdict, "steelman_reason": ""}
        if verdict == "superseded":
            kwargs["superseded_by"] = "BP-099"
        bad = self._finding(**kwargs)
        with pytest.raises(ValueError, match=r"steelman_reason"):
            ai_review.Pass3Findings(findings=[bad])

    def test_pass3_requires_superseded_by_when_superseded(self):
        bad = self._finding(
            steelman_verdict="superseded",
            steelman_reason="dup of BP-002",
            superseded_by="",
        )
        with pytest.raises(ValueError, match=r"superseded_by"):
            ai_review.Pass3Findings(findings=[bad])

    def test_pass3_accepts_superseded_with_full_metadata(self):
        superseded = self._finding(
            id="BP-001",
            steelman_verdict="superseded",
            steelman_reason="dup of BP-002",
            status="superseded",
            superseded_by="BP-002",
        )
        replacement = self._finding(
            id="BP-002",
            steelman_verdict="confirmed",
            status="open",
        )
        f = ai_review.Pass3Findings(findings=[superseded, replacement])
        assert f.findings[0].superseded_by == "BP-002"

    def test_pass3_rejects_superseded_missing_target(self):
        superseded = self._finding(
            id="BP-001",
            steelman_verdict="superseded",
            steelman_reason="dup of BP-404",
            status="superseded",
            superseded_by="BP-404",
        )
        with pytest.raises(ValueError, match=r"absent target.*BP-404"):
            ai_review.Pass3Findings(findings=[superseded])

    def test_pass3_rejects_superseded_cycle(self):
        first = self._finding(
            id="BP-001",
            steelman_verdict="superseded",
            steelman_reason="dup of BP-002",
            status="superseded",
            superseded_by="BP-002",
        )
        second = self._finding(
            id="BP-002",
            steelman_verdict="superseded",
            steelman_reason="dup of BP-001",
            status="superseded",
            superseded_by="BP-001",
        )
        with pytest.raises(ValueError, match=r"cycle"):
            ai_review.Pass3Findings(findings=[first, second])

    def test_pass3_rejects_superseded_chain_without_active_terminal(self):
        superseded = self._finding(
            id="BP-001",
            steelman_verdict="superseded",
            steelman_reason="dup of BP-002",
            status="superseded",
            superseded_by="BP-002",
        )
        rejected_terminal = self._finding(
            id="BP-002",
            steelman_verdict="rejected",
            steelman_reason="replacement is invalid too",
            status="open",
        )
        with pytest.raises(ValueError, match=r"terminate at an active"):
            ai_review.Pass3Findings(findings=[superseded, rejected_terminal])

    def test_pass3_allows_mixed_id_prefixes(self):
        """Pass 3 merges findings from earlier passes; ids carry their
        original prefixes (BP-/ADV-/SEC-) plus net-new DEF-* findings.
        """
        items = [
            self._finding(
                id="BP-007", **{"pass": "best-practices"},
                steelman_verdict="confirmed",
            ),
            self._finding(
                id="ADV-014", **{"pass": "adversarial"},
                steelman_verdict="confirmed",
            ),
            self._finding(
                id="SEC-003", **{"pass": "adversarial-security"},
                steelman_verdict="confirmed",
            ),
            self._finding(
                id="DEF-001", **{"pass": "defender"},
                steelman_verdict="confirmed",
            ),
        ]
        f = ai_review.Pass3Findings(findings=items)
        assert len(f.findings) == 4


class TestSynthesisDraft:
    def test_minimal(self):
        s = ai_review.SynthesisDraft(summary="Looks good.")
        assert s.summary == "Looks good."
        assert s.blocking_callouts == []
        assert s.advisory_callouts == []
        assert s.pr_ready_text is None

    def test_with_pr_ready_text(self):
        s = ai_review.SynthesisDraft(
            summary="Clean run.",
            pr_ready_text="## Ready for review\n\nNo blocking findings.",
        )
        assert s.pr_ready_text.startswith("## Ready")

    def test_schema_version_check(self):
        with pytest.raises(ValueError, match=r"schema_version"):
            ai_review.SynthesisDraft(schema_version=99, summary="x")


# ---------------------------------------------------------------------------
# Prompt-cache block construction
# ---------------------------------------------------------------------------


class TestCacheBlocks:
    def test_cached_text_block_no_ttl(self):
        b = ai_review.cached_text_block("hello")
        assert b == {"type": "text", "text": "hello"}

    def test_cached_text_block_default_ttl(self):
        b = ai_review.cached_text_block("hello", ttl="default")
        assert b["cache_control"] == {"type": "ephemeral"}

    def test_cached_text_block_1h_ttl(self):
        b = ai_review.cached_text_block("hello", ttl="1h")
        assert b["cache_control"] == {"type": "ephemeral", "ttl": "1h"}

    def test_cached_text_block_unknown_ttl_raises(self):
        with pytest.raises(ValueError, match=r"unsupported cache ttl"):
            ai_review.cached_text_block("hello", ttl="forever")  # type: ignore[arg-type]

    def test_build_system_blocks_cached(self):
        blocks = ai_review.build_system_blocks(
            system_prompt="SYSTEM",
            config_excerpt="CONFIG",
            enable_cache=True,
        )
        assert len(blocks) == 1
        assert blocks[0]["text"] == "SYSTEM\n\nCONFIG"
        assert blocks[0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}

    def test_build_system_blocks_uncached(self):
        blocks = ai_review.build_system_blocks(
            system_prompt="SYSTEM",
            config_excerpt="CONFIG",
            enable_cache=False,
        )
        for b in blocks:
            assert "cache_control" not in b

    def test_build_user_blocks_with_extras_and_default_diff(self):
        blocks = ai_review.build_user_blocks(
            diff_text="DIFF",
            extras=["EXTRA1", "EXTRA2"],
            enable_cache=True,
            diff_cache_mode="default",
        )
        assert [b["text"] for b in blocks] == ["EXTRA1\n\nEXTRA2", "DIFF"]
        # Stable extras are combined into one 1h TTL breakpoint.
        assert blocks[0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
        # Diff with default cache (no ttl).
        assert blocks[1]["cache_control"] == {"type": "ephemeral"}

    def test_build_user_blocks_combines_many_extras_into_one_breakpoint(self):
        blocks = ai_review.build_user_blocks(
            diff_text="DIFF",
            extras=["A", "B", "C", "D"],
            enable_cache=True,
            diff_cache_mode="default",
        )
        cached_blocks = [b for b in blocks if "cache_control" in b]
        assert [b["text"] for b in blocks] == ["A\n\nB\n\nC\n\nD", "DIFF"]
        assert len(cached_blocks) == 2

    def test_build_user_blocks_diff_disabled(self):
        blocks = ai_review.build_user_blocks(
            diff_text="DIFF",
            extras=[],
            enable_cache=True,
            diff_cache_mode="disabled",
        )
        assert "cache_control" not in blocks[0]

    def test_build_user_blocks_caching_off_overrides_diff_mode(self):
        blocks = ai_review.build_user_blocks(
            diff_text="DIFF",
            extras=["E"],
            enable_cache=False,
            diff_cache_mode="default",
        )
        for b in blocks:
            assert "cache_control" not in b

    def test_build_user_blocks_invalid_diff_mode_raises(self):
        with pytest.raises(ValueError, match=r"diff_cache mode"):
            ai_review.build_user_blocks(
                diff_text="DIFF",
                extras=[],
                enable_cache=True,
                diff_cache_mode="weekly",
            )

    def test_build_tool_schema_block_cached(self):
        tool = ai_review.build_tool_schema_block(
            name="submit_findings",
            description="emit findings",
            input_schema={"type": "object"},
            enable_cache=True,
        )
        assert tool["name"] == "submit_findings"
        assert tool["cache_control"] == {"type": "ephemeral", "ttl": "1h"}

    def test_full_call_shape_stays_within_anthropic_breakpoint_cap(self):
        system = ai_review.build_system_blocks(
            system_prompt="SYSTEM",
            config_excerpt="CONFIG",
            enable_cache=True,
        )
        user = ai_review.build_user_blocks(
            diff_text="DIFF",
            extras=["CHANGED FILES", "PRIOR FINDINGS"],
            enable_cache=True,
            diff_cache_mode="default",
        )
        tool = ai_review.build_tool_schema_block(
            name="submit_findings",
            description="emit findings",
            input_schema={"type": "object"},
            enable_cache=True,
        )
        breakpoint_count = sum("cache_control" in b for b in system)
        breakpoint_count += sum("cache_control" in b for b in user)
        breakpoint_count += int("cache_control" in tool)
        assert breakpoint_count <= 4

    def test_build_tool_schema_block_uncached(self):
        tool = ai_review.build_tool_schema_block(
            name="x",
            description="y",
            input_schema={"type": "object"},
            enable_cache=False,
        )
        assert "cache_control" not in tool


# ---------------------------------------------------------------------------
# Backoff math
# ---------------------------------------------------------------------------


class TestBackoffDelay:
    def test_zero_jitter_deterministic(self):
        config = ai_review.RetryConfig(
            base_delay_seconds=1.0,
            exponential_factor=2.0,
            jitter_fraction=0.0,
        )
        # attempt 0 -> 1.0, attempt 1 -> 2.0, attempt 2 -> 4.0
        assert ai_review.compute_backoff_delay(0, config) == 1.0
        assert ai_review.compute_backoff_delay(1, config) == 2.0
        assert ai_review.compute_backoff_delay(2, config) == 4.0

    def test_jitter_within_bounds(self):
        config = ai_review.RetryConfig(
            base_delay_seconds=1.0,
            exponential_factor=2.0,
            jitter_fraction=0.5,
        )
        rng = random.Random(42)
        # base for attempt 2 = 4.0, jitter range +/- 2.0
        for _ in range(20):
            d = ai_review.compute_backoff_delay(2, config, rng=rng)
            assert 2.0 <= d <= 6.0

    def test_delay_never_negative(self):
        """Even with max-negative jitter, delay must clamp to 0."""
        config = ai_review.RetryConfig(
            base_delay_seconds=0.1,
            exponential_factor=2.0,
            jitter_fraction=1.0,
        )
        # Force the worst-case negative jitter by seeding a fixed RNG many times.
        for seed in range(20):
            rng = random.Random(seed)
            assert ai_review.compute_backoff_delay(0, config, rng=rng) >= 0.0

    def test_default_rng_path_returns_value_in_range(self):
        """Production callers don't pass `rng`; the default Random() must produce
        a delay within the expected jitter window.
        """
        config = ai_review.RetryConfig(
            base_delay_seconds=1.0,
            exponential_factor=2.0,
            jitter_fraction=0.5,
        )
        # attempt 1 -> base 2.0, jitter +/- 1.0 -> range [1.0, 3.0]
        for _ in range(20):
            d = ai_review.compute_backoff_delay(1, config)
            assert 1.0 <= d <= 3.0


class TestRetryConfigValidation:
    @pytest.mark.parametrize("bad_max", [-1, -100])
    def test_negative_max_retries_rejected(self, bad_max):
        with pytest.raises(ValueError, match=r"max_retries"):
            ai_review.RetryConfig(max_retries=bad_max)

    def test_negative_base_delay_rejected(self):
        with pytest.raises(ValueError, match=r"base_delay_seconds"):
            ai_review.RetryConfig(base_delay_seconds=-1.0)

    @pytest.mark.parametrize("bad_factor", [0.0, -1.0, -2.5])
    def test_non_positive_exponential_factor_rejected(self, bad_factor):
        with pytest.raises(ValueError, match=r"exponential_factor"):
            ai_review.RetryConfig(exponential_factor=bad_factor)

    @pytest.mark.parametrize("bad_jitter", [-0.1, 1.1, 2.0])
    def test_jitter_out_of_range_rejected(self, bad_jitter):
        with pytest.raises(ValueError, match=r"jitter_fraction"):
            ai_review.RetryConfig(jitter_fraction=bad_jitter)

    def test_zero_max_retries_is_valid_single_attempt(self, monkeypatch):
        """max_retries=0 means one attempt with no retries; ValidationError-free."""
        config = ai_review.RetryConfig(max_retries=0)
        assert config.max_retries == 0

    def test_linear_backoff_is_valid(self):
        """exponential_factor=1.0 means no exponential growth (linear). Valid
        even though it's not what most adopters want; we accept it because
        rejecting `==1.0` would surprise adopters who deliberately want flat
        retry delays.
        """
        config = ai_review.RetryConfig(exponential_factor=1.0)
        # attempt 0 -> base, attempt 1 -> base, attempt 2 -> base (no growth).
        zero_jitter = config.model_copy(update={"jitter_fraction": 0.0})
        for attempt in range(3):
            assert ai_review.compute_backoff_delay(attempt, zero_jitter) == zero_jitter.base_delay_seconds

    @pytest.mark.parametrize("bad_attempt", [-1, -10])
    def test_negative_attempt_rejected(self, bad_attempt):
        config = ai_review.RetryConfig()
        with pytest.raises(ValueError, match=r"attempt must be >= 0"):
            ai_review.compute_backoff_delay(bad_attempt, config)

    def test_negative_max_total_seconds_rejected(self):
        with pytest.raises(ValueError, match=r"max_total_seconds"):
            ai_review.RetryConfig(max_total_seconds=-1.0)

    def test_zero_max_total_seconds_rejected(self):
        with pytest.raises(ValueError, match=r"max_total_seconds"):
            ai_review.RetryConfig(max_total_seconds=0.0)


class TestRetryTotalTimeBudget:
    """`max_total_seconds` caps cumulative sleep to protect adopters from
    misconfigurations that would block CI for hours.
    """

    def test_retry_gives_up_when_budget_would_be_exceeded(self, monkeypatch, caplog):
        sdk = _fake_sdk_module(
            [
                _FakeRateLimitError("limit"),
                _FakeRateLimitError("limit"),
                _FakeRateLimitError("limit"),
            ]
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        sleeps: list[float] = []
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            # max_retries large enough that we'd otherwise retry many times,
            # but max_total_seconds is the constraint that triggers.
            retry=ai_review.RetryConfig(
                max_retries=10,
                base_delay_seconds=2.0,
                exponential_factor=2.0,
                jitter_fraction=0.0,
                max_total_seconds=5.0,
            ),
            sleep_fn=lambda s: sleeps.append(s),
        )
        with (
            caplog.at_level("ERROR", logger="root"),
            pytest.raises(ai_review.ProviderCallError),
        ):
            client.execute_tool_use(
                model="claude-sonnet-4-6",
                system_blocks=[],
                user_blocks=[{"type": "text", "text": "DIFF"}],
                tools=[{"name": "submit", "input_schema": {"type": "object"}}],
                tool_choice_name="submit",
            )
        # Attempt 0 -> delay 2.0 (cumulative 2.0); attempt 1 -> delay 4.0
        # (cumulative 6.0, exceeds 5.0 -> give up).
        assert sleeps == [2.0]
        assert any(
            "max_total_seconds" in r.getMessage() for r in caplog.records
        )

    def test_no_cap_means_unlimited(self, monkeypatch):
        """Default max_total_seconds=None lets the existing max_retries
        contract govern entirely.
        """
        sdk = _fake_sdk_module(
            [
                _FakeRateLimitError("limit"),
                _stub_anthropic_response(
                    tool_use_input={"recommended_depth": "quick", "reasoning": "x"},
                ),
            ]
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            retry=ai_review.RetryConfig(
                max_retries=2,
                jitter_fraction=0.0,
                # no max_total_seconds set
            ),
            sleep_fn=lambda s: None,
        )
        result = client.execute_tool_use(
            model="claude-sonnet-4-6",
            system_blocks=[],
            user_blocks=[{"type": "text", "text": "DIFF"}],
            tools=[{"name": "submit", "input_schema": {"type": "object"}}],
            tool_choice_name="submit",
        )
        assert result.tool_input["recommended_depth"] == "quick"


# ---------------------------------------------------------------------------
# Anthropic response parsing (provider._parse_anthropic_response)
# ---------------------------------------------------------------------------


def _stub_anthropic_response(
    *,
    tool_use_input,
    model="claude-sonnet-4-6",
    stop_reason="tool_use",
    input_tokens=100,
    output_tokens=50,
    cache_creation=10,
    cache_read=20,
):
    """Build a stub response object matching the anthropic SDK shape."""
    content = []
    if tool_use_input is not None:
        content.append(
            SimpleNamespace(type="tool_use", name="submit", input=tool_use_input)
        )
    return SimpleNamespace(
        content=content,
        model=model,
        stop_reason=stop_reason,
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_creation_input_tokens=cache_creation,
            cache_read_input_tokens=cache_read,
        ),
    )


class TestAnthropicResponseParsing:
    def test_extracts_tool_use_input(self):
        from ai_review.provider import _parse_anthropic_response

        response = _stub_anthropic_response(
            tool_use_input={"recommended_depth": "thorough", "reasoning": "x"}
        )
        result = _parse_anthropic_response(response, latency_ms=123)
        assert result.tool_input == {
            "recommended_depth": "thorough",
            "reasoning": "x",
        }
        assert result.model == "claude-sonnet-4-6"
        assert result.input_tokens == 100
        assert result.cache_creation_input_tokens == 10
        assert result.cache_read_input_tokens == 20
        assert result.latency_ms == 123

    def test_missing_tool_use_raises(self):
        from ai_review.provider import _parse_anthropic_response

        response = _stub_anthropic_response(tool_use_input=None)
        with pytest.raises(ValueError, match=r"no tool_use block"):
            _parse_anthropic_response(response, latency_ms=10)

    def test_multiple_tool_use_uses_first(self, caplog):
        from ai_review.provider import _parse_anthropic_response

        first = SimpleNamespace(type="tool_use", name="a", input={"k": "v1"})
        second = SimpleNamespace(type="tool_use", name="b", input={"k": "v2"})
        response = SimpleNamespace(
            content=[first, second],
            model="m",
            stop_reason="tool_use",
            usage=SimpleNamespace(
                input_tokens=0, output_tokens=0,
                cache_creation_input_tokens=0, cache_read_input_tokens=0,
            ),
        )
        with caplog.at_level("WARNING"):
            result = _parse_anthropic_response(response, latency_ms=0)
        assert result.tool_input == {"k": "v1"}
        assert any(
            "tool_use blocks" in r.getMessage() and "using the first" in r.getMessage()
            for r in caplog.records
        )

    def test_non_dict_tool_input_raises(self):
        from ai_review.provider import _parse_anthropic_response

        response = SimpleNamespace(
            content=[SimpleNamespace(type="tool_use", input="not a dict")],
            model="m",
            stop_reason="tool_use",
            usage=SimpleNamespace(
                input_tokens=0, output_tokens=0,
                cache_creation_input_tokens=0, cache_read_input_tokens=0,
            ),
        )
        with pytest.raises(ValueError, match=r"not a dict"):
            _parse_anthropic_response(response, latency_ms=0)


# ---------------------------------------------------------------------------
# Fake anthropic SDK for AnthropicClient tests
# ---------------------------------------------------------------------------


class _FakeRateLimitError(Exception):
    pass


class _FakeAPIConnectionError(Exception):
    pass


class _FakeAPIStatusError(Exception):
    def __init__(self, *args, status_code=500):
        super().__init__(*args)
        self.status_code = status_code


class _FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("FakeMessages received an unexpected call")
        next_response = self.responses.pop(0)
        if isinstance(next_response, Exception):
            raise next_response
        return next_response


def _fake_sdk_module(responses=None):
    """Build an SDK-shaped namespace whose `Anthropic(...)` constructor returns
    a single shared fake client. Tests pre-load responses on creation or via
    `sdk._fake_messages.responses = [...]` afterwards.

    Using a single shared fake_messages avoids the bug where wrapping the
    instance loses references — the production client holds onto whatever
    object the SDK's Anthropic(...) constructor returned, so we must return
    the same object every time.
    """
    fake_messages = _FakeMessages(responses or [])
    fake_client = SimpleNamespace(messages=fake_messages, init_kwargs={})

    def _anthropic_factory(*args, **kwargs):
        fake_client.init_kwargs = kwargs
        return fake_client

    return SimpleNamespace(
        Anthropic=_anthropic_factory,
        RateLimitError=_FakeRateLimitError,
        APIConnectionError=_FakeAPIConnectionError,
        APIStatusError=_FakeAPIStatusError,
        _fake_client=fake_client,
        _fake_messages=fake_messages,
    )


class TestAnthropicClientRetry:
    def test_success_on_first_try(self, monkeypatch):
        sdk = _fake_sdk_module(
            [
                _stub_anthropic_response(
                    tool_use_input={"recommended_depth": "quick", "reasoning": "x"}
                )
            ]
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            retry=ai_review.RetryConfig(max_retries=2, jitter_fraction=0.0),
            sleep_fn=lambda s: None,
        )
        system = [
            {"type": "text", "text": "SYSTEM",
             "cache_control": {"type": "ephemeral", "ttl": "1h"}}
        ]
        user = [{"type": "text", "text": "DIFF"}]
        tools = [{"name": "submit", "input_schema": {"type": "object"},
                  "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        result = client.execute_tool_use(
            model="claude-sonnet-4-6",
            system_blocks=system,
            user_blocks=user,
            tools=tools,
            tool_choice_name="submit",
        )
        assert result.tool_input["recommended_depth"] == "quick"
        assert len(sdk._fake_messages.calls) == 1
        # The SDK's messages.create received the call shape unchanged.
        call = sdk._fake_messages.calls[0]
        assert call["model"] == "claude-sonnet-4-6"
        assert call["tool_choice"] == {"type": "tool", "name": "submit"}
        assert call["system"] == system  # cache_control survives pass-through
        assert call["messages"] == [{"role": "user", "content": user}]
        assert call["tools"] == tools

    def test_token_usage_logged_at_debug(self, monkeypatch, caplog):
        sdk = _fake_sdk_module(
            [
                _stub_anthropic_response(
                    tool_use_input={"recommended_depth": "thorough", "reasoning": "x"},
                    input_tokens=1234,
                    output_tokens=567,
                    cache_creation=89,
                    cache_read=4321,
                )
            ]
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            retry=ai_review.RetryConfig(max_retries=0, jitter_fraction=0.0),
            sleep_fn=lambda s: None,
        )
        with caplog.at_level("DEBUG", logger="root"):
            client.execute_tool_use(
                model="claude-sonnet-4-6",
                system_blocks=[],
                user_blocks=[{"type": "text", "text": "DIFF"}],
                tools=[{"name": "submit", "input_schema": {"type": "object"}}],
                tool_choice_name="submit",
            )
        msg = next(
            (r.getMessage() for r in caplog.records if "anthropic call" in r.getMessage()),
            None,
        )
        assert msg is not None, "expected an anthropic-call DEBUG log entry"
        # All four token kinds must appear in the log so adopters can see cache savings.
        assert "in:1234" in msg
        assert "out:567" in msg
        assert "create:89" in msg
        assert "read:4321" in msg

    def test_retries_on_rate_limit_then_succeeds(self, monkeypatch, caplog):
        success = _stub_anthropic_response(
            tool_use_input={"recommended_depth": "thorough", "reasoning": "x"}
        )
        sdk = _fake_sdk_module(
            [
                _FakeRateLimitError("rate limited"),
                _FakeRateLimitError("rate limited"),
                success,
            ]
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        sleeps: list[float] = []
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            retry=ai_review.RetryConfig(max_retries=3, jitter_fraction=0.0),
            sleep_fn=lambda s: sleeps.append(s),
            rng=random.Random(0),
        )
        with caplog.at_level("WARNING"):
            result = client.execute_tool_use(
                model="claude-sonnet-4-6",
                system_blocks=[{"type": "text", "text": "SYSTEM"}],
                user_blocks=[{"type": "text", "text": "DIFF"}],
                tools=[{"name": "submit", "input_schema": {"type": "object"}}],
                tool_choice_name="submit",
            )
        assert result.tool_input["recommended_depth"] == "thorough"
        # Two retries -> two sleeps with deterministic backoff (jitter=0).
        assert sleeps == [1.0, 2.0]
        rate_limit_warnings = [
            r for r in caplog.records
            if "429" in r.getMessage() and "rate limit" in r.getMessage()
        ]
        assert len(rate_limit_warnings) == 2

    def test_retries_exhausted_raises(self, monkeypatch, caplog):
        sdk = _fake_sdk_module(
            [
                _FakeRateLimitError("limit"),
                _FakeRateLimitError("limit"),
                _FakeRateLimitError("limit"),
            ]
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            retry=ai_review.RetryConfig(max_retries=2, jitter_fraction=0.0),
            sleep_fn=lambda s: None,
        )
        with caplog.at_level("ERROR"), pytest.raises(ai_review.ProviderCallError):
            client.execute_tool_use(
                model="claude-sonnet-4-6",
                system_blocks=[],
                user_blocks=[{"type": "text", "text": "DIFF"}],
                tools=[{"name": "submit", "input_schema": {"type": "object"}}],
                tool_choice_name="submit",
            )
        assert any(
            "retries exhausted" in r.getMessage() for r in caplog.records
        )

    def test_non_retryable_status_raises_immediately(self, monkeypatch):
        sdk = _fake_sdk_module([_FakeAPIStatusError("forbidden", status_code=403)])
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.AnthropicClient(
            sdk_module=sdk,
            retry=ai_review.RetryConfig(max_retries=3, jitter_fraction=0.0),
            sleep_fn=lambda s: None,
        )
        with pytest.raises(ai_review.ProviderCallError):
            client.execute_tool_use(
                model="claude-sonnet-4-6",
                system_blocks=[],
                user_blocks=[{"type": "text", "text": "DIFF"}],
                tools=[{"name": "submit", "input_schema": {"type": "object"}}],
                tool_choice_name="submit",
            )
        # Single call: non-retryable, no backoff.
        assert len(sdk._fake_messages.calls) == 1


class TestAnthropicClientConstruction:
    def test_missing_api_key_raises(self, monkeypatch):
        sdk = _fake_sdk_module()
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        with pytest.raises(RuntimeError, match=r"ANTHROPIC_API_KEY"):
            ai_review.AnthropicClient(sdk_module=sdk)

    def test_explicit_api_key_used(self, monkeypatch):
        sdk = _fake_sdk_module()
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        ai_review.AnthropicClient(api_key="sk-explicit", sdk_module=sdk)
        # The Anthropic(...) constructor received the key.
        assert sdk._fake_client.init_kwargs.get("api_key") == "sk-explicit"
        assert sdk._fake_client.init_kwargs.get("max_retries") == 0


# ---------------------------------------------------------------------------
# Provider factory and deferred providers
# ---------------------------------------------------------------------------


class TestProviderFactory:
    def test_anthropic_returns_anthropic_client(self, monkeypatch):
        sdk = _fake_sdk_module()
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.get_client("anthropic", sdk_module=sdk)
        assert isinstance(client, ai_review.AnthropicClient)

    def test_openai_returns_deferred(self):
        client = ai_review.get_client("openai")
        assert isinstance(client, ai_review.DeferredProviderClient)

    def test_gemini_returns_deferred(self):
        client = ai_review.get_client("gemini")
        assert isinstance(client, ai_review.DeferredProviderClient)

    def test_unknown_provider_raises(self):
        with pytest.raises(ValueError, match=r"unknown LLM provider"):
            ai_review.get_client("ollama")

    def test_deferred_client_call_raises(self):
        client = ai_review.get_client("openai")
        with pytest.raises(NotImplementedError, match=r"deferred"):
            client.execute_tool_use(
                model="x",
                system_blocks=[],
                user_blocks=[],
                tools=[],
                tool_choice_name="x",
            )

    def test_deferred_client_message_mentions_anthropic(self):
        client = ai_review.get_client("gemini")
        try:
            client.execute_tool_use(
                model="x", system_blocks=[], user_blocks=[],
                tools=[], tool_choice_name="x",
            )
        except NotImplementedError as exc:
            msg = str(exc)
            assert "anthropic" in msg.lower()
            assert "ANTHROPIC_API_KEY" in msg
        else:
            pytest.fail("NotImplementedError was not raised")


class TestLLMClientProtocol:
    def test_anthropic_client_satisfies_protocol(self, monkeypatch):
        sdk = _fake_sdk_module()
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        client = ai_review.AnthropicClient(sdk_module=sdk)
        assert isinstance(client, ai_review.LLMClient)

    def test_deferred_client_satisfies_protocol(self):
        client = ai_review.DeferredProviderClient("openai")
        assert isinstance(client, ai_review.LLMClient)


# ===========================================================================
# A.2.4 — Pass execution, cold context, prompt stripping
# ===========================================================================


SAMPLE_FINDINGS_BP_PATH = _FIXTURES / "sample-findings-bp.yaml"
SAMPLE_FINDINGS_ADV_PATH = _FIXTURES / "sample-findings-adv.yaml"
SAMPLE_FINDINGS_ADV_SEC_PATH = _FIXTURES / "sample-findings-adv-security.yaml"


def _load_minimal_config():
    return ai_review.load_config(MINIMAL_CONFIG_PATH)


# ---------------------------------------------------------------------------
# Prompt extraction (strip ## Live context)
# ---------------------------------------------------------------------------


class TestExtractSystemPrompt:
    def test_strips_live_context_section(self):
        src = (
            "# Pass 1: Best-Practices Review\n"
            "\n"
            "## Live context\n"
            "\n"
            "- Current branch: !`git rev-parse --abbrev-ref HEAD`\n"
            "- Diff: !`git diff main...HEAD`\n"
            "\n"
            "## Role\n"
            "\n"
            "You are a senior reviewer.\n"
        )
        out = ai_review.extract_system_prompt(src)
        assert "## Live context" not in out
        assert "git rev-parse" not in out
        assert "## Role" in out
        assert "senior reviewer" in out
        assert out.startswith("# Pass 1:")

    def test_preserves_h1_and_following_sections(self):
        src = (
            "# Pass 2: Adversarial\n"
            "\n"
            "## Live context\n"
            "- !`git diff`\n"
            "\n"
            "## Role\n"
            "You are skeptical.\n"
            "\n"
            "## Output\n"
            "Emit findings.\n"
        )
        out = ai_review.extract_system_prompt(src)
        assert "## Role" in out
        assert "## Output" in out
        assert "You are skeptical." in out
        assert "Emit findings." in out

    def test_strips_subheadings_under_live_context(self):
        """### sub-headings inside `## Live context` must also be dropped."""
        src = (
            "## Live context\n"
            "\n"
            "### Branch\n"
            "!`git branch`\n"
            "\n"
            "### Diff\n"
            "!`git diff`\n"
            "\n"
            "## Role\n"
            "Reviewer.\n"
        )
        out = ai_review.extract_system_prompt(src)
        assert "### Branch" not in out
        assert "### Diff" not in out
        assert "!`git branch`" not in out
        assert "## Role" in out

    def test_no_live_context_section_returns_unchanged_content(self):
        src = "# Pass\n\n## Role\nReviewer.\n"
        out = ai_review.extract_system_prompt(src)
        assert "## Role" in out
        assert "Reviewer." in out

    @pytest.mark.parametrize(
        "heading",
        [
            "## Live context",
            "## Live Context",
            "## LIVE CONTEXT",
            "## live context",
            "##  Live context",  # double space
            "##\tLive context",  # tab
        ],
    )
    def test_heading_variants_all_stripped(self, heading):
        """Adopter typos in the Live Context heading should still trigger
        stripping. Case and whitespace tolerance prevents `!`backticks from
        leaking to the API just because someone wrote `Live Context`
        with a capital C.
        """
        src = f"{heading}\n!`git diff`\n\n## Role\nReviewer.\n"
        out = ai_review.extract_system_prompt(src)
        assert "!`git diff`" not in out, (
            f"heading variant {heading!r} did not strip the live-context body"
        )
        assert "## Role" in out

    def test_real_pass1_prompt_has_no_live_context_after_extract(self):
        """Concrete check against the A.1-promoted prompt: the actual `!`-
        backtick lines must disappear and the rest must survive.
        """
        prompt_path = (
            _REPO_ROOT / "templates" / "universal-docs" / "prompts"
            / "pass-1-best-practices.md"
        )
        src = prompt_path.read_text()
        out = ai_review.extract_system_prompt(src)
        assert "## Live context" not in out
        assert "!`git rev-parse" not in out
        assert "!`git diff" not in out
        # Sections that should survive:
        assert "## Role" in out
        assert "BP-" in out  # the prompt mentions the BP- prefix

    def test_real_pass25_prompt_has_no_live_context_after_extract(self):
        prompt_path = (
            _REPO_ROOT / "templates" / "universal-docs" / "prompts"
            / "pass-2-5-adversarial-security.md"
        )
        src = prompt_path.read_text()
        out = ai_review.extract_system_prompt(src)
        assert "## Live context" not in out
        assert "!`git rev-parse" not in out
        # Anti-pattern guidance survives:
        assert "Threat model" in out
        assert "submit_adversarial_security_findings" in out


# ---------------------------------------------------------------------------
# Canary collection
# ---------------------------------------------------------------------------


class TestCollectCanaries:
    def _f(self, **overrides):
        defaults = {
            "id": "BP-001",
            "severity": "high",
            "category": "security",
            "file": "src/auth/login.go",
            "line": 10,
            "claim": "x",
            "confidence": "medium",
        }
        defaults.setdefault("pass", "best-practices")
        defaults.update(overrides)
        return ai_review.Finding(**defaults)

    def test_includes_id_and_claim_prefix(self):
        finding = self._f(
            id="BP-042",
            claim="Error from json.Unmarshal logged but not returned",
        )
        canaries = ai_review.collect_canaries([finding])
        assert "BP-042" in canaries
        assert "Error from json.Unmarshal logged but not returned" in canaries

    def test_claim_truncated_to_80_chars(self):
        long_claim = "a" * 200
        finding = self._f(claim=long_claim)
        canaries = ai_review.collect_canaries([finding])
        canary_strings = [c for c in canaries if "a" in c and "BP" not in c]
        assert all(len(c) <= 80 for c in canary_strings)
        assert any(len(c) == 80 for c in canary_strings)

    def test_normalizes_whitespace(self):
        """Multi-line claims get collapsed to single-spaced first 80 chars."""
        finding = self._f(
            claim="Line one of the claim\nLine two of the claim",
        )
        canaries = ai_review.collect_canaries([finding])
        normalized = [c for c in canaries if "Line" in c]
        assert normalized
        assert "\n" not in normalized[0]
        assert "  " not in normalized[0]  # no doubled spaces

    def test_deduplicates_canaries(self):
        f1 = self._f(id="BP-001", claim="duplicate claim")
        f2 = self._f(id="BP-002", claim="duplicate claim")
        canaries = ai_review.collect_canaries([f1, f2])
        # Both ids present once; the claim canary appears once.
        assert canaries.count("BP-001") == 1
        assert canaries.count("BP-002") == 1
        assert canaries.count("duplicate claim") == 1

    def test_empty_findings_returns_empty_list(self):
        assert ai_review.collect_canaries([]) == []


# ---------------------------------------------------------------------------
# Cold-context assertion
# ---------------------------------------------------------------------------


class TestAssertColdContext:
    def test_clean_payload_passes(self):
        ai_review.assert_cold_context(
            system_blocks=[{"type": "text", "text": "system"}],
            user_blocks=[{"type": "text", "text": "the diff content"}],
            tools=[
                {
                    "name": "submit",
                    "description": "submit findings",
                    "input_schema": {"type": "object"},
                }
            ],
            forbidden_canaries=["BP-042", "claim prefix"],
        )

    def test_canary_in_user_blocks_raises(self):
        with pytest.raises(ai_review.ColdContextViolation) as exc_info:
            ai_review.assert_cold_context(
                system_blocks=[],
                user_blocks=[
                    {"type": "text", "text": "look out for BP-042 here"}
                ],
                tools=[],
                forbidden_canaries=["BP-042"],
            )
        assert exc_info.value.canary == "BP-042"
        assert "user_blocks" in exc_info.value.path

    def test_claim_canary_raises_across_whitespace_boundaries(self):
        with pytest.raises(ai_review.ColdContextViolation) as exc_info:
            ai_review.assert_cold_context(
                system_blocks=[],
                user_blocks=[
                    {
                        "type": "text",
                        "text": "claim: Error from json.Unmarshal\n  logged but not returned",
                    }
                ],
                tools=[],
                forbidden_canaries=["Error from json.Unmarshal logged but not returned"],
            )
        assert exc_info.value.canary == "Error from json.Unmarshal logged but not returned"

    def test_canary_in_system_blocks_raises(self):
        with pytest.raises(ai_review.ColdContextViolation) as exc_info:
            ai_review.assert_cold_context(
                system_blocks=[
                    {"type": "text", "text": "remember BP-042 from earlier"}
                ],
                user_blocks=[],
                tools=[],
                forbidden_canaries=["BP-042"],
            )
        assert "system_blocks" in exc_info.value.path

    def test_canary_in_tools_raises(self):
        with pytest.raises(ai_review.ColdContextViolation) as exc_info:
            ai_review.assert_cold_context(
                system_blocks=[],
                user_blocks=[],
                tools=[
                    {
                        "name": "submit",
                        "description": "see BP-042 example",
                        "input_schema": {"type": "object"},
                    }
                ],
                forbidden_canaries=["BP-042"],
            )
        assert "tools" in exc_info.value.path

    def test_empty_canary_list_never_raises(self):
        ai_review.assert_cold_context(
            system_blocks=[{"type": "text", "text": "BP-042 BP-007"}],
            user_blocks=[{"type": "text", "text": "anything"}],
            tools=[],
            forbidden_canaries=[],
        )

    def test_path_identifies_specific_block(self):
        with pytest.raises(ai_review.ColdContextViolation) as exc_info:
            ai_review.assert_cold_context(
                system_blocks=[],
                user_blocks=[
                    {"type": "text", "text": "clean block 0"},
                    {"type": "text", "text": "contaminated BP-042 block 1"},
                ],
                tools=[],
                forbidden_canaries=["BP-042"],
            )
        # Path should identify block index 1.
        assert "[1]" in exc_info.value.path


# ---------------------------------------------------------------------------
# Prior pass output loading
# ---------------------------------------------------------------------------


class TestLoadPriorFindingsFile:
    def test_loads_existing_file(self, tmp_path):
        # Copy the fixture into the tmp state dir.
        state_dir = tmp_path / "docs" / "ai" / "state" / "feature-x"
        state_dir.mkdir(parents=True)
        (state_dir / "findings-bp.yaml").write_text(
            SAMPLE_FINDINGS_BP_PATH.read_text()
        )
        loaded = ai_review.load_prior_findings_file(state_dir, "findings-bp.yaml")
        assert isinstance(loaded, ai_review.FindingsFile)
        assert len(loaded.findings) == 2
        assert loaded.findings[0].id == "BP-001"

    def test_missing_file_raises_prior_pass_output_missing(self, tmp_path):
        state_dir = tmp_path / "docs" / "ai" / "state" / "feature-x"
        state_dir.mkdir(parents=True)
        with pytest.raises(ai_review.PriorPassOutputMissing) as exc_info:
            ai_review.load_prior_findings_file(state_dir, "findings-bp.yaml")
        assert "findings-bp.yaml" in str(exc_info.value)


# ---------------------------------------------------------------------------
# run_pass: a fake LLMClient captures the payload for inspection
# ---------------------------------------------------------------------------


class _CapturingLLMClient:
    """Test-only LLMClient that records the call and returns a canned tool_input.

    Used to verify run_pass builds the right payload and to feed valid output
    back so run_pass can validate + normalize + write.
    """

    def __init__(self, tool_input: dict, model: str = "claude-sonnet-4-6") -> None:
        self.tool_input = tool_input
        self.model = model
        self.captured: dict | None = None

    def execute_tool_use(
        self,
        *,
        model,
        system_blocks,
        user_blocks,
        tools,
        tool_choice_name,
        max_tokens=4096,
    ):
        self.captured = {
            "model": model,
            "system_blocks": system_blocks,
            "user_blocks": user_blocks,
            "tools": tools,
            "tool_choice_name": tool_choice_name,
            "max_tokens": max_tokens,
        }
        return ai_review.ToolUseResult(
            tool_input=self.tool_input,
            model=self.model,
            stop_reason="tool_use",
            input_tokens=10,
            output_tokens=20,
        )


@pytest.fixture
def prompts_dir(tmp_path):
    """A prompts directory that contains every pass's prompt file.

    Copies from the actual `templates/universal-docs/prompts/` so the tests
    exercise the real prompt content (including the strip-Live-Context path).
    Pass 0 doesn't have a prompt file yet (lands in A.2.6); tests that need
    it write a minimal stub.
    """
    pdir = tmp_path / "prompts"
    pdir.mkdir()
    real_dir = _REPO_ROOT / "templates" / "universal-docs" / "prompts"
    for prompt_file in real_dir.glob("pass-*.md"):
        (pdir / prompt_file.name).write_text(prompt_file.read_text())
    # Minimal Pass 0 stub so run_pass(spec=PASSES["0"], ...) works in tests.
    (pdir / "pass-0-triage.md").write_text(
        "# Pass 0: Triage\n\n## Role\nRecommend a depth.\n"
    )
    return pdir


def _diff_text():
    return "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n"


def _changed_files():
    return [ai_review.ChangedFile(path="x", status="M")]


def _no_elevator_matches():
    return []


class TestRunPassHappyPath:
    def test_pass1_writes_findings_bp_yaml(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "BP-001",
                        "pass": "best-practices",
                        "severity": "high",
                        "category": "security",
                        "file": "src/auth/login.go",
                        "line": 5,
                        "claim": "example",
                        "confidence": "medium",
                    }
                ],
            }
        )
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["1"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-sonnet-4-6",
        )
        assert path == state_dir / "findings-bp.yaml"
        assert path.is_file()
        # Output file round-trips through Pass1Findings.
        loaded = ai_review.Pass1Findings.model_validate(
            yaml.safe_load(path.read_text())
        )
        assert loaded.findings[0].id == "BP-001"
        # Tool name + model passed through.
        assert client.captured["tool_choice_name"] == "submit_best_practices_findings"
        assert client.captured["model"] == "claude-sonnet-4-6"

    def test_pass1_applies_severity_floor(self, tmp_path, prompts_dir):
        """When the diff touches an elevator path, severity is normalized
        after the LLM emits findings.
        """
        config = _load_sample_config()
        state_dir = tmp_path / "state"
        # Build elevator matches as if the diff touched src/auth/.
        matches = ai_review.match_elevators(
            [ai_review.ChangedFile(path="src/auth/login.go", status="M")],
            config.elevators,
        )
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "BP-007",
                        "pass": "best-practices",
                        "severity": "medium",  # auth elevator floor is "high"
                        "category": "security",
                        "file": "src/auth/login.go",
                        "line": 12,
                        "claim": "example",
                        "confidence": "medium",
                    }
                ],
            }
        )
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["1"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=[
                ai_review.ChangedFile(path="src/auth/login.go", status="M")
            ],
            elevator_matches=matches,
            model="claude-sonnet-4-6",
        )
        loaded = ai_review.Pass1Findings.model_validate(
            yaml.safe_load(path.read_text())
        )
        assert loaded.findings[0].severity == "high"
        assert loaded.findings[0].normalization is not None
        assert loaded.findings[0].normalization.original_severity == "medium"

    def test_pass2_cold_payload_passes_with_no_canaries(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "ADV-001",
                        "pass": "adversarial",
                        "severity": "medium",
                        "category": "performance",
                        "file": "pkg/x.go",
                        "line": 50,
                        "claim": "example",
                        "confidence": "low",
                    }
                ],
            }
        )
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["2"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-opus-4-7",
            forbidden_canaries=[],  # no prior findings in single-pass mode
        )
        assert path.is_file()

    def test_pass3_accepts_prior_pass_inputs(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        # Pre-staged findings for the LLM to reconcile.
        bp_yaml = SAMPLE_FINDINGS_BP_PATH.read_text()
        prior = {"# Pass 1 findings": bp_yaml}
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "BP-001",
                        "pass": "best-practices",
                        "severity": "high",
                        "category": "error-handling",
                        "file": "pkg/proxy/handler.go",
                        "line": 142,
                        "claim": "Error from json.Unmarshal logged but not returned",
                        "confidence": "high",
                        "steelman_verdict": "confirmed",
                        "steelman_reason": "",
                    }
                ],
            }
        )
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["3"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-sonnet-4-6",
            prior_pass_inputs=prior,
        )
        assert path == state_dir / "findings-final.yaml"
        # Confirm prior content reached the user_blocks (not cold).
        all_text = "".join(
            b["text"] for b in client.captured["user_blocks"]
        )
        assert "BP-001" in all_text


class TestRunPassColdContextEnforcement:
    """Cold passes refuse to receive prior_pass_inputs, refuse missing
    forbidden_canaries, and refuse payloads containing prior canaries.
    """

    def _build_pass2_input(self):
        return {
            "schema_version": 1,
            "findings": [
                {
                    "id": "ADV-001",
                    "pass": "adversarial",
                    "severity": "medium",
                    "category": "performance",
                    "file": "pkg/x.go",
                    "line": 50,
                    "claim": "example",
                    "confidence": "low",
                }
            ],
        }

    def test_pass2_rejects_prior_pass_inputs(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        client = _CapturingLLMClient(tool_input=self._build_pass2_input())
        with pytest.raises(ValueError, match=r"cold context.*prior_pass_inputs"):
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["2"],
                state_dir=tmp_path / "state",
                prompts_dir=prompts_dir,
                config=config,
                diff_text=_diff_text(),
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-opus-4-7",
                prior_pass_inputs={"label": "content"},
                forbidden_canaries=[],
            )

    def test_pass2_rejects_missing_canaries(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        client = _CapturingLLMClient(tool_input=self._build_pass2_input())
        with pytest.raises(ValueError, match=r"forbidden_canaries"):
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["2"],
                state_dir=tmp_path / "state",
                prompts_dir=prompts_dir,
                config=config,
                diff_text=_diff_text(),
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-opus-4-7",
                # forbidden_canaries omitted on a cold pass
            )

    def test_pass2_aborts_when_canary_appears_in_diff(self, tmp_path, prompts_dir):
        """If a prior-pass canary somehow leaks into the diff text (e.g., the
        LLM emitted a finding mentioning another finding's id and the diff
        text was generated containing it), the cold-context check fires
        BEFORE the API call.
        """
        config = _load_minimal_config()
        client = _CapturingLLMClient(tool_input=self._build_pass2_input())
        diff_with_canary = (
            "diff --git a/x b/x\n"
            "@@ -1 +1 @@\n"
            "-// see BP-042 for context\n"
            "+// rewritten\n"
        )
        with pytest.raises(ai_review.ColdContextViolation) as exc_info:
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["2"],
                state_dir=tmp_path / "state",
                prompts_dir=prompts_dir,
                config=config,
                diff_text=diff_with_canary,
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-opus-4-7",
                forbidden_canaries=["BP-042"],
            )
        # The capturing client must NOT have been called: cold check is pre-call.
        assert client.captured is None
        assert exc_info.value.canary == "BP-042"

    def test_pass2_payload_excludes_prior_findings(self, tmp_path, prompts_dir):
        """Pass 2's user_blocks must not contain any prior finding text.

        We can't assert "the script didn't read findings-bp.yaml" by inspection;
        we instead inspect the captured payload and confirm prior content is
        absent. (The monkeypatched-read proof test below adds the orthogonal
        defense: even if a bug introduced a read, the test would catch it.)
        """
        config = _load_minimal_config()
        client = _CapturingLLMClient(tool_input=self._build_pass2_input())
        ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["2"],
            state_dir=tmp_path / "state",
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-opus-4-7",
            forbidden_canaries=[],
        )
        all_text = "".join(
            b["text"] for b in client.captured["user_blocks"]
        )
        # No reference to the BP-* canary class should appear in cold payload.
        assert "BP-001" not in all_text
        assert "json.Unmarshal" not in all_text  # the bp fixture's claim

    def test_pass25_aborts_when_sec_canary_in_payload(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "SEC-001",
                        "pass": "adversarial-security",
                        "severity": "high",
                        "category": "security",
                        "file": "pkg/auth.go",
                        "line": 10,
                        "claim": "example",
                        "confidence": "high",
                    }
                ],
            }
        )
        contaminated_diff = "diff --git a/x b/x\n@@\n-// ADV-014 was here\n+// gone\n"
        with pytest.raises(ai_review.ColdContextViolation):
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["2.5"],
                state_dir=tmp_path / "state",
                prompts_dir=prompts_dir,
                config=config,
                diff_text=contaminated_diff,
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-opus-4-7",
                forbidden_canaries=["ADV-014"],
            )


class TestRunPassMonkeypatchedReadProof:
    """Orthogonal defense: monkeypatch Path.read_text to fail if it is called
    on any findings-*.yaml path while a cold pass runs.

    This proves the dependency graph: even if a future refactor accidentally
    introduced a read of prior findings inside cold-pass execution, the test
    would catch it before the cold-context assertion does.
    """

    def test_pass2_does_not_read_findings_files(
        self, tmp_path, prompts_dir, monkeypatch
    ):
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        state_dir.mkdir(parents=True)
        # Pre-stage a findings file that would tempt a buggy implementation.
        (state_dir / "findings-bp.yaml").write_text(
            SAMPLE_FINDINGS_BP_PATH.read_text()
        )

        original_read_text = Path.read_text
        forbidden_reads: list[str] = []

        def guarded_read_text(self, *args, **kwargs):
            name = self.name
            if name.startswith("findings-") and name.endswith(".yaml"):
                forbidden_reads.append(str(self))
                raise AssertionError(
                    f"cold pass attempted to read prior findings file: {self}"
                )
            return original_read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", guarded_read_text)

        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "ADV-001",
                        "pass": "adversarial",
                        "severity": "low",
                        "category": "performance",
                        "file": "x",
                        "line": 1,
                        "claim": "y",
                        "confidence": "low",
                    }
                ],
            }
        )
        ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["2"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-opus-4-7",
            forbidden_canaries=[],
        )
        assert forbidden_reads == [], (
            f"cold pass read forbidden files: {forbidden_reads}"
        )


class TestRunPassNonFindingsPasses:
    """Pass 0 (Triage) and Pass 4 (SynthesisDraft) emit non-FindingsFile
    outputs. They exercise the `produces_findings=False` branch of run_pass
    (no severity-floor normalization, no FindingsFile-shaped output).
    """

    def test_pass0_writes_triage_yaml(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "recommended_depth": "thorough",
                "reasoning": "diff touches auth and migrations",
                "risk_signals": ["auth", "migrations"],
            }
        )
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["0"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-sonnet-4-6",
        )
        assert path == state_dir / "triage.yaml"
        triage = ai_review.Triage.model_validate(
            yaml.safe_load(path.read_text())
        )
        assert triage.recommended_depth == "thorough"
        assert triage.risk_signals == ["auth", "migrations"]
        # Tool name is the Pass 0 emit_triage name.
        assert client.captured["tool_choice_name"] == "emit_triage"

    def test_pass4_writes_synthesis_draft_yaml(self, tmp_path, prompts_dir):
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "summary": "Clean run; one minor advisory.",
                "blocking_callouts": [],
                "advisory_callouts": ["ADV-014: prefer pushed-down filter"],
                "pr_ready_text": "## Ready for review\n\nNo blocking findings.\n",
            }
        )
        # Pass 4 reads prior findings (final.yaml) but for A.2.4 isolation we
        # just provide it as a prior_pass_inputs block.
        prior = {"# Final findings": SAMPLE_FINDINGS_BP_PATH.read_text()}
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["4"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-sonnet-4-6",
            prior_pass_inputs=prior,
        )
        assert path == state_dir / "synthesis-draft.yaml"
        draft = ai_review.SynthesisDraft.model_validate(
            yaml.safe_load(path.read_text())
        )
        assert draft.summary.startswith("Clean run")
        assert draft.pr_ready_text is not None
        # Pass 4 is not cold; prior findings reach the user blocks.
        all_text = "".join(b["text"] for b in client.captured["user_blocks"])
        assert "BP-001" in all_text


class TestRunPassCacheToggle:
    def test_enable_prompt_cache_false_strips_cache_control(
        self, tmp_path, prompts_dir
    ):
        """With caching disabled, the captured payload must have no
        `cache_control` keys on any block — verified at the actual
        send-to-SDK level, not just at the cache helper.
        """
        config = _load_minimal_config()
        state_dir = tmp_path / "state"
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "BP-001",
                        "pass": "best-practices",
                        "severity": "high",
                        "category": "security",
                        "file": "x",
                        "line": 1,
                        "claim": "y",
                        "confidence": "low",
                    }
                ],
            }
        )
        ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["1"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=_changed_files(),
            elevator_matches=_no_elevator_matches(),
            model="claude-sonnet-4-6",
            enable_prompt_cache=False,
        )

        def _has_cache_control(payload):
            if isinstance(payload, dict):
                if "cache_control" in payload:
                    return True
                return any(_has_cache_control(v) for v in payload.values())
            if isinstance(payload, list):
                return any(_has_cache_control(item) for item in payload)
            return False

        assert not _has_cache_control(client.captured["system_blocks"])
        assert not _has_cache_control(client.captured["user_blocks"])
        assert not _has_cache_control(client.captured["tools"])


class TestRunPassPass3NoNormalization:
    """ADV-A.2.4-001: Pass 3 output must NOT be re-normalized by run_pass.

    The defender pass may legitimately downgrade a finding below an
    applicable elevator severity floor when it supplies a `steelman_reason`
    rejecting the elevator application. A.2.7 owns the steelman-aware
    re-normalization (it has full context to compare original vs LLM
    severity); A.2.4 must preserve Pass 3 output verbatim.
    """

    def test_pass3_downgrade_below_floor_with_reason_is_preserved(
        self, tmp_path, prompts_dir
    ):
        config = _load_sample_config()
        state_dir = tmp_path / "state"
        # Build elevator matches so the auth rule (floor: high) would
        # otherwise re-upgrade a medium finding back to high.
        matches = ai_review.match_elevators(
            [ai_review.ChangedFile(path="src/auth/login.go", status="M")],
            config.elevators,
        )
        # The defender deliberately downgrades to medium with a steelman_reason
        # explaining why the elevator does not apply.
        defender_emission = {
            "schema_version": 1,
            "findings": [
                {
                    "id": "BP-007",
                    "pass": "best-practices",
                    "severity": "medium",  # below the auth floor of "high"
                    "category": "security",
                    "file": "src/auth/login.go",
                    "line": 12,
                    "claim": "example",
                    "confidence": "medium",
                    "steelman_verdict": "downgraded",
                    "steelman_reason": (
                        "elevator misapplied: this is a comment-only "
                        "change in src/auth/login.go that does not affect "
                        "the auth behavior"
                    ),
                }
            ],
        }
        client = _CapturingLLMClient(tool_input=defender_emission)
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["3"],
            state_dir=state_dir,
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=[
                ai_review.ChangedFile(path="src/auth/login.go", status="M")
            ],
            elevator_matches=matches,
            model="claude-sonnet-4-6",
        )
        loaded = ai_review.Pass3Findings.model_validate(
            yaml.safe_load(path.read_text())
        )
        # CRITICAL: severity stays at medium (the defender's choice) and the
        # normalization metadata block is NOT added by A.2.4. A.2.7 wires
        # the steelman-aware re-normalization step.
        assert loaded.findings[0].severity == "medium"
        assert loaded.findings[0].normalization is None
        assert loaded.findings[0].steelman_verdict == "downgraded"

    def test_pass3_confirmed_finding_not_normalized_in_a24(self, tmp_path, prompts_dir):
        """Even findings that COULD be normalized (severity below floor,
        confirmed by defender) are passed through unchanged in A.2.4.
        A.2.7 decides whether to re-apply the floor.
        """
        config = _load_sample_config()
        matches = ai_review.match_elevators(
            [ai_review.ChangedFile(path="src/auth/login.go", status="M")],
            config.elevators,
        )
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "BP-007",
                        "pass": "best-practices",
                        "severity": "medium",
                        "category": "security",
                        "file": "src/auth/login.go",
                        "line": 12,
                        "claim": "example",
                        "confidence": "high",
                        "steelman_verdict": "confirmed",
                        "steelman_reason": "",
                    }
                ],
            }
        )
        path = ai_review.run_pass(
            client=client,
            spec=ai_review.PASSES["3"],
            state_dir=tmp_path / "state",
            prompts_dir=prompts_dir,
            config=config,
            diff_text=_diff_text(),
            changed_files=[
                ai_review.ChangedFile(path="src/auth/login.go", status="M")
            ],
            elevator_matches=matches,
            model="claude-sonnet-4-6",
        )
        loaded = ai_review.Pass3Findings.model_validate(
            yaml.safe_load(path.read_text())
        )
        # A.2.4: severity unchanged, no normalization metadata.
        # A.2.7 will decide whether to re-upgrade this back to high.
        assert loaded.findings[0].severity == "medium"
        assert loaded.findings[0].normalization is None


class TestRunPassPromptReadErrors:
    """ADV-A.2.4-004: OSError on prompt read maps to PromptFileMissing."""

    def test_unreadable_prompt_maps_to_prompt_file_missing(
        self, tmp_path, monkeypatch
    ):
        config = _load_minimal_config()
        prompts = tmp_path / "prompts"
        prompts.mkdir()
        # Create the file so existence check passes; intercept read_text
        # to simulate a permission error.
        (prompts / "pass-1-best-practices.md").write_text("# stub\n")

        original_read_text = Path.read_text

        def failing_read_text(self, *args, **kwargs):
            if self.name == "pass-1-best-practices.md":
                raise PermissionError(f"permission denied: {self}")
            return original_read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", failing_read_text)

        client = _CapturingLLMClient(tool_input={})
        with pytest.raises(ai_review.PromptFileMissing) as exc_info:
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["1"],
                state_dir=tmp_path / "state",
                prompts_dir=prompts,
                config=config,
                diff_text=_diff_text(),
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-sonnet-4-6",
            )
        # The wrapped exception is preserved via `from exc`.
        assert "permission denied" in str(exc_info.value)
        assert exc_info.value.__cause__ is not None
        assert isinstance(exc_info.value.__cause__, PermissionError)


class TestRunPassFailureModes:
    def test_missing_prompt_file_raises(self, tmp_path):
        empty_prompts = tmp_path / "empty-prompts"
        empty_prompts.mkdir()
        config = _load_minimal_config()
        client = _CapturingLLMClient(tool_input={})
        with pytest.raises(ai_review.PromptFileMissing) as exc_info:
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["1"],
                state_dir=tmp_path / "state",
                prompts_dir=empty_prompts,
                config=config,
                diff_text=_diff_text(),
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-sonnet-4-6",
            )
        assert "pass-1-best-practices.md" in str(exc_info.value)

    def test_invalid_tool_input_raises_validation_error(self, tmp_path, prompts_dir):
        """The LLM emits a Pass 1 finding with the wrong pass name -> reject."""
        from pydantic import ValidationError

        config = _load_minimal_config()
        client = _CapturingLLMClient(
            tool_input={
                "schema_version": 1,
                "findings": [
                    {
                        "id": "BP-001",
                        "pass": "adversarial",  # wrong: should be best-practices
                        "severity": "high",
                        "category": "security",
                        "file": "x",
                        "line": 1,
                        "claim": "y",
                        "confidence": "low",
                    }
                ],
            }
        )
        with pytest.raises(ValidationError):
            ai_review.run_pass(
                client=client,
                spec=ai_review.PASSES["1"],
                state_dir=tmp_path / "state",
                prompts_dir=prompts_dir,
                config=config,
                diff_text=_diff_text(),
                changed_files=_changed_files(),
                elevator_matches=_no_elevator_matches(),
                model="claude-sonnet-4-6",
            )


# ---------------------------------------------------------------------------
# A.2.5: run.yaml manifest + provenance-aware skip cache
#
# These tests cover the shapes, hash helpers, atomic writers, the
# `should_skip_pass` decision (one test per invalidation input), and the
# `RunManifestBuilder` accumulator. The cycle orchestrator that consumes
# all of this lands in A.2.6; A.2.5 ships the units in isolation.
# ---------------------------------------------------------------------------


def _make_provenance(**overrides):
    """Construct a PassProvenance with sensible defaults.

    Tests override only the field they want to vary so each invalidation
    test is a single-line delta against the baseline.
    """
    base = {
        "pass_id": "1",
        "diff_hash": "d" * 64,
        "prompt_hash": "p" * 64,
        "config_hash": "c" * 64,
        "model": "claude-sonnet-4-6",
        "tool_schema_hash": "t" * 64,
        "input_file_hashes": {},
        "output_filename": "findings-bp.yaml",
        "generated_at": "2026-05-16T00:00:00Z",
    }
    base.update(overrides)
    return ai_review.PassProvenance(**base)


def _make_diff_metadata(**overrides):
    base = {
        "diff_hash": "d" * 64,
        "diff_truncated": False,
        "diff_original_chars": 200,
        "diff_reviewed_chars": 200,
    }
    base.update(overrides)
    return ai_review.DiffMetadata(**base)


def _make_run_manifest(**overrides):
    base = {
        "branch": "feature-x",
        "base_ref": "origin/main",
        "merge_base": "abc123",
        "head_sha": "def456",
        "diff_hash": "d" * 64,
        "config_hash": "c" * 64,
        "generated_at": "2026-05-16T00:00:00Z",
    }
    base.update(overrides)
    return ai_review.RunManifest(**base)


class TestHashTextHelper:
    """hash_text: stable sha256 of utf-8-encoded text.

    Used for diff content, post-strip prompt content, and prior-pass
    output files. Stability across runs is the load-bearing property.
    """

    def test_returns_64_char_hex(self):
        assert len(ai_review.hash_text("anything")) == 64

    def test_stable_across_calls(self):
        assert ai_review.hash_text("hello") == ai_review.hash_text("hello")

    def test_differs_on_byte_change(self):
        assert ai_review.hash_text("hello") != ai_review.hash_text("hellp")

    def test_empty_string_is_well_defined(self):
        # sha256 of empty bytes — known value, anchors against silent
        # behaviour change in a future implementation.
        expected = (
            "e3b0c44298fc1c149afbf4c8996fb924"
            "27ae41e4649b934ca495991b7852b855"
        )
        assert ai_review.hash_text("") == expected

    def test_handles_non_ascii_utf8(self):
        # Non-ASCII content survives encoding; differs from its ASCII
        # equivalent because the byte sequences differ.
        a = ai_review.hash_text("café")
        b = ai_review.hash_text("cafe")
        assert a != b
        assert len(a) == 64

    def test_handles_diff_truncation_boundary(self):
        # The diff hash is computed AFTER truncation. Two diffs that
        # share the first 100k chars but differ in their tail produce
        # the SAME hash when both are truncated to that prefix.
        prefix = "a" * 1000
        h1 = ai_review.hash_text(prefix)
        h2 = ai_review.hash_text(prefix)
        assert h1 == h2


class TestHashJsonHelper:
    """hash_json: stable sha256 of canonicalized JSON.

    Used for config excerpts and tool schemas. The load-bearing property
    is dict-key-order invariance, so reordering YAML keys in config does
    not invalidate the cache.
    """

    def test_returns_64_char_hex(self):
        assert len(ai_review.hash_json({"x": 1})) == 64

    def test_key_order_invariant(self):
        a = ai_review.hash_json({"a": 1, "b": 2})
        b = ai_review.hash_json({"b": 2, "a": 1})
        assert a == b

    def test_nested_key_order_invariant(self):
        # Recursive sort_keys=True canonicalization handles nested dicts.
        a = ai_review.hash_json({"outer": {"a": 1, "b": 2}, "z": 3})
        b = ai_review.hash_json({"z": 3, "outer": {"b": 2, "a": 1}})
        assert a == b

    def test_value_change_invalidates(self):
        a = ai_review.hash_json({"x": 1})
        b = ai_review.hash_json({"x": 2})
        assert a != b

    def test_list_order_matters(self):
        # Lists are NOT reordered — order is semantic for pass schedules,
        # canaries, etc. Verify the behavioural contract explicitly.
        a = ai_review.hash_json([1, 2, 3])
        b = ai_review.hash_json([3, 2, 1])
        assert a != b


class TestTokenUsageModel:
    """TokenUsage: per-pass token accounting aggregated into run.yaml."""

    def test_defaults_are_zero(self):
        tu = ai_review.TokenUsage()
        assert tu.input_tokens == 0
        assert tu.output_tokens == 0
        assert tu.cache_creation_input_tokens == 0
        assert tu.cache_read_input_tokens == 0

    def test_add_combines_all_fields(self):
        a = ai_review.TokenUsage(
            input_tokens=10,
            output_tokens=20,
            cache_creation_input_tokens=30,
            cache_read_input_tokens=40,
        )
        b = ai_review.TokenUsage(
            input_tokens=1,
            output_tokens=2,
            cache_creation_input_tokens=3,
            cache_read_input_tokens=4,
        )
        c = a.add(b)
        assert c.input_tokens == 11
        assert c.output_tokens == 22
        assert c.cache_creation_input_tokens == 33
        assert c.cache_read_input_tokens == 44

    def test_add_does_not_mutate_either_operand(self):
        a = ai_review.TokenUsage(input_tokens=10)
        b = ai_review.TokenUsage(input_tokens=1)
        a.add(b)
        assert a.input_tokens == 10
        assert b.input_tokens == 1

    def test_negative_values_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ai_review.TokenUsage(input_tokens=-1)


class TestOverrideAuditModel:
    """OverrideAudit: --override-elevators audit block."""

    def test_default_inactive(self):
        oa = ai_review.OverrideAudit()
        assert oa.active is False
        assert oa.forced_depth is None
        assert oa.elevator_matches == []
        assert oa.audit_note == ""

    def test_records_active_override(self):
        oa = ai_review.OverrideAudit(
            active=True,
            forced_depth="quick",
            elevator_matches=["auth", "migrations"],
            audit_note="explicit override by user",
        )
        assert oa.active is True
        assert oa.forced_depth == "quick"
        assert oa.elevator_matches == ["auth", "migrations"]


class TestCacheFlagsModel:
    """CacheFlags: which caching paths were enabled this run."""

    def test_default_both_enabled(self):
        cf = ai_review.CacheFlags()
        assert cf.prompt_cache_enabled is True
        assert cf.diff_cache_enabled is True

    def test_separately_disablable(self):
        # --no-prompt-cache and --no-diff-cache are independent flags
        # (A.2.1 contract). The model mirrors that independence.
        cf = ai_review.CacheFlags(
            prompt_cache_enabled=False, diff_cache_enabled=True
        )
        assert cf.prompt_cache_enabled is False
        assert cf.diff_cache_enabled is True


class TestDiffMetadataModel:
    """DiffMetadata: per-run diff stats recorded once."""

    def test_basic_construction(self):
        dm = ai_review.DiffMetadata(diff_hash="d" * 64)
        assert dm.diff_hash == "d" * 64
        assert dm.diff_truncated is False
        assert dm.diff_original_chars == 0
        assert dm.diff_reviewed_chars == 0

    def test_truncation_metadata_round_trip(self):
        dm = ai_review.DiffMetadata(
            diff_hash="d" * 64,
            diff_truncated=True,
            diff_original_chars=128734,
            diff_reviewed_chars=100000,
        )
        assert dm.diff_truncated is True
        assert dm.diff_original_chars == 128734
        assert dm.diff_reviewed_chars == 100000

    def test_negative_char_counts_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ai_review.DiffMetadata(diff_hash="d" * 64, diff_original_chars=-1)


class TestNowIso8601Utc:
    """now_iso8601_utc: deterministic timestamp format for YAML round-trips."""

    def test_format_matches_z_suffix(self):
        import re as _re

        ts = ai_review.now_iso8601_utc()
        # YYYY-MM-DDTHH:MM:SSZ (no fractional seconds, no offset).
        assert _re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", ts)

    def test_yaml_round_trip_preserves_string(self):
        ts = ai_review.now_iso8601_utc()
        # Round-trip through YAML; the value must come back as a string,
        # not as a Python datetime object (which would break manifest
        # comparison and require special-casing on read).
        loaded = yaml.safe_load(yaml.safe_dump({"t": ts}))
        assert loaded["t"] == ts
        assert isinstance(loaded["t"], str)


# ---------------------------------------------------------------------------
# RunManifest and PassProvenance models
# ---------------------------------------------------------------------------


class TestRunManifestModel:
    def test_required_fields_construct(self):
        rm = _make_run_manifest()
        assert rm.schema_version == 1
        assert rm.branch == "feature-x"
        assert rm.changed_files == []
        assert rm.executed_passes == []
        assert rm.skipped_passes == []

    def test_schema_version_rejects_other(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            _make_run_manifest(schema_version=2)

    def test_defaults_for_optional_fields(self):
        rm = _make_run_manifest()
        # Token usage and prompt_hashes default to empty dicts so the
        # builder can populate them incrementally without pre-seeding.
        assert rm.prompt_hashes == {}
        assert rm.models == {}
        assert rm.token_usage == {}
        # Override defaults to inactive.
        assert rm.override.active is False
        # Both caches default to enabled.
        assert rm.cache.prompt_cache_enabled is True
        assert rm.cache.diff_cache_enabled is True

    def test_yaml_round_trip_preserves_all_fields(self, tmp_path):
        rm = _make_run_manifest(
            prompt_hashes={"1": "p1", "2": "p2"},
            models={"1": "claude-sonnet-4-6", "2": "claude-opus-4-7"},
            executed_passes=["1", "2"],
            skipped_passes=["4"],
            token_usage={
                "1": ai_review.TokenUsage(
                    input_tokens=100,
                    output_tokens=50,
                    cache_creation_input_tokens=10,
                    cache_read_input_tokens=200,
                ),
            },
            override=ai_review.OverrideAudit(
                active=True,
                forced_depth="quick",
                elevator_matches=["auth"],
                audit_note="manual",
            ),
            diff_truncated=True,
            diff_original_chars=120000,
            diff_reviewed_chars=100000,
            changed_files=[
                {"path": "a.py", "status": "M", "old_path": None}
            ],
        )
        path = tmp_path / "run.yaml"
        path.write_text(
            yaml.safe_dump(rm.model_dump(by_alias=True), sort_keys=False)
        )
        loaded = ai_review.RunManifest.model_validate(
            yaml.safe_load(path.read_text())
        )
        # Nested TokenUsage and OverrideAudit must reconstruct as the
        # right model types, not stay as dicts.
        assert isinstance(loaded.token_usage["1"], ai_review.TokenUsage)
        assert loaded.token_usage["1"].cache_read_input_tokens == 200
        assert isinstance(loaded.override, ai_review.OverrideAudit)
        assert loaded.override.active is True
        assert loaded.override.elevator_matches == ["auth"]
        # Truncation metadata survives intact.
        assert loaded.diff_truncated is True
        assert loaded.diff_reviewed_chars == 100000
        # Pass schedule order preserved.
        assert loaded.executed_passes == ["1", "2"]
        assert loaded.skipped_passes == ["4"]


class TestPassProvenanceModel:
    def test_required_fields_construct(self):
        p = _make_provenance()
        assert p.schema_version == 1
        assert p.pass_id == "1"
        assert p.input_file_hashes == {}

    def test_schema_version_rejects_other(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            _make_provenance(schema_version=99)

    def test_cache_key_excludes_generated_at(self):
        """generated_at always differs between runs; it MUST NOT be part
        of the skip decision or the cache would never hit.
        """
        p = _make_provenance()
        assert "generated_at" not in p.cache_key_fields()

    def test_cache_key_excludes_output_filename(self):
        """output_filename is deterministic from pass_id and recorded for
        audit, but not part of the skip key (the existence-on-disk check
        carries that load).
        """
        p = _make_provenance()
        assert "output_filename" not in p.cache_key_fields()

    def test_cache_key_contains_all_invalidation_inputs(self):
        p = _make_provenance()
        key = p.cache_key_fields()
        assert set(key.keys()) == {
            "pass_id",
            "diff_hash",
            "prompt_hash",
            "config_hash",
            "model",
            "tool_schema_hash",
            "input_file_hashes",
        }

    def test_cache_key_input_file_hashes_is_a_copy(self):
        """Mutating the returned dict must not change the model."""
        p = _make_provenance(input_file_hashes={"findings-bp.yaml": "abc"})
        key = p.cache_key_fields()
        key["input_file_hashes"]["findings-bp.yaml"] = "mutated"
        assert p.input_file_hashes["findings-bp.yaml"] == "abc"

    def test_yaml_round_trip_preserves_input_file_hashes(self, tmp_path):
        p = _make_provenance(
            pass_id="3",
            input_file_hashes={
                "findings-bp.yaml": "h1" * 32,
                "findings-adv.yaml": "h2" * 32,
                "findings-adv-security.yaml": "h3" * 32,
            },
        )
        path = tmp_path / "pass-3.yaml"
        path.write_text(
            yaml.safe_dump(p.model_dump(by_alias=True), sort_keys=False)
        )
        loaded = ai_review.PassProvenance.model_validate(
            yaml.safe_load(path.read_text())
        )
        assert loaded.input_file_hashes == p.input_file_hashes


# ---------------------------------------------------------------------------
# Provenance path mapping
# ---------------------------------------------------------------------------


class TestProvenanceFilenameMapping:
    """Pass-id "2.5" must become "pass-2-5.yaml" on disk because file
    systems and shells dislike dots in stems; the YAML *content* keeps
    the semantic id "2.5".
    """

    def test_pass_2_5_written_to_pass_2_5_yaml(self, tmp_path):
        prov = _make_provenance(
            pass_id="2.5",
            output_filename="findings-adv-security.yaml",
        )
        path = ai_review.write_pass_provenance(tmp_path, prov)
        assert path.name == "pass-2-5.yaml"
        assert path.parent.name == ai_review.CACHE_DIRNAME

    def test_other_pass_ids_unchanged(self, tmp_path):
        for pid in ("0", "1", "2", "3", "4"):
            prov = _make_provenance(pass_id=pid)
            path = ai_review.write_pass_provenance(tmp_path / pid, prov)
            assert path.name == f"pass-{pid}.yaml"

    def test_read_back_via_same_pass_id(self, tmp_path):
        prov = _make_provenance(pass_id="2.5", output_filename="findings-adv-security.yaml")
        ai_review.write_pass_provenance(tmp_path, prov)
        # read with the semantic id "2.5" (not the filename stem "2-5")
        loaded = ai_review.read_pass_provenance(tmp_path, "2.5")
        assert loaded is not None
        assert loaded.pass_id == "2.5"


# ---------------------------------------------------------------------------
# should_skip_pass: one test per invalidation input
# ---------------------------------------------------------------------------


class TestShouldSkipPass:
    def _output_present(self, tmp_path, filename="findings-bp.yaml"):
        out = tmp_path / filename
        out.write_text("schema_version: 1\nfindings: []\n")
        return out

    def test_no_previous_does_not_skip(self, tmp_path):
        cand = _make_provenance()
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=None, candidate=cand, output_path=out
        ) is False

    def test_same_provenance_and_output_present_skips(self, tmp_path):
        prev = _make_provenance()
        cand = _make_provenance()
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is True

    def test_output_missing_does_not_skip(self, tmp_path):
        """If the adopter deleted findings-bp.yaml to force a re-run, the
        cache must NOT lie about the output still being there.
        """
        prev = _make_provenance()
        cand = _make_provenance()
        out = tmp_path / "findings-bp.yaml"
        assert not out.exists()
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_diff_hash_change_invalidates(self, tmp_path):
        prev = _make_provenance()
        cand = _make_provenance(diff_hash="e" * 64)
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_prompt_hash_change_invalidates(self, tmp_path):
        prev = _make_provenance()
        cand = _make_provenance(prompt_hash="q" * 64)
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_config_hash_change_invalidates(self, tmp_path):
        prev = _make_provenance()
        cand = _make_provenance(config_hash="z" * 64)
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_model_change_invalidates(self, tmp_path):
        """Per-pass model override (e.g. --model-pass-1=claude-opus-4-7)
        must rerun the pass — the cached output came from a different model.
        """
        prev = _make_provenance(model="claude-sonnet-4-6")
        cand = _make_provenance(model="claude-opus-4-7")
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_tool_schema_hash_change_invalidates(self, tmp_path):
        """Schema evolution (added field, tightened constraint) must
        rerun the pass — the cached output may no longer validate.
        """
        prev = _make_provenance()
        cand = _make_provenance(tool_schema_hash="u" * 64)
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_input_file_hashes_change_invalidates(self, tmp_path):
        """When an upstream pass's output changes, downstream skip
        decisions must invalidate — Pass 3 must rerun if Pass 1's
        findings file changed.
        """
        prev = _make_provenance(
            input_file_hashes={"findings-bp.yaml": "a" * 64}
        )
        cand = _make_provenance(
            input_file_hashes={"findings-bp.yaml": "b" * 64}
        )
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_input_file_hashes_addition_invalidates(self, tmp_path):
        """An added input (e.g. paranoid depth wired in Pass 2.5's
        findings into Pass 3's inputs) is also a cache-miss.
        """
        prev = _make_provenance(
            input_file_hashes={"findings-bp.yaml": "a" * 64}
        )
        cand = _make_provenance(
            input_file_hashes={
                "findings-bp.yaml": "a" * 64,
                "findings-adv-security.yaml": "b" * 64,
            }
        )
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is False

    def test_generated_at_alone_does_not_invalidate(self, tmp_path):
        """The only field that ALWAYS differs between runs is
        generated_at. If everything else matches and output exists,
        we MUST skip — otherwise the cache would never hit.
        """
        prev = _make_provenance(generated_at="2026-05-15T00:00:00Z")
        cand = _make_provenance(generated_at="2026-05-16T00:00:00Z")
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is True

    def test_output_filename_alone_does_not_invalidate(self, tmp_path):
        """output_filename is deterministic from pass_id; recording it is
        for audit, not for the skip key.
        """
        prev = _make_provenance(output_filename="findings-bp.yaml")
        cand = _make_provenance(output_filename="findings-bp.yaml")
        out = self._output_present(tmp_path)
        assert ai_review.should_skip_pass(
            previous=prev, candidate=cand, output_path=out
        ) is True


# ---------------------------------------------------------------------------
# Atomic writers + readers
# ---------------------------------------------------------------------------


class TestAtomicWriters:
    def test_write_run_manifest_creates_state_dir(self, tmp_path):
        state = tmp_path / "deeply" / "nested" / "state"
        rm = _make_run_manifest()
        path = ai_review.write_run_manifest(state, rm)
        assert path == state / ai_review.RUN_MANIFEST_FILENAME
        assert path.is_file()
        # Parent dirs created on demand — adopter doesn't have to
        # pre-create docs/ai/state/<branch>/.
        assert state.is_dir()

    def test_write_pass_provenance_creates_cache_dir(self, tmp_path):
        prov = _make_provenance()
        path = ai_review.write_pass_provenance(tmp_path, prov)
        assert path.parent == tmp_path / ai_review.CACHE_DIRNAME
        assert path.parent.is_dir()

    def test_atomic_write_leaves_no_tmp_file(self, tmp_path):
        """The temp file used for the atomic os.replace path must NOT
        remain after a successful write — leaving .tmp around would
        confuse adopters auditing the state directory.
        """
        ai_review.write_run_manifest(tmp_path, _make_run_manifest())
        leftovers = list(tmp_path.glob("*.tmp"))
        assert leftovers == []

    def test_read_run_manifest_returns_none_when_missing(self, tmp_path):
        assert ai_review.read_run_manifest(tmp_path) is None

    def test_read_pass_provenance_returns_none_when_missing(self, tmp_path):
        assert ai_review.read_pass_provenance(tmp_path, "1") is None

    def test_round_trip_run_manifest(self, tmp_path):
        rm = _make_run_manifest(
            executed_passes=["1", "3", "4"],
            skipped_passes=["2"],
            models={"1": "claude-sonnet-4-6"},
            prompt_hashes={"1": "abc"},
        )
        ai_review.write_run_manifest(tmp_path, rm)
        loaded = ai_review.read_run_manifest(tmp_path)
        assert loaded is not None
        assert loaded.executed_passes == ["1", "3", "4"]
        assert loaded.skipped_passes == ["2"]
        assert loaded.models == {"1": "claude-sonnet-4-6"}
        assert loaded.prompt_hashes == {"1": "abc"}

    def test_round_trip_pass_provenance(self, tmp_path):
        prov = _make_provenance(
            pass_id="3",
            input_file_hashes={"findings-bp.yaml": "h" * 64},
            output_filename="findings-final.yaml",
        )
        ai_review.write_pass_provenance(tmp_path, prov)
        loaded = ai_review.read_pass_provenance(tmp_path, "3")
        assert loaded is not None
        assert loaded.pass_id == "3"
        assert loaded.input_file_hashes == {"findings-bp.yaml": "h" * 64}
        assert loaded.output_filename == "findings-final.yaml"

    def test_overwrite_run_manifest_replaces_atomically(self, tmp_path):
        """Re-writing run.yaml mid-cycle must replace the old contents
        without ever leaving the path in a half-written state.
        """
        first = _make_run_manifest(executed_passes=["1"])
        ai_review.write_run_manifest(tmp_path, first)
        second = _make_run_manifest(executed_passes=["1", "2", "3"])
        ai_review.write_run_manifest(tmp_path, second)
        loaded = ai_review.read_run_manifest(tmp_path)
        assert loaded.executed_passes == ["1", "2", "3"]
        # Still no .tmp leftover after the overwrite.
        assert list(tmp_path.glob("*.tmp")) == []


# ---------------------------------------------------------------------------
# RunManifestBuilder
# ---------------------------------------------------------------------------


class TestRunManifestBuilder:
    def _builder(self, **overrides):
        defaults = {
            "branch": "feature-x",
            "base_ref": "origin/main",
            "merge_base": "abc123",
            "head_sha": "def456",
            "diff_metadata": _make_diff_metadata(),
            "changed_files": [ai_review.ChangedFile(path="x.py", status="M")],
            "config_hash": "c" * 64,
            "cache": ai_review.CacheFlags(),
        }
        defaults.update(overrides)
        return ai_review.RunManifestBuilder(**defaults)

    def test_build_emits_valid_run_manifest(self):
        rm = self._builder().build()
        assert isinstance(rm, ai_review.RunManifest)
        assert rm.schema_version == 1
        assert rm.branch == "feature-x"
        assert rm.base_ref == "origin/main"
        assert rm.diff_hash == "d" * 64
        assert rm.config_hash == "c" * 64

    def test_changed_files_serialized_to_dicts(self):
        b = self._builder(
            changed_files=[
                ai_review.ChangedFile(path="a.py", status="M"),
                ai_review.ChangedFile(
                    path="b.py", status="R", old_path="old-b.py"
                ),
            ]
        )
        rm = b.build()
        assert rm.changed_files == [
            {"path": "a.py", "status": "M", "old_path": None},
            {"path": "b.py", "status": "R", "old_path": "old-b.py"},
        ]

    def test_record_pass_executed_appears_in_executed_list(self):
        b = self._builder()
        b.record_pass(
            pass_id="1",
            provenance=_make_provenance(pass_id="1", prompt_hash="p1"),
            model="claude-sonnet-4-6",
            skipped=False,
            token_usage=ai_review.TokenUsage(input_tokens=100, output_tokens=50),
        )
        rm = b.build()
        assert rm.executed_passes == ["1"]
        assert rm.skipped_passes == []
        assert rm.prompt_hashes == {"1": "p1"}
        assert rm.models == {"1": "claude-sonnet-4-6"}
        assert rm.token_usage["1"].input_tokens == 100

    def test_record_pass_skipped_appears_in_skipped_list(self):
        b = self._builder()
        b.record_pass(
            pass_id="2",
            provenance=_make_provenance(pass_id="2"),
            model="claude-opus-4-7",
            skipped=True,
        )
        rm = b.build()
        assert rm.executed_passes == []
        assert rm.skipped_passes == ["2"]
        # Skipped pass has NO token usage — the LLM was never called.
        assert "2" not in rm.token_usage

    def test_record_pass_preserves_schedule_order(self):
        """The manifest's executed_passes list reads top-to-bottom in
        the order the cycle ran them — order is part of the audit story.
        """
        b = self._builder()
        for pid in ["1", "2", "2.5", "3", "4"]:
            b.record_pass(
                pass_id=pid,
                provenance=_make_provenance(pass_id=pid),
                model="claude-sonnet-4-6",
                skipped=False,
            )
        rm = b.build()
        assert rm.executed_passes == ["1", "2", "2.5", "3", "4"]

    def test_override_default_inactive(self):
        rm = self._builder().build()
        assert rm.override.active is False

    def test_override_propagates_to_manifest(self):
        b = self._builder(
            override=ai_review.OverrideAudit(
                active=True,
                forced_depth="quick",
                elevator_matches=["auth"],
                audit_note="explicit --override-elevators on hotfix branch",
            )
        )
        rm = b.build()
        assert rm.override.active is True
        assert rm.override.forced_depth == "quick"
        assert rm.override.elevator_matches == ["auth"]

    def test_diff_truncation_metadata_propagates(self):
        b = self._builder(
            diff_metadata=_make_diff_metadata(
                diff_truncated=True,
                diff_original_chars=128734,
                diff_reviewed_chars=100000,
            )
        )
        rm = b.build()
        assert rm.diff_truncated is True
        assert rm.diff_original_chars == 128734
        assert rm.diff_reviewed_chars == 100000

    def test_cache_flags_propagate(self):
        b = self._builder(
            cache=ai_review.CacheFlags(
                prompt_cache_enabled=False, diff_cache_enabled=False
            )
        )
        rm = b.build()
        assert rm.cache.prompt_cache_enabled is False
        assert rm.cache.diff_cache_enabled is False

    def test_built_manifest_round_trips_through_yaml(self, tmp_path):
        """End-to-end: builder -> build -> write -> read produces the
        same content. This is the integration the A.2.6 cycle will rely
        on, so verify it before A.2.6 starts.
        """
        b = self._builder()
        b.record_pass(
            pass_id="1",
            provenance=_make_provenance(pass_id="1", prompt_hash="p1"),
            model="claude-sonnet-4-6",
            skipped=False,
            token_usage=ai_review.TokenUsage(
                input_tokens=10, output_tokens=5, cache_read_input_tokens=100
            ),
        )
        b.record_pass(
            pass_id="4",
            provenance=_make_provenance(pass_id="4"),
            model="claude-sonnet-4-6",
            skipped=True,
        )
        rm = b.build()
        ai_review.write_run_manifest(tmp_path, rm)
        loaded = ai_review.read_run_manifest(tmp_path)
        assert loaded is not None
        assert loaded.executed_passes == ["1"]
        assert loaded.skipped_passes == ["4"]
        assert loaded.token_usage["1"].cache_read_input_tokens == 100


# ===========================================================================
# A.2.6 - Pass 0 triage, depth dispatch, cycle orchestration
# ===========================================================================


SAMPLE_TRIAGE_PATH = _FIXTURES / "sample-triage.yaml"


# ---------------------------------------------------------------------------
# Pure resolvers: resolve_effective_depth, resolve_model_for_pass
# ---------------------------------------------------------------------------


class TestResolveEffectiveDepth:
    """Pure-function depth resolution. No git, no LLM, no filesystem.

    These tests pin the depth-selection contract that the cycle and CLI
    layers depend on: explicit beats auto, floor beats requested, and
    --override-elevators is honored only for explicit cli_depth.
    """

    def _auth_matches(self):
        config = _load_sample_config()
        files = [ai_review.ChangedFile(path="src/auth/login.go", status="M")]
        return ai_review.match_elevators(files, config.elevators)

    def test_explicit_with_no_floor(self):
        result = ai_review.resolve_effective_depth(
            cli_depth="standard",
            elevator_matches=[],
            override_elevators=False,
            pass_zero_recommendation=None,
        )
        assert result.effective == "standard"
        assert result.floor is None
        assert result.override.active is False

    def test_explicit_above_floor_keeps_requested(self):
        result = ai_review.resolve_effective_depth(
            cli_depth="paranoid",
            elevator_matches=self._auth_matches(),
            override_elevators=False,
            pass_zero_recommendation=None,
        )
        assert result.effective == "paranoid"
        assert result.floor == "thorough"
        assert result.override.active is False

    def test_explicit_at_floor_keeps_requested(self):
        result = ai_review.resolve_effective_depth(
            cli_depth="thorough",
            elevator_matches=self._auth_matches(),
            override_elevators=False,
            pass_zero_recommendation=None,
        )
        assert result.effective == "thorough"

    def test_explicit_below_floor_without_override_raises(self):
        with pytest.raises(ai_review.DepthBelowFloor) as exc_info:
            ai_review.resolve_effective_depth(
                cli_depth="quick",
                elevator_matches=self._auth_matches(),
                override_elevators=False,
                pass_zero_recommendation=None,
            )
        # Message must name both depths so the adopter can act on it.
        assert "quick" in str(exc_info.value)
        assert "thorough" in str(exc_info.value)
        assert exc_info.value.requested == "quick"
        assert exc_info.value.floor == "thorough"
        assert "auth" in exc_info.value.elevator_rule_ids

    def test_explicit_below_floor_with_override_honored(self):
        result = ai_review.resolve_effective_depth(
            cli_depth="quick",
            elevator_matches=self._auth_matches(),
            override_elevators=True,
            pass_zero_recommendation=None,
        )
        assert result.effective == "quick"
        assert result.override.active is True
        assert result.override.forced_depth == "quick"
        assert "auth" in result.override.elevator_matches
        # Audit note mentions both the requested and the bypassed floor.
        assert "quick" in result.override.audit_note
        assert "thorough" in result.override.audit_note

    def test_auto_uses_pass_zero_recommendation_when_no_floor(self):
        result = ai_review.resolve_effective_depth(
            cli_depth="auto",
            elevator_matches=[],
            override_elevators=False,
            pass_zero_recommendation="paranoid",
        )
        assert result.effective == "paranoid"
        assert result.pass_zero_recommendation == "paranoid"
        assert result.override.active is False

    def test_auto_floor_overrides_recommendation(self):
        """If Pass 0 says quick but auth/ is touched, the floor (thorough) wins."""
        result = ai_review.resolve_effective_depth(
            cli_depth="auto",
            elevator_matches=self._auth_matches(),
            override_elevators=False,
            pass_zero_recommendation="quick",
        )
        assert result.effective == "thorough"
        assert result.floor == "thorough"
        assert result.pass_zero_recommendation == "quick"
        assert result.override.active is False

    def test_auto_recommendation_above_floor_wins(self):
        result = ai_review.resolve_effective_depth(
            cli_depth="auto",
            elevator_matches=self._auth_matches(),
            override_elevators=False,
            pass_zero_recommendation="paranoid",
        )
        assert result.effective == "paranoid"

    def test_auto_requires_pass_zero_recommendation(self):
        with pytest.raises(ValueError, match=r"pass_zero_recommendation"):
            ai_review.resolve_effective_depth(
                cli_depth="auto",
                elevator_matches=[],
                override_elevators=False,
                pass_zero_recommendation=None,
            )

    def test_auto_with_override_elevators_still_respects_floor(self):
        """--override-elevators is a no-op for --depth=auto: the human did
        not type a specific depth, so there is nothing to override against.
        The floor still rules.
        """
        result = ai_review.resolve_effective_depth(
            cli_depth="auto",
            elevator_matches=self._auth_matches(),
            override_elevators=True,
            pass_zero_recommendation="quick",
        )
        assert result.effective == "thorough"
        assert result.override.active is False

    def test_unknown_cli_depth_raises(self):
        with pytest.raises(ValueError, match=r"unknown cli_depth"):
            ai_review.resolve_effective_depth(
                cli_depth="ultraparanoid",
                elevator_matches=[],
                override_elevators=False,
                pass_zero_recommendation=None,
            )


class TestResolveModelForPass:
    """Five-tier precedence resolution for the per-pass model id.

    Order: per-pass CLI > per-pass env > global CLI > global env >
    per-pass config > global config default.
    """

    def test_per_pass_cli_wins_over_everything(self):
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass(
            "1",
            config=config,
            cli_model_per_pass="cli-per-pass",
            cli_model_global="cli-global",
            env={
                "AI_REVIEW_MODEL_PASS_1": "env-per-pass",
                "AI_REVIEW_MODEL": "env-global",
            },
        )
        assert m == "cli-per-pass"

    def test_per_pass_env_wins_over_global_cli(self):
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass(
            "1",
            config=config,
            cli_model_per_pass=None,
            cli_model_global="cli-global",
            env={
                "AI_REVIEW_MODEL_PASS_1": "env-per-pass",
                "AI_REVIEW_MODEL": "env-global",
            },
        )
        assert m == "env-per-pass"

    def test_global_cli_wins_over_global_env(self):
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass(
            "1",
            config=config,
            cli_model_global="cli-global",
            env={"AI_REVIEW_MODEL": "env-global"},
        )
        assert m == "cli-global"

    def test_global_env_wins_over_config_default(self):
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass(
            "1", config=config, env={"AI_REVIEW_MODEL": "env-global"}
        )
        assert m == "env-global"

    def test_config_per_pass_when_no_overrides(self):
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass("2", config=config, env={})
        # Per the minimal-config fixture, Pass 2 default is opus.
        assert m == "claude-opus-4-7"

    def test_pass_2_5_uses_underscore_env_var(self):
        """The dot in the semantic pass id 2.5 maps to '2_5' in the env
        var (AI_REVIEW_MODEL_PASS_2_5) because env vars can't carry dots.
        """
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass(
            "2.5",
            config=config,
            env={"AI_REVIEW_MODEL_PASS_2_5": "opus-from-env"},
        )
        assert m == "opus-from-env"

    def test_unknown_pass_id_raises(self):
        config = _load_minimal_config()
        with pytest.raises(ValueError, match=r"unknown pass_id"):
            ai_review.resolve_model_for_pass("999", config=config, env={})

    def test_empty_env_string_is_treated_as_unset(self):
        """An empty env value should NOT override; otherwise unsetting a
        var via `VAR=` on the command line would silently zero out the
        model and explode at the API.
        """
        config = _load_minimal_config()
        m = ai_review.resolve_model_for_pass(
            "1",
            config=config,
            env={"AI_REVIEW_MODEL_PASS_1": "", "AI_REVIEW_MODEL": ""},
        )
        # Should fall through to config default for Pass 1.
        assert m == config.models.pass_["1"]


# ---------------------------------------------------------------------------
# Cycle orchestration: end-to-end with a fake LLMClient
# ---------------------------------------------------------------------------


class _SequentialLLMClient:
    """LLMClient stub that returns canned tool_input keyed by tool name.

    Tests configure one response per tool (or a list when a tool may be
    called multiple times); the client returns them in order. Every call
    is recorded so tests can inspect what payload the cycle built.
    """

    def __init__(self, responses_by_tool: dict[str, dict | list[dict]]):
        self.responses: dict[str, list[dict]] = {
            k: list(v) if isinstance(v, list) else [v]
            for k, v in responses_by_tool.items()
        }
        self.calls: list[dict] = []

    def execute_tool_use(
        self,
        *,
        model,
        system_blocks,
        user_blocks,
        tools,
        tool_choice_name,
        max_tokens=4096,
    ):
        self.calls.append(
            {
                "model": model,
                "tool_choice_name": tool_choice_name,
                "user_blocks": user_blocks,
                "system_blocks": system_blocks,
            }
        )
        queue = self.responses.get(tool_choice_name)
        if not queue:
            raise AssertionError(
                f"no canned response for tool {tool_choice_name!r}; "
                f"configured: {list(self.responses)}"
            )
        tool_input = queue.pop(0) if len(queue) > 1 else queue[0]
        return ai_review.ToolUseResult(
            tool_input=tool_input,
            model=model,
            stop_reason="tool_use",
            input_tokens=10,
            output_tokens=20,
            cache_creation_input_tokens=5,
            cache_read_input_tokens=100,
        )


def _triage_response(depth: str = "standard") -> dict:
    return {
        "schema_version": 1,
        "recommended_depth": depth,
        "reasoning": "test reasoning",
        "risk_signals": ["test signal"],
    }


def _bp_findings_response(*finding_ids: str) -> dict:
    return {
        "schema_version": 1,
        "findings": [
            {
                "id": fid,
                "pass": "best-practices",
                "severity": "medium",
                "category": "logic",
                "file": "x.py",
                "line": 1,
                "claim": f"claim for {fid}",
                "confidence": "medium",
            }
            for fid in finding_ids
        ],
    }


def _adv_findings_response(*finding_ids: str) -> dict:
    return {
        "schema_version": 1,
        "findings": [
            {
                "id": fid,
                "pass": "adversarial",
                "severity": "medium",
                "category": "performance",
                "file": "x.py",
                "line": 1,
                "claim": f"adv claim for {fid}",
                "confidence": "medium",
            }
            for fid in finding_ids
        ],
    }


def _sec_findings_response(*finding_ids: str) -> dict:
    return {
        "schema_version": 1,
        "findings": [
            {
                "id": fid,
                "pass": "adversarial-security",
                "severity": "high",
                "category": "security",
                "file": "x.py",
                "line": 1,
                "claim": f"sec claim for {fid}",
                "confidence": "high",
            }
            for fid in finding_ids
        ],
    }


def _def_findings_response(*finding_ids: str) -> dict:
    return {
        "schema_version": 1,
        "findings": [
            {
                "id": fid,
                "pass": _pass_name_for_id(fid),
                "severity": "medium",
                "category": "logic",
                "file": "x.py",
                "line": 1,
                "claim": f"def claim for {fid}",
                "confidence": "medium",
                "steelman_verdict": "confirmed",
                "steelman_reason": "",
            }
            for fid in finding_ids
        ],
    }


def _pass_name_for_id(finding_id: str) -> str:
    if finding_id.startswith("BP-"):
        return "best-practices"
    if finding_id.startswith("ADV-"):
        return "adversarial"
    if finding_id.startswith("SEC-"):
        return "adversarial-security"
    return "defender"


def _synthesis_response() -> dict:
    return {
        "schema_version": 1,
        "summary": "Cycle complete.",
        "ready_for_pr_markdown": "All checks passed.",
    }


def _make_cycle_inputs(
    *,
    tmp_path,
    prompts_dir,
    client,
    config=None,
    changed_files=None,
    elevator_matches=None,
    diff_text=None,
    **overrides,
):
    """Build a CycleInputs bundle for tests.

    Tests pass in their LLM stub and (optionally) the diff/file shape
    they care about; everything else gets reasonable defaults.
    """
    config = config or _load_minimal_config()
    diff = diff_text if diff_text is not None else _diff_text()
    cf = changed_files if changed_files is not None else _changed_files()
    em = (
        elevator_matches
        if elevator_matches is not None
        else ai_review.match_elevators(cf, config.elevators)
    )
    state_dir = tmp_path / "state"
    base = {
        "client": client,
        "config": config,
        "state_dir": state_dir,
        "prompts_dir": prompts_dir,
        "diff_text": diff,
        "diff_metadata": ai_review.DiffMetadata(
            diff_hash="d" * 64,
            diff_truncated=False,
            diff_original_chars=len(diff),
            diff_reviewed_chars=len(diff),
        ),
        "changed_files": cf,
        "elevator_matches": em,
        "branch": "feature-x",
        "base_ref": "origin/main",
        "merge_base": "abc123",
        "head_sha": "def456",
        "config_hash": "c" * 64,
        "enable_prompt_cache": True,
        "enable_diff_cache": True,
        "cli_model_global": None,
        "cli_model_per_pass": None,
        "env": {},
    }
    base.update(overrides)
    return ai_review.CycleInputs(**base)


class TestRunCycleAuto:
    """`cli_depth='auto'` runs Pass 0 then dispatches by recommendation."""

    def test_auto_runs_pass_zero_then_recommended_passes(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {
                "emit_triage": _triage_response("quick"),
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(inputs, cli_depth="auto", override_elevators=False)
        assert rc == ai_review.EXIT_OK

        # Pass 0 first, then Pass 1 (because triage said quick == [1]).
        tools_called = [c["tool_choice_name"] for c in client.calls]
        assert tools_called == ["emit_triage", "submit_best_practices_findings"]

        # State files exist.
        assert (inputs.state_dir / "triage.yaml").is_file()
        assert (inputs.state_dir / "findings-bp.yaml").is_file()

        # Manifest records the schedule + Pass 0.
        manifest = ai_review.read_run_manifest(inputs.state_dir)
        assert manifest is not None
        assert manifest.executed_passes == ["0", "1"]
        assert manifest.models["0"] == "claude-sonnet-4-6"
        assert manifest.models["1"] == "claude-sonnet-4-6"

    def test_auto_floor_overrides_low_recommendation(self, tmp_path, prompts_dir):
        """Pass 0 says quick, but auth/ is touched -> floor=thorough wins.
        Cycle runs the thorough schedule [1, 2, 3, 4].
        """
        client = _SequentialLLMClient(
            {
                "emit_triage": _triage_response("quick"),
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response("BP-001", "ADV-001"),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        config = _load_sample_config()
        changed = [ai_review.ChangedFile(path="src/auth/login.go", status="M")]
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            config=config,
            changed_files=changed,
        )
        rc = ai_review.run_cycle(inputs, cli_depth="auto", override_elevators=False)
        assert rc == ai_review.EXIT_OK

        tools_called = [c["tool_choice_name"] for c in client.calls]
        assert tools_called == [
            "emit_triage",
            "submit_best_practices_findings",
            "submit_adversarial_findings",
            "submit_defender_findings",
            "emit_synthesis_draft",
        ]

        manifest = ai_review.read_run_manifest(inputs.state_dir)
        assert manifest.executed_passes == ["0", "1", "2", "3", "4"]


class TestRunCycleExplicit:
    """Explicit `--depth=X` skips Pass 0 entirely."""

    def test_quick_runs_only_pass_1(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(inputs, cli_depth="quick", override_elevators=False)
        assert rc == ai_review.EXIT_OK
        tools_called = [c["tool_choice_name"] for c in client.calls]
        assert "emit_triage" not in tools_called
        assert tools_called == ["submit_best_practices_findings"]


class TestRunCycleElevatorFloorEnforcement:
    """Explicit depth below floor: blocked by default, override audits when allowed."""

    def test_explicit_quick_on_auth_without_override_raises(
        self, tmp_path, prompts_dir
    ):
        client = _SequentialLLMClient({})
        config = _load_sample_config()
        changed = [ai_review.ChangedFile(path="src/auth/login.go", status="M")]
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            config=config,
            changed_files=changed,
        )
        with pytest.raises(ai_review.DepthBelowFloor):
            ai_review.run_cycle(
                inputs, cli_depth="quick", override_elevators=False
            )
        # No LLM was called -- failure happens before any pass dispatch.
        assert client.calls == []

    def test_explicit_quick_on_auth_with_override_runs_with_audit(
        self, tmp_path, prompts_dir
    ):
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        config = _load_sample_config()
        changed = [ai_review.ChangedFile(path="src/auth/login.go", status="M")]
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            config=config,
            changed_files=changed,
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="quick", override_elevators=True
        )
        assert rc == ai_review.EXIT_OK

        manifest = ai_review.read_run_manifest(inputs.state_dir)
        assert manifest.override.active is True
        assert manifest.override.forced_depth == "quick"
        assert "auth" in manifest.override.elevator_matches
        # The audit note carries both the requested and bypassed floor.
        assert "quick" in manifest.override.audit_note
        # Only Pass 1 actually ran (quick schedule), confirming override won.
        assert manifest.executed_passes == ["1"]


class TestRunCycleParanoid:
    """Paranoid depth executes Pass 1 + 2 + 2.5 + 3 + 4 in order."""

    def test_paranoid_runs_full_schedule(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_adversarial_security_findings": _sec_findings_response("SEC-001"),
                "submit_defender_findings": _def_findings_response(
                    "BP-001", "ADV-001", "SEC-001"
                ),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="paranoid", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK
        tools_called = [c["tool_choice_name"] for c in client.calls]
        assert tools_called == [
            "submit_best_practices_findings",
            "submit_adversarial_findings",
            "submit_adversarial_security_findings",
            "submit_defender_findings",
            "emit_synthesis_draft",
        ]


class TestRunCycleSkipCache:
    """Re-running the cycle with identical inputs hits the provenance cache."""

    def _run_initial(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        ai_review.run_cycle(inputs, cli_depth="quick", override_elevators=False)
        return inputs, client

    def test_second_run_skips_when_inputs_unchanged(self, tmp_path, prompts_dir):
        inputs, _ = self._run_initial(tmp_path, prompts_dir)

        # Second cycle: brand-new client with NO canned responses. If the
        # cycle tries to call the LLM, the stub raises -- so a successful
        # second run is itself proof the skip cache fired.
        second_client = _SequentialLLMClient({})
        second_inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=second_client,
            # Reuse the same state_dir so the prior provenance is visible.
            state_dir=inputs.state_dir,
        )
        rc = ai_review.run_cycle(
            second_inputs, cli_depth="quick", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK
        assert second_client.calls == []
        manifest = ai_review.read_run_manifest(second_inputs.state_dir)
        assert manifest.skipped_passes == ["1"]
        assert manifest.executed_passes == []

    def test_diff_change_invalidates_skip(self, tmp_path, prompts_dir):
        inputs, _ = self._run_initial(tmp_path, prompts_dir)
        # Different diff -> new diff_hash -> re-run.
        second_client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-002")}
        )
        new_diff = _diff_text() + "additional lines\n"
        second_inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=second_client,
            state_dir=inputs.state_dir,
            diff_text=new_diff,
        )
        rc = ai_review.run_cycle(
            second_inputs, cli_depth="quick", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK
        assert len(second_client.calls) == 1
        manifest = ai_review.read_run_manifest(second_inputs.state_dir)
        assert manifest.executed_passes == ["1"]
        assert manifest.skipped_passes == []

    def test_no_diff_cache_flag_forces_rerun(self, tmp_path, prompts_dir):
        inputs, _ = self._run_initial(tmp_path, prompts_dir)
        second_client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        second_inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=second_client,
            state_dir=inputs.state_dir,
            enable_diff_cache=False,
        )
        rc = ai_review.run_cycle(
            second_inputs, cli_depth="quick", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK
        # Skip cache disabled -> LLM called even though provenance matched.
        assert len(second_client.calls) == 1


class TestRunCycleColdContextPropagation:
    """Pass 1's findings produce canaries that Pass 2's payload must NOT contain."""

    def test_pass2_payload_excludes_pass1_canaries(self, tmp_path, prompts_dir):
        # Pass 1 emits an id BP-077 and a distinctive claim. Pass 2 (cold)
        # must never see either string in its API payload.
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": {
                    "schema_version": 1,
                    "findings": [
                        {
                            "id": "BP-077",
                            "pass": "best-practices",
                            "severity": "medium",
                            "category": "logic",
                            "file": "x.py",
                            "line": 1,
                            "claim": "DISTINCTIVE-CANARY-CLAIM-12345",
                            "confidence": "medium",
                        }
                    ],
                },
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response("BP-077", "ADV-001"),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        ai_review.run_cycle(
            inputs, cli_depth="thorough", override_elevators=False
        )

        # Find the Pass 2 call.
        pass2 = next(
            c for c in client.calls
            if c["tool_choice_name"] == "submit_adversarial_findings"
        )
        # Serialize the user_blocks payload to a string and search it.
        payload_str = yaml.safe_dump(pass2["user_blocks"])
        assert "BP-077" not in payload_str
        assert "DISTINCTIVE-CANARY-CLAIM-12345" not in payload_str


class TestRunCycleManifestWritten:
    """The manifest is up-to-date after every pass + once more at cycle end."""

    def test_manifest_has_token_usage_per_executed_pass(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        ai_review.run_cycle(inputs, cli_depth="quick", override_elevators=False)
        manifest = ai_review.read_run_manifest(inputs.state_dir)
        # Per-pass token usage was captured from the recording client wrapper.
        assert "1" in manifest.token_usage
        usage = manifest.token_usage["1"]
        assert usage.input_tokens == 10
        assert usage.output_tokens == 20
        assert usage.cache_read_input_tokens == 100

    def test_manifest_records_diff_metadata_from_inputs(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        ai_review.run_cycle(inputs, cli_depth="quick", override_elevators=False)
        manifest = ai_review.read_run_manifest(inputs.state_dir)
        assert manifest.diff_hash == "d" * 64
        assert manifest.branch == "feature-x"
        assert manifest.base_ref == "origin/main"
        assert manifest.head_sha == "def456"


class TestRunSinglePass:
    """`--pass=N` runs one pass; Pass 3/4 load prior findings from disk."""

    def test_single_pass_1_runs_only_pass_1(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_single_pass(inputs, pass_id="1")
        assert rc == ai_review.EXIT_OK
        assert [c["tool_choice_name"] for c in client.calls] == [
            "submit_best_practices_findings"
        ]

    def test_single_pass_3_loads_prior_findings_from_disk(
        self, tmp_path, prompts_dir
    ):
        """Pre-seed findings-bp.yaml on disk; run Pass 3 alone; verify the
        Pass 3 payload includes the prior findings.
        """
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        (state_dir / "findings-bp.yaml").write_text(
            yaml.safe_dump(_bp_findings_response("BP-099"))
        )

        client = _SequentialLLMClient(
            {"submit_defender_findings": _def_findings_response("BP-099")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            state_dir=state_dir,
        )
        rc = ai_review.run_single_pass(inputs, pass_id="3")
        assert rc == ai_review.EXIT_OK
        # The Pass 3 user_blocks must contain the prior finding loaded from disk.
        payload_str = yaml.safe_dump(client.calls[0]["user_blocks"])
        assert "BP-099" in payload_str

    def test_single_pass_3_rejects_omitted_prior_finding(
        self, tmp_path, prompts_dir
    ):
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        (state_dir / "findings-bp.yaml").write_text(
            yaml.safe_dump(_bp_findings_response("BP-099"))
        )

        client = _SequentialLLMClient(
            {"submit_defender_findings": _def_findings_response("DEF-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            state_dir=state_dir,
        )

        with pytest.raises(ValueError, match=r"omitted prior findings.*BP-099"):
            ai_review.run_single_pass(inputs, pass_id="3")

    def test_single_pass_3_rejects_missing_superseded_target(
        self, tmp_path, prompts_dir
    ):
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        (state_dir / "findings-bp.yaml").write_text(
            yaml.safe_dump(_bp_findings_response("BP-099"))
        )
        client = _SequentialLLMClient(
            {
                "submit_defender_findings": {
                    "schema_version": 1,
                    "findings": [
                        {
                            "id": "BP-099",
                            "pass": "best-practices",
                            "severity": "medium",
                            "category": "logic",
                            "file": "x.py",
                            "line": 1,
                            "claim": "superseded claim",
                            "confidence": "medium",
                            "status": "superseded",
                            "steelman_verdict": "superseded",
                            "steelman_reason": "Covered by a stronger finding.",
                            "superseded_by": "DEF-404",
                        }
                    ],
                }
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            state_dir=state_dir,
        )

        with pytest.raises(ValueError, match=r"superseded by absent target.*DEF-404"):
            ai_review.run_single_pass(inputs, pass_id="3")


# ---------------------------------------------------------------------------
# CLI integration: main() with DI seams
# ---------------------------------------------------------------------------


class _FakeGitRunner:
    """Stub git runner that returns canned outputs keyed by argv prefix.

    Tests register (argv_prefix_tuple, output_str) entries; the runner
    matches longest prefix first so specific commands beat generic ones.
    """

    def __init__(self, responses: dict[tuple, str]):
        # Sort by descending length so longer prefixes match first.
        self.responses = sorted(responses.items(), key=lambda kv: -len(kv[0]))
        self.calls: list[tuple] = []

    def __call__(self, args):
        argv = tuple(args)
        self.calls.append(argv)
        for prefix, output in self.responses:
            if argv[: len(prefix)] == prefix:
                return output
        raise subprocess.CalledProcessError(
            returncode=128, cmd=["git", *args], stderr="fake-git: no canned response"
        )


def _git_responses_for_main(diff_text: str = "diff --git a/x b/x\n") -> dict:
    """Canned git responses sufficient for main() to construct CycleInputs."""
    return {
        ("rev-parse", "--is-inside-work-tree"): "true\n",
        ("rev-parse", "--verify", "HEAD"): "deadbeef\n",
        ("rev-parse", "--abbrev-ref", "HEAD"): "feature/x\n",
        ("symbolic-ref", "refs/remotes/origin/HEAD"): "refs/remotes/origin/main\n",
        ("rev-parse", "--verify", "main"): "abc123\n",
        ("diff", "main...HEAD"): diff_text,
        ("diff", "--name-only", "main...HEAD"): "x.py\n",
        ("diff", "--name-status", "main...HEAD"): "M\tx.py\n",
        ("rev-parse", "HEAD"): "deadbeef\n",
        ("merge-base", "main", "HEAD"): "cafef00d\n",
    }


def _seed_toolkit_paths(tmp_path):
    """Create the toolkit fallback config + prompts directory inside tmp_path."""
    config_path = tmp_path / "templates" / "universal-docs" / "config.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text(MINIMAL_CONFIG_YAML)
    prompts = tmp_path / "templates" / "universal-docs" / "prompts"
    prompts.mkdir(parents=True)
    real_dir = _REPO_ROOT / "templates" / "universal-docs" / "prompts"
    for prompt_file in real_dir.glob("pass-*.md"):
        (prompts / prompt_file.name).write_text(prompt_file.read_text())
    return config_path, prompts


class TestMainDispatch:
    """End-to-end CLI tests using the client_factory + git_runner DI seams."""

    def test_no_pass_runs_cycle(self, tmp_path, monkeypatch):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=lambda config: client,
            git_runner=_FakeGitRunner(_git_responses_for_main()),
            env={},
        )
        assert rc == ai_review.EXIT_OK
        # Quick cycle ran Pass 1 once.
        assert len(client.calls) == 1
        assert client.calls[0]["tool_choice_name"] == "submit_best_practices_findings"

    def test_pass_flag_dispatches_single_pass(self, tmp_path, monkeypatch):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        rc = ai_review.main(
            ["--pass=1"],
            client_factory=lambda config: client,
            git_runner=_FakeGitRunner(_git_responses_for_main()),
            env={},
        )
        assert rc == ai_review.EXIT_OK
        assert len(client.calls) == 1

    def test_missing_git_repo_exits_script_error(self, tmp_path, monkeypatch):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        # Git runner that always fails -> base-ref resolution -> exit 2.
        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=lambda config: _SequentialLLMClient({}),
            git_runner=_FakeGitRunner({}),
            env={},
        )
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_unborn_git_repo_exits_ok_without_llm(self, tmp_path, monkeypatch):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        client = _SequentialLLMClient({})
        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=lambda config: client,
            git_runner=_FakeGitRunner(
                {("rev-parse", "--is-inside-work-tree"): "true\n"}
            ),
            env={},
        )
        assert rc == ai_review.EXIT_OK
        assert client.calls == []

    def test_anthropic_key_missing_exits_script_error(self, tmp_path, monkeypatch):
        """The default client_factory builds an Anthropic client, which
        raises RuntimeError when ANTHROPIC_API_KEY is unset. main() must
        map that to EXIT_SCRIPT_ERROR rather than crashing.
        """
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)
        # Use the default (real) client_factory but with no API key in env.
        rc = ai_review.main(
            ["--depth=quick"],
            git_runner=_FakeGitRunner(_git_responses_for_main()),
            env={},
        )
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_provider_call_error_exits_script_error(self, tmp_path, monkeypatch):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        class FailingClient:
            def execute_tool_use(self, **kwargs):
                raise ai_review.ProviderCallError("simulated provider outage")

        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=lambda config: FailingClient(),
            git_runner=_FakeGitRunner(_git_responses_for_main()),
            env={},
        )
        assert rc == ai_review.EXIT_SCRIPT_ERROR

    def test_explicit_depth_below_floor_exits_script_error(
        self, tmp_path, monkeypatch
    ):
        """--depth=quick on auth/ without --override-elevators exits 2."""
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        # Diff touches src/auth/ (matches minimal-config auth elevator).
        client = _SequentialLLMClient({})
        responses = _git_responses_for_main()
        responses[("diff", "--name-status", "main...HEAD")] = "M\tsrc/auth/login.py\n"
        responses[("diff", "--name-only", "main...HEAD")] = "src/auth/login.py\n"
        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=lambda config: client,
            git_runner=_FakeGitRunner(responses),
            env={},
        )
        assert rc == ai_review.EXIT_SCRIPT_ERROR
        # No LLM call was made: pre-flight blocked dispatch.
        assert client.calls == []

    def test_override_elevators_unlocks_explicit_low_depth(
        self, tmp_path, monkeypatch
    ):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        responses = _git_responses_for_main()
        responses[("diff", "--name-status", "main...HEAD")] = "M\tsrc/auth/login.py\n"
        responses[("diff", "--name-only", "main...HEAD")] = "src/auth/login.py\n"
        rc = ai_review.main(
            ["--depth=quick", "--override-elevators"],
            client_factory=lambda config: client,
            git_runner=_FakeGitRunner(responses),
            env={},
        )
        assert rc == ai_review.EXIT_OK
        assert len(client.calls) == 1


class TestSampleTriageFixture:
    """The fixture YAML must validate against the Triage model.

    Lightweight smoke test that guards against bit-rot in the fixture
    when the model evolves.
    """

    def test_sample_triage_validates(self):
        with SAMPLE_TRIAGE_PATH.open() as fh:
            data = yaml.safe_load(fh)
        triage = ai_review.Triage.model_validate(data)
        assert triage.recommended_depth in ai_review.DEPTH_LEVELS
        assert triage.risk_signals
        assert triage.reasoning


# ===========================================================================
# A.2.6 fixups (review follow-ups)
# ===========================================================================


class TestDeferredProviderExitCode:
    """The DeferredProviderClient stub (openai/gemini) raises NotImplementedError
    on first execute_tool_use. main() must map that to EXIT_SCRIPT_ERROR rather
    than letting the traceback escape.
    """

    def test_deferred_provider_returns_script_error(self, tmp_path, monkeypatch):
        _seed_toolkit_paths(tmp_path)
        monkeypatch.chdir(tmp_path)

        def factory(_config):
            return ai_review.DeferredProviderClient("openai")

        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=factory,
            git_runner=_FakeGitRunner(_git_responses_for_main()),
            env={},
        )
        assert rc == ai_review.EXIT_SCRIPT_ERROR


class TestPass4ConsumesOnlyFinalFindings:
    """Pass 4 in cycle mode consumes findings-final.yaml only, even when
    Pass 1/2/2.5 ran earlier. Fixes the cycle-vs-single-pass asymmetry
    that broke Pass 4's skip-cache key across invocation modes.
    """

    def test_pass4_payload_excludes_raw_pass1_findings(self, tmp_path, prompts_dir):
        # Pass 1 emits a distinctive raw claim. Pass 4 must consume only
        # Pass 3's reconciled output, not the raw Pass 1 YAML.
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": {
                    "schema_version": 1,
                    "findings": [
                        {
                            "id": "BP-101",
                            "pass": "best-practices",
                            "severity": "medium",
                            "category": "logic",
                            "file": "x.py",
                            "line": 1,
                            "claim": "RAW-PASS1-CLAIM-DISTINCTIVE",
                            "confidence": "medium",
                        }
                    ],
                },
                "submit_adversarial_findings": _adv_findings_response("ADV-101"),
                "submit_defender_findings": {
                    "schema_version": 1,
                    "findings": [
                        {
                            "id": "BP-101",
                            "pass": "best-practices",
                            "severity": "medium",
                            "category": "logic",
                            "file": "x.py",
                            "line": 1,
                            "claim": "RECONCILED-DEFENDER-CLAIM",
                            "confidence": "medium",
                            "steelman_verdict": "confirmed",
                            "steelman_reason": "",
                        },
                        {
                            "id": "ADV-101",
                            "pass": "adversarial",
                            "severity": "medium",
                            "category": "logic",
                            "file": "x.py",
                            "line": 1,
                            "claim": "RECONCILED-ADVERSARIAL-CLAIM",
                            "confidence": "medium",
                            "steelman_verdict": "confirmed",
                            "steelman_reason": "",
                        }
                    ],
                },
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        ai_review.run_cycle(
            inputs, cli_depth="thorough", override_elevators=False
        )

        # Pass 4's user_blocks must contain the reconciled (Pass 3) claim
        # but NOT the raw Pass 1 claim.
        pass4 = next(
            c for c in client.calls
            if c["tool_choice_name"] == "emit_synthesis_draft"
        )
        payload = yaml.safe_dump(pass4["user_blocks"])
        assert "RECONCILED-DEFENDER-CLAIM" in payload
        assert "BP-101" in payload
        assert "RAW-PASS1-CLAIM-DISTINCTIVE" not in payload
        assert "ADV-101" in payload

    def test_pass4_standard_depth_uses_bp_fallback_as_input_and_cache_key(
        self, tmp_path, prompts_dir
    ):
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": {
                    "schema_version": 1,
                    "findings": [
                        {
                            "id": "BP-201",
                            "pass": "best-practices",
                            "severity": "medium",
                            "category": "logic",
                            "file": "x.py",
                            "line": 1,
                            "claim": "STANDARD-BP-FALLBACK-CLAIM",
                            "confidence": "medium",
                        }
                    ],
                },
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="standard", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK

        pass4 = next(
            c for c in client.calls
            if c["tool_choice_name"] == "emit_synthesis_draft"
        )
        payload = yaml.safe_dump(pass4["user_blocks"])
        assert "STANDARD-BP-FALLBACK-CLAIM" in payload

        provenance = ai_review.read_pass_provenance(inputs.state_dir, "4")
        assert provenance is not None
        assert set(provenance.input_file_hashes) == {"findings-bp.yaml"}

    def test_pass4_skip_cache_symmetric_across_modes(self, tmp_path, prompts_dir):
        """Cycle mode runs Pass 4; then re-running JUST Pass 4 via
        --pass=4 should hit the skip cache (no LLM call) because the
        input_file_hashes key now matches across modes.
        """
        # Cycle first.
        cycle_client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response("BP-001", "ADV-001"),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        cycle_inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=cycle_client
        )
        ai_review.run_cycle(
            cycle_inputs, cli_depth="thorough", override_elevators=False
        )

        # Now invoke Pass 4 single-pass: same state_dir, no canned responses.
        # If the cache is asymmetric, the stub raises; if symmetric, the
        # cache hits and no LLM is called.
        single_client = _SequentialLLMClient({})
        single_inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=single_client,
            state_dir=cycle_inputs.state_dir,
        )
        rc = ai_review.run_single_pass(single_inputs, pass_id="4")
        assert rc == ai_review.EXIT_OK
        assert single_client.calls == []  # skip-cache hit, no LLM call


class TestPassConsumesTable:
    """The PASS_CONSUMES_FILENAMES table is the single source of truth for
    which prior outputs each pass uses as input.
    """

    def test_pass_4_declares_final_and_bp_fallback(self):
        assert ai_review.cycle.PASS_CONSUMES_FILENAMES["4"] == (
            "findings-final.yaml",
            "findings-bp.yaml",
        )

    def test_pass_3_consumes_pass_1_2_and_2_5_outputs(self):
        assert ai_review.cycle.PASS_CONSUMES_FILENAMES["3"] == (
            "findings-bp.yaml",
            "findings-adv.yaml",
            "findings-adv-security.yaml",
        )

    def test_passes_0_1_2_2_5_consume_nothing(self):
        for pid in ("0", "1", "2", "2.5"):
            assert ai_review.cycle.PASS_CONSUMES_FILENAMES[pid] == ()


class TestWarnInertFlags:
    """--override-elevators is silently ignored under --depth=auto. Surface
    the no-op as a warning so adopters know to use --depth=quick if they
    actually want the override.
    """

    def test_warns_when_override_with_auto(self, caplog):
        import argparse as _argparse

        args = _argparse.Namespace(override_elevators=True, depth="auto")
        with caplog.at_level("WARNING"):
            ai_review.cli._warn_inert_flags(args)
        warnings = [r for r in caplog.records if r.levelname == "WARNING"]
        assert len(warnings) == 1
        assert "--override-elevators" in warnings[0].getMessage()
        assert "--depth=auto" in warnings[0].getMessage()

    def test_no_warn_when_override_with_explicit_depth(self, caplog):
        import argparse as _argparse

        args = _argparse.Namespace(override_elevators=True, depth="quick")
        with caplog.at_level("WARNING"):
            ai_review.cli._warn_inert_flags(args)
        assert [r for r in caplog.records if r.levelname == "WARNING"] == []

    def test_no_warn_when_no_override(self, caplog):
        import argparse as _argparse

        args = _argparse.Namespace(override_elevators=False, depth="auto")
        with caplog.at_level("WARNING"):
            ai_review.cli._warn_inert_flags(args)
        assert [r for r in caplog.records if r.levelname == "WARNING"] == []


# ===========================================================================
# A.2.7 — Deterministic gate, Pass 4 synthesis integration, exit codes
# ===========================================================================


SAMPLE_FINDINGS_FINAL_PATH = _FIXTURES / "sample-findings-final.yaml"


def _load_findings_final() -> ai_review.FindingsFile:
    return ai_review.FindingsFile.model_validate(
        yaml.safe_load(SAMPLE_FINDINGS_FINAL_PATH.read_text())
    )


def _empty_draft() -> ai_review.SynthesisDraft:
    return ai_review.SynthesisDraft(schema_version=1, summary="")


def _draft(summary: str = "Cycle complete.", **kwargs) -> ai_review.SynthesisDraft:
    payload = {"schema_version": 1, "summary": summary, **kwargs}
    return ai_review.SynthesisDraft.model_validate(payload)


# ---------------------------------------------------------------------------
# Steelman-aware re-normalization
# ---------------------------------------------------------------------------


class TestSteelmanAwareNormalization:
    """Pass 3 may downgrade below an elevator floor only when it supplies a
    `steelman_reason`. A downgrade without a reason is treated as drift and
    re-normalized.
    """

    def _auth_matches(self):
        config = _load_sample_config()
        return ai_review.match_elevators(
            [ai_review.ChangedFile(path="src/auth/login.go", status="M")],
            config.elevators,
        )

    def _make_finding(self, **overrides) -> ai_review.Finding:
        base = {
            "id": "BP-001",
            "pass_": "best-practices",
            "severity": "medium",
            "category": "security",
            "file": "src/auth/login.go",
            "line": 1,
            "claim": "claim",
            "confidence": "medium",
            "status": "open",
            "steelman_verdict": "confirmed",
            "steelman_reason": "",
            "superseded_by": "",
            "fix_commit": "",
        }
        base.update(overrides)
        return ai_review.Finding.model_validate(
            {("pass" if k == "pass_" else k): v for k, v in base.items()}
        )

    def test_downgrade_with_steelman_reason_preserved(self):
        # Defender deliberately downgrades the auth-path finding to medium
        # with a non-empty reason -> preserved despite floor=high.
        f = self._make_finding(
            severity="medium",
            steelman_verdict="downgraded",
            steelman_reason=(
                "The asserted branch is unreachable under the deployed "
                "config; the elevator floor overstates real risk."
            ),
        )
        normalized = ai_review.apply_steelman_aware_normalization(
            [f], self._auth_matches()
        )
        assert normalized[0].severity == "medium"

    def test_downgrade_without_reason_renormalizes(self):
        # Verdict=downgraded but no reason -> treated as drift, floor wins.
        f = self._make_finding(
            severity="medium",
            steelman_verdict="downgraded",
            steelman_reason="",
        )
        normalized = ai_review.apply_steelman_aware_normalization(
            [f], self._auth_matches()
        )
        assert normalized[0].severity == "high"
        # Normalization metadata is recorded by apply_severity_floor.
        assert normalized[0].normalization is not None
        assert normalized[0].normalization.elevator_rule_id == "auth"

    def test_confirmed_downgrade_below_floor_renormalizes(self):
        # Even with a steelman_reason, verdict=confirmed is not a downgrade
        # signal -> the floor re-applies (the LLM may have written the
        # reason as commentary, not as an elevator rejection).
        f = self._make_finding(
            severity="medium",
            steelman_verdict="confirmed",
            steelman_reason="explanatory note, not an elevator rejection",
        )
        normalized = ai_review.apply_steelman_aware_normalization(
            [f], self._auth_matches()
        )
        assert normalized[0].severity == "high"

    def test_rejected_with_reason_preserved_when_below_floor(self):
        # verdict=rejected with reason -> defender explicitly rejected the
        # elevator's applicability; preserve. (The finding is inactive for
        # the gate anyway because verdict != confirmed/downgraded.)
        f = self._make_finding(
            severity="medium",
            steelman_verdict="rejected",
            steelman_reason="elevator misapplied; this path is not auth-sensitive",
        )
        normalized = ai_review.apply_steelman_aware_normalization(
            [f], self._auth_matches()
        )
        assert normalized[0].severity == "medium"

    def test_already_at_floor_is_noop(self):
        f = self._make_finding(severity="high", steelman_verdict="confirmed")
        normalized = ai_review.apply_steelman_aware_normalization(
            [f], self._auth_matches()
        )
        assert normalized[0].severity == "high"
        assert normalized[0].normalization is None

    def test_no_elevator_match_preserved(self):
        # Same finding but the file is outside any elevator path.
        f = self._make_finding(
            severity="medium",
            file="pkg/unrelated/foo.go",
        )
        normalized = ai_review.apply_steelman_aware_normalization(
            [f], self._auth_matches()
        )
        assert normalized[0].severity == "medium"


# ---------------------------------------------------------------------------
# compute_gate: per-branch-mode behavior
# ---------------------------------------------------------------------------


class TestComputeGateBranchModes:
    """compute_gate honors each branch_modifier gate mode."""

    def _findings(self):
        return list(_load_findings_final().findings)

    def _no_matches(self):
        # Disable elevator floors so the fixture severities flow through
        # unchanged. The fixture is the authoritative source for these tests.
        return []

    def test_full_mode_critical_and_high_block(self):
        findings = self._findings()
        normalized = ai_review.apply_steelman_aware_normalization(
            findings, self._no_matches()
        )
        gate = ai_review.compute_gate(
            findings=normalized,
            branch="feature/x",
            branch_pattern="feature/*",
            branch_modifier=ai_review.BranchModifier(gate="full"),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(),
            generated_at="2026-05-17T00:00:00Z",
        )
        assert gate.status == "blocked"
        assert {b.id for b in gate.blockers} == {"BP-001", "ADV-002"}
        assert gate.counts.critical == 1
        assert gate.counts.high == 1
        # Medium / low go to advisory under full mode.
        advisory_ids = {b.id for b in gate.advisory}
        assert "BP-003" in advisory_ids
        assert "BP-004" in advisory_ids
        assert "BP-007" in advisory_ids
        assert "ADV-008" in advisory_ids

    def test_critical_only_mode_high_does_not_block(self):
        findings = self._findings()
        normalized = ai_review.apply_steelman_aware_normalization(
            findings, self._no_matches()
        )
        gate = ai_review.compute_gate(
            findings=normalized,
            branch="hotfix/urgent",
            branch_pattern="hotfix/*",
            branch_modifier=ai_review.BranchModifier(
                gate="critical_only", require_hotfix_debt=True
            ),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(),
            generated_at="2026-05-17T00:00:00Z",
        )
        assert gate.status == "blocked"
        assert {b.id for b in gate.blockers} == {"BP-001"}
        # High becomes hotfix debt.
        assert gate.hotfix_debt is not None
        assert gate.hotfix_debt.required is True
        debt_ids = {b.id for b in gate.hotfix_debt.items}
        assert "ADV-002" in debt_ids

    def test_critical_only_clean_when_only_high(self):
        # Drop the critical so only the high remains; under critical_only,
        # gate should be ready (and debt records the high).
        findings = [
            f for f in self._findings() if f.severity != "critical"
        ]
        gate = ai_review.compute_gate(
            findings=findings,
            branch="hotfix/x",
            branch_pattern="hotfix/*",
            branch_modifier=ai_review.BranchModifier(
                gate="critical_only", require_hotfix_debt=True
            ),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(),
            generated_at="2026-05-17T00:00:00Z",
        )
        assert gate.status == "ready"
        assert gate.blockers == []
        assert gate.hotfix_debt is not None
        assert {b.id for b in gate.hotfix_debt.items} == {"ADV-002"}

    def test_strict_medium_blocks_release_branch(self):
        findings = self._findings()
        gate = ai_review.compute_gate(
            findings=findings,
            branch="release/v2",
            branch_pattern="release/*",
            branch_modifier=ai_review.BranchModifier(gate="strict_medium_blocks"),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(),
            generated_at="2026-05-17T00:00:00Z",
        )
        assert gate.status == "blocked"
        blocker_ids = {b.id for b in gate.blockers}
        # Critical, High, Medium all block under strict_medium_blocks.
        assert "BP-001" in blocker_ids       # critical
        assert "ADV-002" in blocker_ids      # high
        assert "BP-003" in blocker_ids       # medium
        assert "BP-007" in blocker_ids       # medium
        assert "ADV-008" in blocker_ids      # medium (defender-downgraded)
        # Low remains advisory.
        assert {b.id for b in gate.advisory} == {"BP-004"}

    def test_advisory_only_spike_branch(self):
        findings = self._findings()
        gate = ai_review.compute_gate(
            findings=findings,
            branch="spike/oauth",
            branch_pattern="spike/*",
            branch_modifier=ai_review.BranchModifier(gate="advisory_only"),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(),
            generated_at="2026-05-17T00:00:00Z",
        )
        assert gate.status == "ready"
        assert gate.blockers == []
        # Every active finding shows up as advisory.
        advisory_ids = {b.id for b in gate.advisory}
        assert "BP-001" in advisory_ids
        assert "ADV-002" in advisory_ids
        # Spike branches don't carry hotfix debt by default.
        assert gate.hotfix_debt is None

    def test_clean_findings_yields_ready(self):
        # Empty findings -> ready under any gate mode.
        for mode in ("full", "critical_only", "strict_medium_blocks", "advisory_only"):
            gate = ai_review.compute_gate(
                findings=[],
                branch="feature/x",
                branch_pattern="feature/*",
                branch_modifier=ai_review.BranchModifier(gate=mode),
                base_ref="origin/main",
                override=ai_review.OverrideAudit(),
                generated_at="2026-05-17T00:00:00Z",
            )
            assert gate.status == "ready", f"gate mode {mode} did not produce ready"
            assert gate.counts.total_active == 0

    def test_counts_use_steelman_verdict_for_rejected_and_superseded(self):
        findings = self._findings()
        gate = ai_review.compute_gate(
            findings=findings,
            branch="feature/x",
            branch_pattern="feature/*",
            branch_modifier=ai_review.BranchModifier(gate="full"),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(),
            generated_at="2026-05-17T00:00:00Z",
        )
        # ADV-005 has steelman_verdict=rejected.
        assert gate.counts.rejected == 1
        # BP-006 has steelman_verdict=superseded and status=superseded.
        assert gate.counts.superseded == 1

    def test_override_audit_carried_through(self):
        gate = ai_review.compute_gate(
            findings=[],
            branch="feature/x",
            branch_pattern="feature/*",
            branch_modifier=ai_review.BranchModifier(gate="full"),
            base_ref="origin/main",
            override=ai_review.OverrideAudit(
                active=True,
                forced_depth="quick",
                elevator_matches=["auth"],
                audit_note="test override note",
            ),
            generated_at="2026-05-17T00:00:00Z",
        )
        assert gate.override.active is True
        assert gate.override.forced_depth == "quick"
        assert gate.override.elevator_matches == ["auth"]

    def test_pending_findings_block_only_when_explicitly_active(self):
        pending = ai_review.Finding(
            id="BP-999",
            pass_="best-practices",
            severity="high",
            category="security",
            file="x.py",
            line=1,
            claim="unresolved high finding",
            confidence="high",
            status="open",
            steelman_verdict="pending",
        )
        base_kwargs = {
            "findings": [pending],
            "branch": "feature/x",
            "branch_pattern": "feature/*",
            "branch_modifier": ai_review.BranchModifier(gate="full"),
            "base_ref": "origin/main",
            "override": ai_review.OverrideAudit(),
            "generated_at": "2026-05-17T00:00:00Z",
        }

        default_gate = ai_review.compute_gate(**base_kwargs)
        fallback_gate = ai_review.compute_gate(
            **base_kwargs, pending_is_active=True
        )

        assert default_gate.status == "ready"
        assert fallback_gate.status == "blocked"
        assert fallback_gate.blockers[0].id == "BP-999"


# ---------------------------------------------------------------------------
# Pass 4 finalize: file writes + ready/blocked deletion
# ---------------------------------------------------------------------------


class TestFinalizePass4Outputs:
    """The finalizer writes gate.yaml + synthesis.md and conditionally
    writes/deletes ready-for-pr.md.
    """

    def _setup(self, tmp_path, branch_modifiers=None):
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            SAMPLE_FINDINGS_FINAL_PATH.read_text()
        )
        config = _load_sample_config()
        if branch_modifiers is not None:
            # Replace branch_modifiers without rebuilding the whole config.
            data = yaml.safe_load(SAMPLE_CONFIG_PATH.read_text())
            data["branch_modifiers"] = branch_modifiers
            config = ai_review.ReviewConfig.model_validate(data)
        return state_dir, config

    def test_ready_writes_ready_for_pr_md(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        # Use an empty findings file so the gate is ready.
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": []})
        )
        gate = ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=_draft(),
        )
        assert gate.status == "ready"
        assert (state_dir / ai_review.GATE_FILENAME).is_file()
        assert (state_dir / ai_review.SYNTHESIS_FILENAME).is_file()
        assert (state_dir / ai_review.READY_FOR_PR_FILENAME).is_file()

    def test_blocked_deletes_stale_ready_for_pr_md(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        # Pre-seed a stale ready-for-pr.md from an earlier (ready) cycle.
        stale = state_dir / ai_review.READY_FOR_PR_FILENAME
        stale.write_text("# Stale ready file from previous run\n")
        gate = ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=_draft(),
        )
        assert gate.status == "blocked"
        assert (state_dir / ai_review.GATE_FILENAME).is_file()
        assert (state_dir / ai_review.SYNTHESIS_FILENAME).is_file()
        # Stale ready file is gone.
        assert not stale.exists()

    def test_blocked_when_ready_file_absent_is_noop(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        # No pre-existing ready-for-pr.md.
        gate = ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=_draft(),
        )
        assert gate.status == "blocked"
        assert not (state_dir / ai_review.READY_FOR_PR_FILENAME).exists()

    def test_synthesis_md_includes_gate_status_from_python(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        # The LLM draft would have written "READY" if it were trusted —
        # but the fixture has critical + high findings. Python is
        # authoritative.
        draft = _draft(summary="All clear. Ready to ship!")
        ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=draft,
        )
        synthesis = (state_dir / ai_review.SYNTHESIS_FILENAME).read_text()
        # Python wrote BLOCKED despite the LLM saying ready.
        assert "Gate verdict: BLOCKED" in synthesis
        assert "BP-001" in synthesis
        assert "ADV-002" in synthesis
        # Override is not active here so the override note should NOT appear.
        assert "--override-elevators" not in synthesis

    def test_synthesis_md_records_override_note(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": []})
        )
        override = ai_review.OverrideAudit(
            active=True,
            forced_depth="quick",
            elevator_matches=["auth"],
            audit_note="override audit",
        )
        ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=override,
            draft=_draft(),
        )
        synthesis = (state_dir / ai_review.SYNTHESIS_FILENAME).read_text()
        assert "--override-elevators" in synthesis

    def test_ready_for_pr_uses_llm_text_when_provided(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": []})
        )
        custom_text = "## My custom PR body\n\nWith specific deferred items."
        ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=_draft(pr_ready_text=custom_text),
        )
        body = (state_dir / ai_review.READY_FOR_PR_FILENAME).read_text()
        assert "## My custom PR body" in body

    def test_ready_for_pr_default_when_llm_text_missing(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": []})
        )
        ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=_draft(pr_ready_text=None),
        )
        body = (state_dir / ai_review.READY_FOR_PR_FILENAME).read_text()
        assert "Ready for PR" in body
        assert "feature/x" in body

    def test_gate_yaml_is_valid_yaml_and_schema(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=[],
            override=ai_review.OverrideAudit(),
            draft=_draft(),
        )
        data = yaml.safe_load((state_dir / ai_review.GATE_FILENAME).read_text())
        gate = ai_review.GateFile.model_validate(data)
        assert gate.schema_version == 1
        assert gate.status in ("ready", "blocked")
        assert gate.branch == "feature/x"

    def test_final_findings_with_pending_verdict_fail_closed(self, tmp_path):
        state_dir, config = self._setup(tmp_path)
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump(_bp_findings_response("BP-001"))
        )

        with pytest.raises(ValueError, match=r"pending"):
            ai_review.finalize_pass4_outputs(
                state_dir=state_dir,
                config=config,
                branch="feature/x",
                base_ref="origin/main",
                elevator_matches=[],
                override=ai_review.OverrideAudit(),
                draft=_draft(),
            )

    def test_invariant_violation_when_gate_yaml_disappears(self, tmp_path, monkeypatch):
        state_dir, config = self._setup(tmp_path)
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": []})
        )

        original_write = ai_review.gate.atomic_write_yaml

        def write_then_delete(path, data):
            original_write(path, data)
            # Simulate concurrent deletion immediately after the gate write.
            if path.name == ai_review.GATE_FILENAME:
                path.unlink()

        monkeypatch.setattr(ai_review.gate, "atomic_write_yaml", write_then_delete)

        with pytest.raises(ai_review.GateInvariantViolation):
            ai_review.finalize_pass4_outputs(
                state_dir=state_dir,
                config=config,
                branch="feature/x",
                base_ref="origin/main",
                elevator_matches=[],
                override=ai_review.OverrideAudit(),
                draft=_draft(),
            )


# ---------------------------------------------------------------------------
# Gate computation uses normalized severity (not raw Pass 3 output)
# ---------------------------------------------------------------------------


class TestGateUsesNormalizedSeverity:
    """The gate counts and blocker list must reflect the
    steelman-aware-normalized severities, not the raw severities from the
    findings file.
    """

    def test_auth_path_medium_renormalized_to_high_blocks(self, tmp_path):
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        # One finding: medium on auth path, verdict=confirmed (no reason).
        # The auth elevator (severity_floor: high) should renormalize to
        # high, and under `full` gate mode it becomes a blocker.
        finding = {
            "id": "BP-100",
            "pass": "best-practices",
            "severity": "medium",
            "category": "security",
            "file": "src/auth/session.go",
            "line": 12,
            "claim": "Drift downgrade",
            "evidence": "",
            "why_it_matters": "",
            "confidence": "medium",
            "status": "open",
            "steelman_verdict": "confirmed",
            "steelman_reason": "",
            "superseded_by": "",
            "fix_commit": "",
        }
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": [finding]})
        )
        config = _load_sample_config()
        matches = ai_review.match_elevators(
            [ai_review.ChangedFile(path="src/auth/session.go", status="M")],
            config.elevators,
        )
        gate = ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=matches,
            override=ai_review.OverrideAudit(),
            draft=_draft(),
        )
        assert gate.status == "blocked"
        assert len(gate.blockers) == 1
        assert gate.blockers[0].severity == "high"

    def test_auth_path_medium_with_steelman_reason_does_not_block(self, tmp_path):
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        # Same shape but with a steelman_reason on a downgrade verdict ->
        # defender-deliberate downgrade is preserved.
        finding = {
            "id": "BP-101",
            "pass": "best-practices",
            "severity": "medium",
            "category": "security",
            "file": "src/auth/session.go",
            "line": 12,
            "claim": "Preserved downgrade",
            "evidence": "",
            "why_it_matters": "",
            "confidence": "medium",
            "status": "open",
            "steelman_verdict": "downgraded",
            "steelman_reason": "Reachability analysis shows the branch is dead.",
            "superseded_by": "",
            "fix_commit": "",
        }
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            yaml.safe_dump({"schema_version": 1, "findings": [finding]})
        )
        config = _load_sample_config()
        matches = ai_review.match_elevators(
            [ai_review.ChangedFile(path="src/auth/session.go", status="M")],
            config.elevators,
        )
        gate = ai_review.finalize_pass4_outputs(
            state_dir=state_dir,
            config=config,
            branch="feature/x",
            base_ref="origin/main",
            elevator_matches=matches,
            override=ai_review.OverrideAudit(),
            draft=_draft(),
        )
        # The finding stays medium, so it goes to advisory under full mode.
        assert gate.status == "ready"
        assert len(gate.advisory) == 1
        assert gate.advisory[0].severity == "medium"


# ---------------------------------------------------------------------------
# Cycle integration: Pass 4 -> gate -> exit code
# ---------------------------------------------------------------------------


def _def_findings_response_blocking(*ids_with_sev) -> dict:
    """Build a Pass 3 emission where each (id, severity) becomes a confirmed
    finding. Used to drive cycle tests to specific gate states.
    """
    return {
        "schema_version": 1,
        "findings": [
            {
                "id": fid,
                "pass": _pass_name_for_id(fid),
                "severity": sev,
                "category": "security",
                "file": "src/auth/login.go",
                "line": 1,
                "claim": f"claim {fid}",
                "confidence": "high",
                "status": "open",
                "steelman_verdict": "confirmed",
                "steelman_reason": "",
            }
            for fid, sev in ids_with_sev
        ],
    }


class TestCyclePass4ExitCode:
    """The cycle returns EXIT_GATE_BLOCKED when Pass 4's gate is blocked
    and EXIT_OK when ready. The LLM's SynthesisDraft cannot influence
    the exit code.
    """

    def test_thorough_with_critical_finding_blocks(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response_blocking(
                    ("BP-001", "medium"),
                    ("ADV-001", "medium"),
                    ("DEF-001", "critical")
                ),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="thorough", override_elevators=False
        )
        assert rc == ai_review.EXIT_GATE_BLOCKED
        assert (inputs.state_dir / ai_review.GATE_FILENAME).is_file()
        gate = ai_review.GateFile.model_validate(
            yaml.safe_load(
                (inputs.state_dir / ai_review.GATE_FILENAME).read_text()
            )
        )
        assert gate.status == "blocked"
        assert any(b.id == "DEF-001" for b in gate.blockers)

    def test_thorough_with_only_medium_findings_ready(self, tmp_path, prompts_dir):
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response("BP-001", "ADV-001"),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="thorough", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK
        gate = ai_review.GateFile.model_validate(
            yaml.safe_load(
                (inputs.state_dir / ai_review.GATE_FILENAME).read_text()
            )
        )
        assert gate.status == "ready"
        assert (inputs.state_dir / ai_review.READY_FOR_PR_FILENAME).is_file()

    def test_quick_depth_skips_gate(self, tmp_path, prompts_dir):
        """Quick depth has no Pass 4 -> no gate.yaml written -> EXIT_OK."""
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="quick", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK
        assert not (inputs.state_dir / ai_review.GATE_FILENAME).exists()
        assert not (inputs.state_dir / ai_review.SYNTHESIS_FILENAME).exists()

    def test_llm_synthesis_does_not_set_gate_status(self, tmp_path, prompts_dir):
        """Even if the LLM hints at a status, Python computes the verdict.

        The fake SynthesisDraft tool input carries spurious extra keys; the
        schema's `populate_by_name=False` default would simply ignore them,
        but the test confirms via the on-disk gate.yaml that Python
        produced its own status independent of the LLM payload.
        """
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response_blocking(
                    ("BP-001", "medium"),
                    ("ADV-001", "medium"),
                    ("DEF-001", "critical")
                ),
                "emit_synthesis_draft": {
                    "schema_version": 1,
                    "summary": "Looks great, ready to merge!",
                    "blocking_callouts": [],
                    "advisory_callouts": [],
                    # An LLM might be tempted to claim readiness; this
                    # field is ignored — gate.status comes from Python.
                    "status": "ready",
                    "gate": "ready",
                },
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="thorough", override_elevators=False
        )
        assert rc == ai_review.EXIT_GATE_BLOCKED
        gate = ai_review.GateFile.model_validate(
            yaml.safe_load(
                (inputs.state_dir / ai_review.GATE_FILENAME).read_text()
            )
        )
        assert gate.status == "blocked"


class TestSinglePassPass4:
    """`--pass=4` re-runs the gate after loading findings-final.yaml from disk."""

    def test_single_pass_4_runs_gate_finalize(self, tmp_path, prompts_dir):
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        # Seed findings-final.yaml so Pass 4 has input to gate on.
        (state_dir / ai_review.FINDINGS_FINAL_FILENAME).write_text(
            SAMPLE_FINDINGS_FINAL_PATH.read_text()
        )
        client = _SequentialLLMClient(
            {"emit_synthesis_draft": _synthesis_response()}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            state_dir=state_dir,
        )
        rc = ai_review.run_single_pass(inputs, pass_id="4")
        # Fixture has critical + high -> blocked.
        assert rc == ai_review.EXIT_GATE_BLOCKED
        assert (state_dir / ai_review.GATE_FILENAME).is_file()
        assert (state_dir / ai_review.SYNTHESIS_FILENAME).is_file()


# ---------------------------------------------------------------------------
# CLI exit-code mapping
# ---------------------------------------------------------------------------


class TestRawBranchModifierMatching:
    """Sanitized branch names ('feature-x') won't fnmatch slash-bearing
    config patterns ('feature/*'). The cycle must pass the raw branch to
    match_branch_modifier, not the state-directory-sanitized form.
    """

    def test_cycle_uses_raw_branch_for_modifier(self, tmp_path, prompts_dir):
        """`hotfix/urgent` (sanitized to `hotfix-urgent`) must still match
        the `hotfix/*` pattern, picking the `critical_only` gate mode.
        With a single critical finding this means EXIT_GATE_BLOCKED.
        Without raw_branch wiring, the sanitized form would silently fall
        through to `*` (full mode), but the outcome would still be blocked
        — so we additionally check the gate_mode recorded on disk.
        """
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response_blocking(
                    ("BP-001", "medium"),
                    ("ADV-001", "medium"),
                    ("DEF-001", "high")
                ),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        config = _load_sample_config()
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            config=config,
            branch="hotfix-urgent",      # sanitized form on disk
            raw_branch="hotfix/urgent",   # raw form for matching
        )
        rc = ai_review.run_cycle(
            inputs, cli_depth="thorough", override_elevators=False
        )
        gate = ai_review.GateFile.model_validate(
            yaml.safe_load(
                (inputs.state_dir / ai_review.GATE_FILENAME).read_text()
            )
        )
        # hotfix/* maps to critical_only mode; a single high finding does
        # NOT block but becomes hotfix debt.
        assert gate.gate_mode == "critical_only"
        assert gate.branch == "hotfix/urgent"
        assert gate.branch_pattern == "hotfix/*"
        assert gate.status == "ready"
        assert rc == ai_review.EXIT_OK
        assert gate.hotfix_debt is not None
        assert gate.hotfix_debt.required is True
        assert {b.id for b in gate.hotfix_debt.items} == {"DEF-001"}

    def test_cycle_falls_back_to_branch_when_raw_not_supplied(
        self, tmp_path, prompts_dir
    ):
        """When raw_branch is None (tests / older callers), the sanitized
        branch is what feeds into modifier matching. Confirms the existing
        test surface isn't broken by the new field.
        """
        client = _SequentialLLMClient(
            {"submit_best_practices_findings": _bp_findings_response("BP-001")}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        # No raw_branch -> branch_for_modifier returns inputs.branch.
        assert inputs.raw_branch is None
        assert inputs.branch_for_modifier == inputs.branch
        rc = ai_review.run_cycle(
            inputs, cli_depth="quick", override_elevators=False
        )
        assert rc == ai_review.EXIT_OK

    def test_cli_main_wires_raw_branch(self, tmp_path, monkeypatch):
        """End-to-end: cli.main() must populate CycleInputs.raw_branch
        from the unsanitized branch input so production callers benefit
        from the fix.
        """
        _seed_toolkit_paths(tmp_path)

        captured: dict = {}

        def fake_run_cycle(inputs, *, cli_depth, override_elevators):
            captured["raw_branch"] = inputs.raw_branch
            captured["branch"] = inputs.branch
            return ai_review.EXIT_OK

        monkeypatch.setattr(ai_review.cli, "run_cycle", fake_run_cycle)

        # Stub git: ANY rev-parse for branch returns 'feature/x' (with slash).
        runner = _FakeGitRunner(
            {
                **_git_responses_for_main(),
                ("rev-parse", "--abbrev-ref", "HEAD"): "feature/x\n",
            }
        )
        monkeypatch.chdir(tmp_path)
        client = _SequentialLLMClient({})
        rc = ai_review.main(
            ["--depth=quick"],
            client_factory=lambda cfg: client,
            git_runner=runner,
            env={},
        )
        assert rc == ai_review.EXIT_OK
        assert captured["raw_branch"] == "feature/x"
        assert captured["branch"] == "feature-x"


class TestGateFindingsFileFallback:
    """When findings-final.yaml is absent, gate computation must fall
    back to findings-bp.yaml (standard depth) or empty (degenerate),
    and surface the fallback in logs so adopters can spot it.
    """

    def test_standard_depth_falls_back_to_findings_bp(
        self, tmp_path, prompts_dir, caplog
    ):
        """Standard depth runs [1, 4] — Pass 3 never executes, so
        findings-final.yaml is never written. The gate writer must use
        findings-bp.yaml instead.
        """
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response_high("BP-100"),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path, prompts_dir=prompts_dir, client=client
        )
        with caplog.at_level("WARNING"):
            rc = ai_review.run_cycle(
                inputs, cli_depth="standard", override_elevators=False
            )
        # The bp finding emitted is high severity -> blocks under full mode.
        assert rc == ai_review.EXIT_GATE_BLOCKED
        # The fallback was logged so adopters see it.
        fallback_warnings = [
            r for r in caplog.records
            if "findings-final.yaml" in r.getMessage()
            and "findings-bp.yaml" in r.getMessage()
        ]
        assert len(fallback_warnings) >= 1

    def test_empty_state_dir_fails_closed(self, tmp_path, prompts_dir):
        """Single-pass Pass 4 with neither findings file present must not
        synthesize a false-ready gate.
        """
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        client = _SequentialLLMClient(
            {"emit_synthesis_draft": _synthesis_response()}
        )
        inputs = _make_cycle_inputs(
            tmp_path=tmp_path,
            prompts_dir=prompts_dir,
            client=client,
            state_dir=state_dir,
        )
        with pytest.raises(ai_review.GateInvariantViolation, match=r"neither"):
            ai_review.run_single_pass(inputs, pass_id="4")


def _bp_findings_response_high(*finding_ids: str) -> dict:
    """Variant of _bp_findings_response that emits high-severity findings.

    Pulled out so standard-depth-fallback tests can drive the gate to
    blocked without needing Pass 3. These are raw Pass 1 findings, so their
    steelman verdict is still pending.
    """
    return {
        "schema_version": 1,
        "findings": [
            {
                "id": fid,
                "pass": "best-practices",
                "severity": "high",
                "category": "security",
                "file": "x.py",
                "line": 1,
                "claim": f"bp claim for {fid}",
                "confidence": "high",
                "status": "open",
                "steelman_verdict": "pending",
                "steelman_reason": "",
            }
            for fid in finding_ids
        ],
    }


class TestPass4ResultMissingRaises:
    """Programming-error path: if Pass 4 is on the schedule but the
    orchestrator did not capture its result, the finalize helper raises
    RuntimeError rather than silently substituting an empty draft.
    """

    def test_none_pass4_result_when_scheduled_raises(self, tmp_path):
        # Reach into the private finalize helper to simulate the bug.
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        inputs = ai_review.CycleInputs(
            client=_SequentialLLMClient({}),
            config=_load_minimal_config(),
            state_dir=state_dir,
            prompts_dir=tmp_path / "prompts",
            diff_text="",
            diff_metadata=ai_review.DiffMetadata(diff_hash="0" * 64),
            changed_files=[],
            elevator_matches=[],
            branch="feature-x",
            base_ref="origin/main",
            merge_base="abc",
            head_sha="def",
            config_hash="c" * 64,
        )
        with pytest.raises(RuntimeError, match=r"Pass 4 was on the schedule"):
            ai_review.cycle._finalize_pass4_if_scheduled(
                schedule=("4",),
                pass4_result=None,
                inputs=inputs,
                override=ai_review.OverrideAudit(),
            )


class TestCLIGateExitCodeMapping:
    """cli.main() returns the right exit code for each gate path."""

    def test_invariant_violation_maps_to_exit_3(self, tmp_path, monkeypatch):
        # Build a fake CycleInputs that finalize_pass4_outputs will write
        # against, but monkey-patch the writer to raise GateInvariantViolation.
        def raise_invariant(**kwargs):
            raise ai_review.GateInvariantViolation("simulated missing output")

        monkeypatch.setattr(ai_review.cycle, "finalize_pass4_outputs", raise_invariant)

        # Repurpose the existing main() integration path with a stubbed
        # client and git runner.
        _config_path, _prompts = _seed_toolkit_paths(tmp_path)
        client = _SequentialLLMClient(
            {
                "submit_best_practices_findings": _bp_findings_response("BP-001"),
                "submit_adversarial_findings": _adv_findings_response("ADV-001"),
                "submit_defender_findings": _def_findings_response("BP-001", "ADV-001"),
                "emit_synthesis_draft": _synthesis_response(),
            }
        )
        runner = _FakeGitRunner(_git_responses_for_main())

        monkeypatch.chdir(tmp_path)
        rc = ai_review.main(
            ["--depth=thorough"],
            client_factory=lambda cfg: client,
            git_runner=runner,
            env={},
        )
        assert rc == ai_review.EXIT_INVARIANT_VIOLATION
