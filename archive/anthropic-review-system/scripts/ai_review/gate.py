"""Deterministic Pass 4 gate computation, synthesis assembly, and ready-for-PR.

This module owns the boundary the LLM is explicitly NOT allowed to control:
who decides whether the review gate is `ready` or `blocked`. The Pass 4
prompt produces `SynthesisDraft` — human-readable prose and PR-ready text.
Python takes that prose, plus the deterministic finding state from disk,
plus the configured branch modifier, plus any override audit, and computes
the final `GateFile` from scratch.

Composability:

  - `apply_steelman_aware_normalization` re-applies elevator severity floors
    to Pass 3 output, preserving deliberate defender downgrades that supply
    a `steelman_reason`.

  - `compute_gate` is pure: given a list of findings and a branch modifier,
    it returns the GateFile. No filesystem, no clock (caller passes
    `generated_at`).

  - `finalize_pass4_outputs` is the side-effecting entry point used by the
    cycle / single-pass orchestrators. It loads the final findings from
    disk, normalizes, computes the gate, atomically writes `gate.yaml`,
    composes `synthesis.md` from the LLM draft + gate facts, and
    conditionally writes/deletes `ready-for-pr.md`.

The exit-code split sits in `cli.py`; this module returns the GateFile and
the orchestrators translate `status == "blocked"` into EXIT_GATE_BLOCKED.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import BranchModifier, ReviewConfig
from .constants import GATE_MODES, SEVERITY_LEVELS
from .findings import Finding
from .io_utils import atomic_write_text, atomic_write_yaml
from .manifest import OverrideAudit, now_iso8601_utc
from .policy import (
    ElevatorMatch,
    apply_severity_floor,
    match_branch_modifier,
)
from .tool_schemas import FindingsFile, Pass3Findings, SynthesisDraft

# Filenames written by the gate finalizer.
GATE_FILENAME = "gate.yaml"
SYNTHESIS_FILENAME = "synthesis.md"
READY_FOR_PR_FILENAME = "ready-for-pr.md"
FINDINGS_FINAL_FILENAME = "findings-final.yaml"
FINDINGS_BP_FILENAME = "findings-bp.yaml"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class GateInvariantViolation(Exception):
    """Pass 4 finalize reported success but a required output is missing.

    Mapped to EXIT_INVARIANT_VIOLATION (3) by cli.py. Distinct from
    EXIT_SCRIPT_ERROR (2) because the script claimed to complete the gate
    step but the on-disk state contradicts that claim — a stronger signal
    to operators that something corrupted state between write and check.
    """


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class GateCounts(BaseModel):
    """Active-finding tallies plus end-of-life counts (rejected, superseded)."""

    critical: int = Field(default=0, ge=0)
    high: int = Field(default=0, ge=0)
    medium: int = Field(default=0, ge=0)
    low: int = Field(default=0, ge=0)
    rejected: int = Field(default=0, ge=0)
    superseded: int = Field(default=0, ge=0)
    total_active: int = Field(default=0, ge=0)


class GateBlocker(BaseModel):
    """One finding listed in `blockers` or `advisory`.

    Identical shape for both so consumers (CI status, PR comment) can
    treat them uniformly; the discriminator is which list they appear in.
    """

    id: str
    severity: str
    file: str
    line: int = Field(..., gt=0)
    claim: str

    @field_validator("severity")
    @classmethod
    def _severity_known(cls, value: str) -> str:
        if value not in SEVERITY_LEVELS:
            raise ValueError(
                f"GateBlocker.severity must be one of {list(SEVERITY_LEVELS)}; got {value!r}"
            )
        return value


class HotfixDebt(BaseModel):
    """Recorded when a branch modifier sets `require_hotfix_debt: true`.

    Under `critical_only` gate mode, High-severity findings do not block
    the gate but are tracked here so a follow-up PR can clean them up.
    """

    required: bool = True
    items: list[GateBlocker] = Field(default_factory=list)


class GateFile(BaseModel):
    """The deterministic gate verdict written to `gate.yaml`.

    Computed by Python from `findings-final.yaml` plus branch modifier.
    The LLM does NOT decide `status`; even if a SynthesisDraft from Pass
    4 hinted otherwise, this file is authoritative.

    Field ordering is preserved through YAML serialization
    (`atomic_write_yaml` uses `sort_keys=False`) so reviewers see status
    and reason first.
    """

    model_config = ConfigDict(populate_by_name=True)

    schema_version: int = 1
    status: str
    reason: str = ""
    gate_mode: str
    branch: str
    branch_pattern: str
    base_ref: str
    counts: GateCounts
    blockers: list[GateBlocker] = Field(default_factory=list)
    advisory: list[GateBlocker] = Field(default_factory=list)
    hotfix_debt: HotfixDebt | None = None
    override: OverrideAudit = Field(default_factory=OverrideAudit)
    generated_at: str

    @field_validator("schema_version")
    @classmethod
    def _v(cls, value: int) -> int:
        if value != 1:
            raise ValueError(f"GateFile.schema_version must be 1; got {value}")
        return value

    @field_validator("status")
    @classmethod
    def _status_known(cls, value: str) -> str:
        if value not in ("ready", "blocked"):
            raise ValueError(
                f"GateFile.status must be 'ready' or 'blocked'; got {value!r}"
            )
        return value

    @field_validator("gate_mode")
    @classmethod
    def _gate_mode_known(cls, value: str) -> str:
        if value not in GATE_MODES:
            raise ValueError(
                f"GateFile.gate_mode must be one of {list(GATE_MODES)}; got {value!r}"
            )
        return value


# ---------------------------------------------------------------------------
# Steelman-aware normalization (Pass 3 output)
# ---------------------------------------------------------------------------


def apply_steelman_aware_normalization(
    findings: Sequence[Finding],
    elevator_matches: Sequence[ElevatorMatch],
) -> list[Finding]:
    """Re-apply elevator severity floors to Pass 3 output, preserving
    defender-led downgrades that supply a non-empty `steelman_reason`.

    Algorithm per finding:

      1. Compute what `apply_severity_floor` would produce (the "floor view").
      2. If the floor view's severity equals the finding's severity, the
         floor either does not apply or is already met — keep as-is.
      3. Otherwise the floor would upgrade. Check whether Pass 3 deliberately
         lowered the severity (verdict in {rejected, downgraded} AND non-empty
         `steelman_reason`) — if so, the defender's choice stands.
      4. Otherwise treat the lower severity as defender drift and re-normalize.

    Returns a fresh list of Findings; never mutates the inputs.
    """
    out: list[Finding] = []
    for f in findings:
        normalized = apply_severity_floor(f, elevator_matches)
        if normalized.severity == f.severity:
            out.append(f)
            continue
        defender_deliberate = (
            f.steelman_verdict in ("rejected", "downgraded")
            and bool(f.steelman_reason.strip())
        )
        out.append(f if defender_deliberate else normalized)
    return out


# ---------------------------------------------------------------------------
# Gate computation
# ---------------------------------------------------------------------------


# Which severities block the gate, keyed by gate mode. Centralized so a
# future "strict_low_blocks" mode (if anyone ever asks) is a one-line addition
# rather than another conditional branch in compute_gate.
_BLOCKING_SEVERITIES_BY_MODE: dict[str, frozenset[str]] = {
    "full": frozenset({"critical", "high"}),
    "critical_only": frozenset({"critical"}),
    "strict_medium_blocks": frozenset({"critical", "high", "medium"}),
    "advisory_only": frozenset(),
}


def _to_blocker(f: Finding) -> GateBlocker:
    return GateBlocker(
        id=f.id, severity=f.severity, file=f.file, line=f.line, claim=f.claim
    )


def _is_active(f: Finding, *, pending_is_active: bool = False) -> bool:
    """True when a finding contributes to gate counts and blockers.

    Active = the defender confirmed or downgraded it AND the status has
    not closed it out. `pending` and `rejected` verdicts drop the finding
    from the count regardless of severity, except for standard-depth BP
    fallback where Pass 3 never ran and raw open Pass 1 findings must
    still be able to block the gate.
    """
    if f.status in ("rejected", "fixed", "superseded"):
        return False
    if f.steelman_verdict in ("confirmed", "downgraded"):
        return True
    return pending_is_active and f.steelman_verdict == "pending"


def compute_gate(
    *,
    findings: Sequence[Finding],
    branch: str,
    branch_pattern: str,
    branch_modifier: BranchModifier,
    base_ref: str,
    override: OverrideAudit,
    pending_is_active: bool = False,
    generated_at: str | None = None,
) -> GateFile:
    """Pure gate computation.

    Caller passes already-normalized findings; this function does not
    re-run the elevator floor (the steelman-aware re-normalization above
    is the right place for that, and it has Pass 3 context that this
    function does not need).

    `generated_at` is optional so tests can pass a fixed string; production
    callers pass `now_iso8601_utc()`.
    """
    gate_mode = branch_modifier.gate
    if gate_mode not in _BLOCKING_SEVERITIES_BY_MODE:
        raise ValueError(
            f"unknown gate mode {gate_mode!r}; expected one of "
            f"{list(_BLOCKING_SEVERITIES_BY_MODE)}"
        )

    active = [
        f for f in findings if _is_active(f, pending_is_active=pending_is_active)
    ]
    blocking_severities = _BLOCKING_SEVERITIES_BY_MODE[gate_mode]

    blockers = [_to_blocker(f) for f in active if f.severity in blocking_severities]
    advisory = [
        _to_blocker(f) for f in active if f.severity not in blocking_severities
    ]

    # rejected / superseded counts use steelman_verdict because that is the
    # defender-produced signal that drops a finding from the active set; the
    # workflow `status` field tracks author actions which may lag the verdict
    # (a finding can be verdict=rejected while status is still open).
    counts = GateCounts(
        critical=sum(1 for f in active if f.severity == "critical"),
        high=sum(1 for f in active if f.severity == "high"),
        medium=sum(1 for f in active if f.severity == "medium"),
        low=sum(1 for f in active if f.severity == "low"),
        rejected=sum(1 for f in findings if f.steelman_verdict == "rejected"),
        superseded=sum(
            1
            for f in findings
            if f.steelman_verdict == "superseded" or f.status == "superseded"
        ),
        total_active=len(active),
    )

    hotfix_debt: HotfixDebt | None = None
    if branch_modifier.require_hotfix_debt:
        # On a hotfix branch with `require_hotfix_debt: true`, any active
        # finding that did NOT block the gate but WOULD have under `full`
        # gate mode becomes tracked debt. For `critical_only` mode this
        # means Highs; for `advisory_only` it means Critical+High. The
        # framing is: "what does the full-gate rule say we owe later?"
        full_blocking = _BLOCKING_SEVERITIES_BY_MODE["full"]
        debt_items = [
            _to_blocker(f)
            for f in active
            if f.severity in full_blocking and f.severity not in blocking_severities
        ]
        hotfix_debt = HotfixDebt(required=True, items=debt_items)

    status = "blocked" if blockers else "ready"
    reason = _gate_reason(status, blockers, gate_mode)

    return GateFile(
        schema_version=1,
        status=status,
        reason=reason,
        gate_mode=gate_mode,
        branch=branch,
        branch_pattern=branch_pattern,
        base_ref=base_ref,
        counts=counts,
        blockers=blockers,
        advisory=advisory,
        hotfix_debt=hotfix_debt,
        override=override,
        generated_at=generated_at or now_iso8601_utc(),
    )


def _gate_reason(status: str, blockers: Sequence[GateBlocker], gate_mode: str) -> str:
    if status == "ready":
        return ""
    parts: list[str] = []
    for sev in ("critical", "high", "medium"):
        n = sum(1 for b in blockers if b.severity == sev)
        if n:
            parts.append(f"{n} {sev}")
    joined = ", ".join(parts) if parts else f"{len(blockers)} blocking"
    return f"{joined} under gate mode {gate_mode!r}. See synthesis.md."


# ---------------------------------------------------------------------------
# Synthesis + ready-for-PR rendering
# ---------------------------------------------------------------------------


def render_synthesis_md(draft: SynthesisDraft, gate: GateFile) -> str:
    """Compose `synthesis.md` from the LLM draft + computed gate facts.

    The LLM owns prose; Python owns the gate verdict, counts, and the
    audit trail (override, hotfix debt). Splitting like this guarantees
    the synthesis file's gate verdict and counts can never disagree with
    `gate.yaml` regardless of what the LLM emitted.
    """
    lines: list[str] = []
    lines.append(f"# Review Synthesis: {gate.branch}")
    lines.append("")
    lines.append(f"**Date:** {gate.generated_at}  ")
    lines.append(f"**Base:** {gate.base_ref}  ")
    lines.append(
        f"**Branch pattern:** `{gate.branch_pattern}` "
        f"(gate mode: `{gate.gate_mode}`)"
    )
    lines.append("")
    lines.append(f"## Gate verdict: {gate.status.upper()}")
    lines.append("")
    if gate.status == "blocked":
        lines.append(gate.reason)
        lines.append("")
    if gate.override.active:
        lines.append(
            "> NOTE: `--override-elevators` was honored for this run. "
            "See `override` block in `gate.yaml` for the audit."
        )
        lines.append("")

    summary = (draft.summary or "").strip()
    if summary:
        lines.append("## Summary")
        lines.append("")
        lines.append(summary)
        lines.append("")

    if gate.blockers:
        lines.append("## Blocking findings")
        lines.append("")
        for blocker in gate.blockers:
            lines.append(
                f"- `{blocker.id}` ({blocker.severity}) "
                f"`{blocker.file}:{blocker.line}` — {blocker.claim}"
            )
        lines.append("")

    if draft.blocking_callouts:
        lines.append("## Blocking callouts (from synthesis)")
        lines.append("")
        for callout in draft.blocking_callouts:
            lines.append(f"- {callout}")
        lines.append("")

    if gate.advisory:
        lines.append("## Advisory findings (non-blocking)")
        lines.append("")
        for advisory in gate.advisory:
            lines.append(
                f"- `{advisory.id}` ({advisory.severity}) "
                f"`{advisory.file}:{advisory.line}` — {advisory.claim}"
            )
        lines.append("")

    if draft.advisory_callouts:
        lines.append("## Advisory callouts (from synthesis)")
        lines.append("")
        for callout in draft.advisory_callouts:
            lines.append(f"- {callout}")
        lines.append("")

    counts = gate.counts
    lines.append("## Counts")
    lines.append("")
    lines.append(f"- Active critical: {counts.critical}")
    lines.append(f"- Active high: {counts.high}")
    lines.append(f"- Active medium: {counts.medium}")
    lines.append(f"- Active low: {counts.low}")
    lines.append(f"- Total active: {counts.total_active}")
    lines.append(f"- Rejected: {counts.rejected}")
    lines.append(f"- Superseded: {counts.superseded}")
    lines.append("")

    if gate.hotfix_debt is not None:
        lines.append("## Hotfix debt")
        lines.append("")
        lines.append(
            "These items do not block this hotfix but must be addressed "
            "in a follow-up PR:"
        )
        lines.append("")
        for debt_item in gate.hotfix_debt.items:
            lines.append(
                f"- `{debt_item.id}` ({debt_item.severity}) "
                f"`{debt_item.file}:{debt_item.line}` — {debt_item.claim}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_ready_for_pr_md(draft: SynthesisDraft, gate: GateFile) -> str:
    """Compose `ready-for-pr.md`. Uses the LLM's `pr_ready_text` when
    supplied; otherwise emits a minimal Python-authored body.

    Called only when `gate.status == "ready"`. On `blocked`, the caller
    deletes any existing `ready-for-pr.md` instead of calling this.
    """
    body = (draft.pr_ready_text or "").strip()
    if body:
        return body + "\n"
    return (
        f"# Ready for PR: {gate.branch}\n"
        f"\n"
        f"**Date:** {gate.generated_at}  \n"
        f"**Gate verdict:** READY (`{gate.gate_mode}` mode)\n"
        f"\n"
        f"All blocking findings resolved. "
        f"{gate.counts.total_active} active findings recorded; "
        f"{len(gate.advisory)} advisory.\n"
    )


# ---------------------------------------------------------------------------
# Findings loader (final findings or standard-mode fallback)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _GateFindingsInput:
    findings: list[Finding]
    pending_is_active: bool = False


def _load_findings_for_gate(state_dir: Path) -> _GateFindingsInput:
    """Load the finding set to feed into gate computation.

    Resolution order:

      1. `findings-final.yaml` — Pass 3's reconciled output. Preferred
         because it carries steelman verdicts.
      2. `findings-bp.yaml` — Pass 1's output. Used in `standard` depth
         where Pass 3 is not scheduled; the gate still needs a finding
         set to count and (for `full` mode) to block on. Logged at WARNING
         so adopters see the fallback in CI output and can spot a missing
         Pass 3 schedule.
      3. Fail closed — when neither file is present, there is no authoritative
         finding set to gate. Raising GateInvariantViolation prevents a miswired
         state directory or isolated Pass 4 run from producing a false READY.

    Final findings validate through `Pass3Findings` so unresolved defender
    output fails closed before gate computation. BP fallback validates through
    the base `FindingsFile` and sets `pending_is_active=True` because
    standard depth does not run Pass 3.
    """
    final_path = state_dir / FINDINGS_FINAL_FILENAME
    if final_path.is_file():
        with final_path.open() as fh:
            data = yaml.safe_load(fh) or {}
        return _GateFindingsInput(
            findings=list(Pass3Findings.model_validate(data).findings),
            pending_is_active=False,
        )

    bp_path = state_dir / FINDINGS_BP_FILENAME
    if bp_path.is_file():
        logging.warning(
            "%s not found; gate computation falling back to %s "
            "(standard depth or missing Pass 3 output). Gate counts "
            "will reflect raw Pass 1 findings without defender verdicts.",
            FINDINGS_FINAL_FILENAME,
            FINDINGS_BP_FILENAME,
        )
        with bp_path.open() as fh:
            data = yaml.safe_load(fh) or {}
        return _GateFindingsInput(
            findings=list(FindingsFile.model_validate(data).findings),
            pending_is_active=True,
        )

    raise GateInvariantViolation(
        f"Pass 4 finalize: neither {FINDINGS_FINAL_FILENAME} nor "
        f"{FINDINGS_BP_FILENAME} found in {state_dir}; refusing to compute "
        "a ready gate without findings input"
    )


# ---------------------------------------------------------------------------
# Public finalizer
# ---------------------------------------------------------------------------


def finalize_pass4_outputs(
    *,
    state_dir: Path,
    config: ReviewConfig,
    branch: str,
    base_ref: str,
    elevator_matches: Sequence[ElevatorMatch],
    override: OverrideAudit,
    draft: SynthesisDraft,
    generated_at: str | None = None,
) -> GateFile:
    """Write `gate.yaml`, `synthesis.md`, and `ready-for-pr.md` (or delete it).

    Algorithm:

      1. Load findings (final preferred, BP fallback).
      2. Apply steelman-aware re-normalization for any defender drift.
      3. Resolve the branch modifier from config.
      4. Compute the GateFile.
      5. Atomically write `gate.yaml`.
      6. Compose and atomically write `synthesis.md` from the LLM draft +
         gate facts.
      7. If `gate.status == "ready"`: write `ready-for-pr.md`.
         Else: delete `ready-for-pr.md` if it exists from a prior cycle.
      8. Verify both required outputs (`gate.yaml`, `synthesis.md`) exist;
         raise `GateInvariantViolation` otherwise (maps to exit 3).

    Returns the computed GateFile so callers can derive the exit code
    (`status == "blocked"` -> EXIT_GATE_BLOCKED, else EXIT_OK).
    """
    findings_input = _load_findings_for_gate(state_dir)
    normalized = apply_steelman_aware_normalization(
        findings_input.findings, elevator_matches
    )

    branch_pattern, branch_modifier = match_branch_modifier(
        branch, config.branch_modifiers
    )

    gate = compute_gate(
        findings=normalized,
        branch=branch,
        branch_pattern=branch_pattern,
        branch_modifier=branch_modifier,
        base_ref=base_ref,
        override=override,
        pending_is_active=findings_input.pending_is_active,
        generated_at=generated_at,
    )

    atomic_write_yaml(state_dir / GATE_FILENAME, gate.model_dump(by_alias=True))

    synthesis = render_synthesis_md(draft=draft, gate=gate)
    atomic_write_text(state_dir / SYNTHESIS_FILENAME, synthesis)

    ready_path = state_dir / READY_FOR_PR_FILENAME
    if gate.status == "ready":
        atomic_write_text(ready_path, render_ready_for_pr_md(draft, gate))
    else:
        if ready_path.exists():
            ready_path.unlink()

    # Invariant check: post-success state must include the two required
    # outputs. A failure here means a write quietly succeeded but the
    # file disappeared (concurrent cleanup, manual deletion mid-run); the
    # stronger exit code helps operators distinguish "script crashed" (2)
    # from "script claimed success but state contradicts that" (3).
    for required in (state_dir / GATE_FILENAME, state_dir / SYNTHESIS_FILENAME):
        if not required.is_file():
            raise GateInvariantViolation(
                f"Pass 4 finalize: required output missing after write: {required}"
            )

    return gate


__all__ = [
    # Filenames
    "GATE_FILENAME",
    "SYNTHESIS_FILENAME",
    "READY_FOR_PR_FILENAME",
    "FINDINGS_FINAL_FILENAME",
    "FINDINGS_BP_FILENAME",
    # Models
    "GateCounts",
    "GateBlocker",
    "HotfixDebt",
    "GateFile",
    # Exceptions
    "GateInvariantViolation",
    # Pure functions
    "apply_steelman_aware_normalization",
    "compute_gate",
    "render_synthesis_md",
    "render_ready_for_pr_md",
    # Side-effecting finalizer
    "finalize_pass4_outputs",
]
