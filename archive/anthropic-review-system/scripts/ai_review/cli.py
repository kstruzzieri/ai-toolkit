"""argparse contract, CLI invariant checks, and the `main()` entry point.

`main()` is the single dispatch boundary: it resolves config + paths +
git state, builds the LLM client, constructs a CycleInputs bundle, and
calls `run_cycle` (when `--pass` is omitted) or `run_single_pass`
(when `--pass=N` is provided). All deterministic policy lives downstream;
this module just wires inputs and maps exceptions to exit codes.

The `client_factory` and `git_runner` keyword arguments on `main()` are
dependency-injection seams used by tests to substitute fake LLM clients
and fake git runners. Production callers omit them and get the real
Anthropic client + real `git` binary.
"""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import yaml
from pydantic import ValidationError

from .config import ReviewConfig, load_config
from .constants import (
    DEFAULT_CONFIG_RELATIVE,
    DEFAULT_PROMPTS_RELATIVE,
    DEFAULT_STATE_ROOT_RELATIVE,
    DEPTH_CHOICES,
    EXIT_INVARIANT_VIOLATION,
    EXIT_OK,
    EXIT_SCRIPT_ERROR,
    PASS_IDS,
)
from .cycle import CycleInputs, DepthBelowFloor, run_cycle, run_single_pass
from .gate import GateInvariantViolation
from .gitlib import (
    GitRunner,
    _run_git,
    get_changed_files,
    get_diff,
    hash_diff,
    normalize_base_ref,
    resolve_base_ref,
)
from .manifest import DiffMetadata, hash_text
from .passes import ColdContextViolation, PriorPassOutputMissing, PromptFileMissing
from .paths import (
    resolve_config_path,
    resolve_prompts_dir,
    resolve_state_root,
    sanitize_branch,
)
from .policy import match_elevators
from .provider import LLMClient, ProviderCallError, get_client

# -----------------------------------------------------------------------------
# argparse
# -----------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-review.py",
        description=(
            "Depth-aware multi-pass code review driver. "
            "Omit --pass to run a full cycle; pass --pass=N for single-pass mode."
        ),
    )
    parser.add_argument(
        "--pass",
        dest="pass_id",
        choices=list(PASS_IDS),
        default=None,
        help="Optional single-pass selector (0, 1, 2, 2.5, 3, 4). Omit for cycle mode.",
    )
    parser.add_argument(
        "--depth",
        choices=list(DEPTH_CHOICES),
        default="auto",
        help="Cycle depth. Default: auto (Pass 0 recommends; elevator floor enforced).",
    )
    parser.add_argument(
        "--branch",
        default=None,
        help="State branch key. Default: GITHUB_HEAD_REF env or current git branch.",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Base ref for diff. Default: GITHUB_BASE_REF env or origin/HEAD.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help=f"Review config path. Default: {DEFAULT_CONFIG_RELATIVE}.",
    )
    parser.add_argument(
        "--prompts-dir",
        type=Path,
        default=None,
        help=f"Prompt directory override. Default: {DEFAULT_PROMPTS_RELATIVE}.",
    )
    parser.add_argument(
        "--state-root",
        type=Path,
        default=None,
        help=f"State root override. Default: {DEFAULT_STATE_ROOT_RELATIVE}.",
    )
    parser.add_argument(
        "--cold",
        action="store_true",
        help="Required for explicit --pass=2 and --pass=2.5.",
    )
    parser.add_argument(
        "--override-elevators",
        action="store_true",
        help="Allow explicit depth below deterministic elevator floor (audit-logged).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Global model override (lowest CLI precedence; loses to per-pass flag).",
    )
    parser.add_argument("--model-pass-0", default=None, help="Per-pass model override for Pass 0.")
    parser.add_argument("--model-pass-1", default=None, help="Per-pass model override for Pass 1.")
    parser.add_argument("--model-pass-2", default=None, help="Per-pass model override for Pass 2.")
    parser.add_argument(
        "--model-pass-2-5",
        dest="model_pass_2_5",
        default=None,
        help="Per-pass model override for Pass 2.5.",
    )
    parser.add_argument("--model-pass-3", default=None, help="Per-pass model override for Pass 3.")
    parser.add_argument("--model-pass-4", default=None, help="Per-pass model override for Pass 4.")
    parser.add_argument(
        "--no-prompt-cache",
        action="store_true",
        help="Disable Anthropic prompt caching only.",
    )
    parser.add_argument(
        "--no-diff-cache",
        action="store_true",
        help="Disable local diff/provenance skip cache only.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="DEBUG-level logging.",
    )
    return parser


def configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        stream=sys.stderr,
    )


def validate_cli_invariants(args: argparse.Namespace) -> str | None:
    """Check CLI invariants that argparse alone cannot enforce.

    Returns a human-readable error string when invariants are violated,
    or None when the invocation is well-formed.
    """
    if args.pass_id in ("2", "2.5") and not args.cold:
        return (
            f"--pass={args.pass_id} requires --cold (adversarial passes "
            f"must run with no prior-findings context)."
        )
    return None


def _warn_inert_flags(args: argparse.Namespace) -> None:
    """Log warnings for flag combinations that the orchestrator silently ignores.

    --override-elevators is honored only for an explicit --depth=X below the
    floor; under --depth=auto, the floor still wins. Surfacing the no-op
    saves the adopter from staring at "why is paranoid still running" when
    they expected the override to take effect.
    """
    if args.override_elevators and args.depth == "auto":
        logging.warning(
            "--override-elevators has no effect under --depth=auto "
            "(override is honored only for explicit --depth=X below the "
            "elevator floor). To bypass the floor, pass --depth=<quick|"
            "standard> alongside --override-elevators."
        )


# -----------------------------------------------------------------------------
# Small git helpers used only at the CLI boundary
# -----------------------------------------------------------------------------


def _current_branch(git_runner: GitRunner) -> str:
    """Return the current git branch via `git rev-parse --abbrev-ref HEAD`.

    Falls back to 'HEAD' on error so the script can still proceed with
    a sanitized state directory name even in a detached-HEAD CI checkout.
    """
    try:
        return git_runner(["rev-parse", "--abbrev-ref", "HEAD"]).strip() or "HEAD"
    except subprocess.CalledProcessError:
        return "HEAD"


def _head_sha(git_runner: GitRunner) -> str:
    return git_runner(["rev-parse", "HEAD"]).strip()


def _merge_base(base: str, git_runner: GitRunner) -> str:
    """Return the merge-base SHA for `<base>` vs HEAD.

    Used in the manifest's `merge_base` field; logs (but does not raise)
    when the merge-base lookup fails on shallow CI clones — the SHA is
    audit metadata, not a correctness requirement.
    """
    try:
        return git_runner(["merge-base", base, "HEAD"]).strip()
    except subprocess.CalledProcessError as exc:
        logging.debug("merge-base lookup failed: %s", exc)
        return ""


def _is_inside_git_worktree(git_runner: GitRunner) -> bool:
    try:
        return git_runner(["rev-parse", "--is-inside-work-tree"]).strip() == "true"
    except subprocess.CalledProcessError:
        return False


def _has_head_commit(git_runner: GitRunner) -> bool:
    try:
        git_runner(["rev-parse", "--verify", "HEAD"])
        return True
    except subprocess.CalledProcessError:
        return False


# -----------------------------------------------------------------------------
# main()
# -----------------------------------------------------------------------------


def _default_client_factory(config: ReviewConfig) -> LLMClient:
    """Build the real LLM client from the configured provider."""
    return get_client(config.provider.default)


def main(
    argv: list[str] | None = None,
    *,
    client_factory: Callable[[ReviewConfig], LLMClient] | None = None,
    git_runner: GitRunner | None = None,
    env: dict[str, str] | None = None,
) -> int:
    """Parse args, resolve all inputs, dispatch to cycle or single-pass.

    The `client_factory`, `git_runner`, and `env` kwargs are dependency
    injection seams for tests; production callers leave them at the
    default and get the real Anthropic client + real git binary + real
    process environment.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.verbose)

    invariant_error = validate_cli_invariants(args)
    if invariant_error:
        logging.error("%s", invariant_error)
        return EXIT_SCRIPT_ERROR
    _warn_inert_flags(args)

    env = env if env is not None else dict(os.environ)
    runner: GitRunner = git_runner if git_runner is not None else _run_git
    factory: Callable[[ReviewConfig], LLMClient] = (
        client_factory if client_factory is not None else _default_client_factory
    )

    repo_root = Path.cwd()

    # Path resolution
    try:
        config_path = resolve_config_path(args.config, repo_root)
        prompts_dir = resolve_prompts_dir(args.prompts_dir, repo_root)
    except FileNotFoundError as exc:
        logging.error("%s", exc)
        return EXIT_SCRIPT_ERROR
    state_root = resolve_state_root(args.state_root, repo_root)

    # Config load + hash (the hash participates in the skip cache key)
    try:
        config_text = config_path.read_text()
    except OSError as exc:
        logging.error("Failed to read %s: %s", config_path, exc)
        return EXIT_SCRIPT_ERROR
    try:
        config = load_config(config_path)
    except (yaml.YAMLError, ValueError, ValidationError) as exc:
        logging.error("Failed to load %s: %s", config_path, exc)
        return EXIT_SCRIPT_ERROR
    config_hash = hash_text(config_text)

    logging.debug(
        "config loaded from %s (provider=%s, default model=%s)",
        config_path,
        config.provider.default,
        config.models.default,
    )

    try:
        if not _is_inside_git_worktree(runner):
            logging.error("git error: not inside a git worktree")
            return EXIT_SCRIPT_ERROR
        if not _has_head_commit(runner):
            logging.info("No HEAD commit found; nothing to review.")
            return EXIT_OK
    except FileNotFoundError as exc:
        logging.error("git error: %s", exc)
        return EXIT_SCRIPT_ERROR

    # Branch + state dir
    branch_input = args.branch or env.get("GITHUB_HEAD_REF") or _current_branch(runner)
    branch = sanitize_branch(branch_input)
    state_dir = state_root / branch

    # Git refs + diff + changed files
    try:
        base_input = resolve_base_ref(args.base, env, runner)
        base_ref = normalize_base_ref(base_input, runner)
        diff_text, original_chars = get_diff(base_ref, runner)
        changed_files = get_changed_files(base_ref, runner)
        head_sha = _head_sha(runner)
        merge_base_sha = _merge_base(base_ref, runner)
    except (subprocess.CalledProcessError, ValueError, FileNotFoundError) as exc:
        logging.error("git error: %s", exc)
        return EXIT_SCRIPT_ERROR

    diff_metadata = DiffMetadata(
        diff_hash=hash_diff(diff_text),
        diff_truncated=len(diff_text) < original_chars,
        diff_original_chars=original_chars,
        diff_reviewed_chars=len(diff_text),
    )

    # Elevators
    elevator_matches = match_elevators(changed_files, config.elevators)

    # LLM client
    try:
        client = factory(config)
    except RuntimeError as exc:
        logging.error("LLM client construction failed: %s", exc)
        return EXIT_SCRIPT_ERROR

    # Per-pass model override dict (keyed by semantic pass id, including "2.5")
    per_pass_models: dict[str, str | None] = {
        "0": args.model_pass_0,
        "1": args.model_pass_1,
        "2": args.model_pass_2,
        "2.5": args.model_pass_2_5,
        "3": args.model_pass_3,
        "4": args.model_pass_4,
    }

    inputs = CycleInputs(
        client=client,
        config=config,
        state_dir=state_dir,
        prompts_dir=prompts_dir,
        diff_text=diff_text,
        diff_metadata=diff_metadata,
        changed_files=changed_files,
        elevator_matches=elevator_matches,
        branch=branch,
        # Preserve the unsanitized branch for branch_modifier matching:
        # config patterns like `feature/*` only match the slash-bearing
        # form, not the dash-mangled state-directory name.
        raw_branch=branch_input,
        base_ref=base_ref,
        merge_base=merge_base_sha,
        head_sha=head_sha,
        config_hash=config_hash,
        enable_prompt_cache=not args.no_prompt_cache,
        enable_diff_cache=not args.no_diff_cache,
        cli_model_global=args.model,
        cli_model_per_pass=per_pass_models,
        env=env,
    )

    # Dispatch
    try:
        if args.pass_id is None:
            return run_cycle(
                inputs,
                cli_depth=args.depth,
                override_elevators=args.override_elevators,
            )
        return run_single_pass(inputs, pass_id=args.pass_id)
    except DepthBelowFloor as exc:
        logging.error("%s", exc)
        return EXIT_SCRIPT_ERROR
    except (PromptFileMissing, PriorPassOutputMissing) as exc:
        logging.error("%s", exc)
        return EXIT_SCRIPT_ERROR
    except ColdContextViolation as exc:
        logging.error("cold-context violation: %s", exc)
        return EXIT_SCRIPT_ERROR
    except GateInvariantViolation as exc:
        # Distinct exit code: the script claimed Pass 4 finalized but a
        # required output is missing on disk. Operators want this signal
        # separate from generic script error (EXIT_SCRIPT_ERROR=2).
        logging.error("gate invariant violation: %s", exc)
        return EXIT_INVARIANT_VIOLATION
    except NotImplementedError as exc:
        # DeferredProviderClient (openai / gemini) raises this on first use.
        # Construction succeeds because the Protocol is satisfied structurally,
        # so the error only surfaces inside the cycle's first run_pass call.
        logging.error("provider not implemented: %s", exc)
        return EXIT_SCRIPT_ERROR
    except ProviderCallError as exc:
        logging.error("provider call failed: %s", exc)
        return EXIT_SCRIPT_ERROR
    except ValidationError as exc:
        logging.error("schema validation failed: %s", exc)
        return EXIT_SCRIPT_ERROR
    except ValueError as exc:
        logging.error("input error: %s", exc)
        return EXIT_SCRIPT_ERROR
