"""Deterministic review policy: elevator matching, depth floor, severity floor,
branch modifier selection.

This module owns the policy boundary the LLM is explicitly NOT allowed to
control: who decides depth, who decides severity floor, who decides which
branch-modifier rules apply. The LLM produces findings; this module decides
their final disposition.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Sequence
from dataclasses import dataclass

from .config import BranchModifier, ElevatorRule
from .constants import DEPTH_LEVELS, DEPTH_RANK, SEVERITY_LEVELS, SEVERITY_RANK
from .findings import Finding, FindingNormalization
from .gitlib import ChangedFile


@dataclass(frozen=True)
class ElevatorMatch:
    """Result of matching an elevator rule against the set of changed files."""

    rule: ElevatorRule
    matched_files: tuple[ChangedFile, ...]


def is_file_match(file_path: str, rule_path: str) -> bool:
    """True when a changed-file path matches a single elevator rule path.

    - rule paths ending in `/` match by directory prefix
    - rule paths containing glob metachars `* ? [` use fnmatch
    - otherwise the rule path must equal the file path exactly
    """
    if rule_path.endswith("/"):
        return file_path.startswith(rule_path)
    if any(ch in rule_path for ch in "*?["):
        return fnmatch.fnmatch(file_path, rule_path)
    return file_path == rule_path


def match_elevators(
    changed_files: Sequence[ChangedFile],
    rules: Sequence[ElevatorRule],
) -> list[ElevatorMatch]:
    """Return rules that match at least one changed file, with the files attached.

    For renames, both the source and destination paths are considered; an
    elevator on the source path of a rename still fires.
    """
    matches: list[ElevatorMatch] = []
    for rule in rules:
        matched = tuple(
            cf for cf in changed_files
            if any(
                is_file_match(touched_path, rule_path)
                for touched_path in cf.iter_paths()
                for rule_path in rule.paths
            )
        )
        if matched:
            matches.append(ElevatorMatch(rule=rule, matched_files=matched))
    return matches


def depth_rank(depth: str) -> int:
    """Return the ordinal rank of a depth level (higher = deeper)."""
    if depth not in DEPTH_RANK:
        raise ValueError(
            f"unknown depth {depth!r}; allowed: {list(DEPTH_LEVELS)}"
        )
    return DEPTH_RANK[depth]


def minimum_depth_from_matches(matches: Sequence[ElevatorMatch]) -> str | None:
    """Return the highest minimum_depth across the matched rules.

    Returns None when no rules matched (no elevator floor applies).
    """
    if not matches:
        return None
    return max(
        (m.rule.minimum_depth for m in matches),
        key=depth_rank,
    )


def severity_rank(severity: str) -> int:
    """Return the ordinal rank of a severity (higher = more severe)."""
    if severity not in SEVERITY_RANK:
        raise ValueError(
            f"unknown severity {severity!r}; allowed: {list(SEVERITY_LEVELS)}"
        )
    return SEVERITY_RANK[severity]


def applicable_floor_rule(
    finding_file: str,
    matches: Sequence[ElevatorMatch],
) -> ElevatorRule | None:
    """Return the elevator rule with the highest severity floor that matches a file.

    Direct matches always apply. For renames/copies, a floor also applies when
    `finding_file` is one of the paths on a ChangedFile that matched the rule
    through another path. This prevents a rename out of an elevator-watched
    directory from lowering the severity floor on the destination file.
    """
    candidates = [
        m.rule for m in matches
        if _match_applies_to_finding_file(finding_file, m)
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda r: severity_rank(r.severity_floor))


def _match_applies_to_finding_file(
    finding_file: str,
    match: ElevatorMatch,
) -> bool:
    if any(is_file_match(finding_file, rule_path) for rule_path in match.rule.paths):
        return True
    return any(finding_file in changed_file.iter_paths() for changed_file in match.matched_files)


def apply_severity_floor(
    finding: Finding,
    matches: Sequence[ElevatorMatch],
) -> Finding:
    """Return a copy of `finding` with severity raised to the highest applicable floor.

    No-op when no elevator rule matches the finding's file or when the finding
    is already at or above the floor. When severity is raised, records the
    upgrade in `finding.normalization` and re-validates the result through
    Pydantic so the returned Finding is guaranteed schema-conformant rather
    than relying on `model_copy` to bypass validators.
    """
    rule = applicable_floor_rule(finding.file, matches)
    if rule is None:
        return finding

    floor = rule.severity_floor
    if severity_rank(finding.severity) >= severity_rank(floor):
        return finding

    payload = finding.model_dump(by_alias=True)
    payload["severity"] = floor
    payload["normalization"] = FindingNormalization(
        original_severity=finding.severity,
        elevator_applied=True,
        elevator_rule_id=rule.id,
        severity_floor=floor,
        reason=f"{finding.file} matched elevator rule {rule.id}",
    ).model_dump()
    return Finding.model_validate(payload)


def match_branch_modifier(
    branch: str,
    modifiers: dict[str, BranchModifier],
) -> tuple[str, BranchModifier]:
    """Return (matched_pattern, modifier) for the branch.

    Iterates configured patterns in insertion order, skipping `*` so it acts as
    the last-resort fallback. When multiple patterns could match (e.g. both
    `feature/*` and `feature/legacy/*` matching `feature/legacy/x`), the first
    one in YAML insertion order wins; adopters who want priority must order
    their config accordingly. Raises KeyError when nothing matches and no `*`
    fallback is defined.
    """
    for pattern, modifier in modifiers.items():
        if pattern == "*":
            continue
        if fnmatch.fnmatch(branch, pattern):
            return pattern, modifier
    if "*" in modifiers:
        return "*", modifiers["*"]
    raise KeyError(
        f"no branch modifier pattern matched {branch!r} and no '*' fallback configured"
    )
