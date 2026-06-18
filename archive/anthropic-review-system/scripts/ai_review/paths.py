"""Path resolution and branch sanitization.

Resolution precedence for config and prompts paths:
    CLI override > installed adopter path (docs/ai/...) > toolkit fallback
    (templates/universal-docs/...).

State root has no toolkit fallback because state is per-branch runtime output.
"""

from __future__ import annotations

from pathlib import Path

from .constants import (
    DEFAULT_CONFIG_RELATIVE,
    DEFAULT_PROMPTS_RELATIVE,
    DEFAULT_STATE_ROOT_RELATIVE,
    TOOLKIT_FALLBACK_CONFIG,
    TOOLKIT_FALLBACK_PROMPTS,
)


def sanitize_branch(branch: str) -> str:
    """Map a branch ref to a filesystem-safe state directory key.

    Matches finding-schema.md: `feature/abc` becomes `feature-abc`.
    """
    return branch.replace("/", "-")


def _resolve_with_fallback(
    cli_override: Path | None,
    repo_root: Path,
    installed_relative: Path,
    fallback_relative: Path,
    label: str,
    require_exists: bool = True,
) -> Path:
    """Resolve a config or prompts path with the documented precedence.

    Order: CLI override > installed adopter path > toolkit development fallback.
    """
    if cli_override is not None:
        if require_exists and not cli_override.exists():
            raise FileNotFoundError(
                f"{label} override path does not exist: {cli_override}"
            )
        return cli_override

    installed = repo_root / installed_relative
    if installed.exists():
        return installed

    fallback = repo_root / fallback_relative
    if fallback.exists():
        return fallback

    if require_exists:
        raise FileNotFoundError(
            f"{label} not found at any of: "
            f"{installed} (installed) or {fallback} (toolkit fallback)"
        )
    return installed


def resolve_config_path(cli_override: Path | None, repo_root: Path) -> Path:
    return _resolve_with_fallback(
        cli_override,
        repo_root,
        DEFAULT_CONFIG_RELATIVE,
        TOOLKIT_FALLBACK_CONFIG,
        "review config",
    )


def resolve_prompts_dir(cli_override: Path | None, repo_root: Path) -> Path:
    return _resolve_with_fallback(
        cli_override,
        repo_root,
        DEFAULT_PROMPTS_RELATIVE,
        TOOLKIT_FALLBACK_PROMPTS,
        "prompts directory",
    )


def resolve_state_root(cli_override: Path | None, repo_root: Path) -> Path:
    """State root has no toolkit fallback. Default is `<repo>/docs/ai/state/`.

    The directory is created lazily by pass execution (A.2.4).
    """
    if cli_override is not None:
        return cli_override
    return repo_root / DEFAULT_STATE_ROOT_RELATIVE
