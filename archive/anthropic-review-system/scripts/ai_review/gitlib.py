"""Git plumbing: subprocess invocation, diff extraction, ref resolution.

Named `gitlib` rather than `git` to avoid shadowing the GitPython package or
any future external `git` library an adopter might install.

All functions accept a `git_runner` parameter (default: `_run_git`) so tests
can inject a stub without touching the real git binary.
"""

from __future__ import annotations

import hashlib
import logging
import os
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .constants import DIFF_TRUNCATION_CHARS

GitRunner = Callable[[Sequence[str]], str]


def _run_git(args: Sequence[str]) -> str:
    """Default git runner. Returns raw stdout. Raises CalledProcessError on non-zero.

    Pins decoding to UTF-8 with replacement for invalid sequences so the script
    does not crash on systems with non-UTF-8 locales (e.g. `LANG=C` runners) when
    diffs contain non-ASCII content (i18n identifiers, minified bundles, emoji).
    """
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return result.stdout


def _format_git_error(exc: subprocess.CalledProcessError) -> str:
    """Render a CalledProcessError including stderr for actionable diagnostics."""
    stderr = (exc.stderr or "").strip()
    if stderr:
        return f"git {list(exc.cmd[1:])} exited {exc.returncode}: {stderr}"
    return f"git {list(exc.cmd[1:])} exited {exc.returncode}"


def resolve_base_ref(
    cli_base: str | None,
    env: dict[str, str] | None = None,
    git_runner: GitRunner = _run_git,
) -> str:
    """Pick the base ref string for diffing.

    Order: CLI --base > GITHUB_BASE_REF > origin/HEAD short name > "main".
    """
    if cli_base:
        return cli_base
    env = env if env is not None else dict(os.environ)
    if env.get("GITHUB_BASE_REF"):
        return env["GITHUB_BASE_REF"]
    try:
        output = git_runner(["symbolic-ref", "refs/remotes/origin/HEAD"]).strip()
        # e.g. "refs/remotes/origin/main" -> "main"
        if output:
            return output.rsplit("/", 1)[-1]
    except subprocess.CalledProcessError as exc:
        logging.debug(
            "origin/HEAD lookup failed; falling back to 'main'. %s",
            _format_git_error(exc),
        )
    except FileNotFoundError as exc:
        logging.debug(
            "git binary not found while resolving origin/HEAD (%s); "
            "falling back to 'main'",
            exc,
        )
    return "main"


def normalize_base_ref(base: str, git_runner: GitRunner = _run_git) -> str:
    """Convert a base ref to a real git ref usable in `git diff <ref>...HEAD`.

    Resolution order:
      1. if `<base>` exists locally, use it
      2. else if `origin/<base>` exists, use `origin/<base>`
      3. else attempt `git fetch origin <base>` (best-effort for shallow CI
         clones) and retry the `origin/<base>` lookup
      4. else raise ValueError with the underlying git stderr included

    Rejects base refs starting with `-` (which git would parse as an option).
    """
    if base.startswith("-"):
        raise ValueError(
            f"base ref must not start with '-' (git would parse it as an option): {base!r}"
        )
    if not base or base.isspace():
        raise ValueError(f"base ref must be non-empty: {base!r}")

    last_stderr = ""

    try:
        git_runner(["rev-parse", "--verify", base])
        return base
    except subprocess.CalledProcessError as exc:
        last_stderr = (exc.stderr or "").strip()

    origin_ref = f"origin/{base}"
    try:
        git_runner(["rev-parse", "--verify", origin_ref])
        return origin_ref
    except subprocess.CalledProcessError as exc:
        last_stderr = (exc.stderr or "").strip() or last_stderr

    # Best-effort fetch for shallow CI clones (fetch-depth: 1 by default in GHA).
    # Failure of the fetch itself is logged but not fatal; the retry below is
    # the actual signal.
    try:
        git_runner(["fetch", "origin", base])
        logging.debug("fetched origin %s; retrying origin/%s lookup", base, base)
    except subprocess.CalledProcessError as exc:
        logging.debug(
            "git fetch origin %s failed (best-effort, continuing). %s",
            base,
            _format_git_error(exc),
        )
    except FileNotFoundError:
        # git binary missing — we'd have failed earlier; let the final raise carry the diagnostic
        pass

    try:
        git_runner(["rev-parse", "--verify", origin_ref])
        return origin_ref
    except subprocess.CalledProcessError as exc:
        last_stderr = (exc.stderr or "").strip() or last_stderr

    detail = f" (git stderr: {last_stderr})" if last_stderr else ""
    raise ValueError(
        f"base ref not resolvable: {base!r} not present locally, "
        f"origin/{base} not present after fetch attempt{detail}"
    )


def get_diff(base: str, git_runner: GitRunner = _run_git) -> tuple[str, int]:
    """Return (truncated_diff, original_size_chars) for `git diff <base>...HEAD`.

    The returned diff is truncated to DIFF_TRUNCATION_CHARS. Callers detect
    truncation by comparing len(returned) < original_size_chars.
    """
    raw = git_runner(["diff", f"{base}...HEAD"])
    truncated = raw[:DIFF_TRUNCATION_CHARS]
    if len(raw) > DIFF_TRUNCATION_CHARS:
        logging.warning(
            "diff truncated from %d to %d chars; large PRs may miss content in this pass",
            len(raw),
            DIFF_TRUNCATION_CHARS,
        )
    return truncated, len(raw)


@dataclass(frozen=True)
class ChangedFile:
    """A single entry from `git diff --name-status <base>...HEAD`.

    For renames and copies, `path` is the destination and `old_path` is the
    source; both are considered for elevator matching so an elevator on the
    SOURCE path of a rename is not silently bypassed.

    `status` is the leading status letter: A (added), M (modified), D (deleted),
    R (renamed), C (copied), T (type changed), U (unmerged).
    """

    path: str
    status: str
    old_path: str | None = None
    similarity: int | None = None

    def iter_paths(self) -> tuple[str, ...]:
        """Yield every path this change touches, for elevator matching."""
        if self.old_path is not None:
            return (self.path, self.old_path)
        return (self.path,)


def get_changed_files(base: str, git_runner: GitRunner = _run_git) -> list[ChangedFile]:
    """Return the list of files changed between base...HEAD, with status.

    Uses `git diff --name-status` so renames, copies, and deletes are
    distinguishable rather than collapsed into a single path list. Elevator
    matching, gate computation, and prompt construction all benefit from
    knowing whether a path was deleted vs modified.
    """
    raw = git_runner(["diff", "--name-status", f"{base}...HEAD"])
    return _parse_name_status(raw)


def _parse_name_status(raw: str) -> list[ChangedFile]:
    """Parse the tab-separated output of `git diff --name-status`."""
    changes: list[ChangedFile] = []
    for line in raw.splitlines():
        line = line.rstrip("\r")
        if not line.strip():
            continue
        parts = line.split("\t")
        status_code = parts[0]
        status_letter = status_code[0]
        similarity: int | None = None
        if status_letter in ("R", "C") and len(status_code) > 1:
            try:
                similarity = int(status_code[1:])
            except ValueError:
                similarity = None
        if status_letter in ("R", "C"):
            if len(parts) < 3:
                logging.warning(
                    "skipping malformed rename/copy line in git diff output: %r", line
                )
                continue
            changes.append(
                ChangedFile(
                    path=parts[2],
                    status=status_letter,
                    old_path=parts[1],
                    similarity=similarity,
                )
            )
        else:
            if len(parts) < 2:
                logging.warning(
                    "skipping malformed status line in git diff output: %r", line
                )
                continue
            changes.append(ChangedFile(path=parts[1], status=status_letter))
    return changes


def hash_diff(diff: str) -> str:
    """sha256 of the exact diff text passed to the LLM (i.e. post-truncation)."""
    return hashlib.sha256(diff.encode("utf-8")).hexdigest()
