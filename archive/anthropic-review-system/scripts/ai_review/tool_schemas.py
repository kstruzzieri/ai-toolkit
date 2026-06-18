"""Pydantic models for Anthropic tool-use input/output across all passes.

Each pass declares a tool whose `input_schema` is one of these models'
JSON schema. The LLM populates the tool input; the script validates it via
`Model.model_validate(tool_use_block.input)` rather than parsing free text.
This is what eliminates fragile regex/markdown-fence parsing of LLM output.

Pass 0 (triage) emits `Triage`.
Pass 1 emits `Pass1Findings` (best-practices).
Pass 2 emits `Pass2Findings` (adversarial).
Pass 2.5 emits `Pass25Findings` (adversarial-security).
Pass 3 emits `Pass3Findings` (defender — deduped, steelmanned).
Pass 4 emits `SynthesisDraft`. Python computes the actual `GateFile`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .constants import DEPTH_LEVELS
from .findings import Finding


class Triage(BaseModel):
    """Pass 0 triage output: depth recommendation plus risk reasoning.

    Python ALWAYS enforces the deterministic elevator floor on top of this;
    the LLM cannot bypass it. The triage exists so the LLM can suggest a
    deeper depth than the elevator floor when the diff exposes risk signals
    the path-based elevator rules don't cover.
    """

    schema_version: int = 1
    recommended_depth: str
    reasoning: str
    risk_signals: list[str] = Field(default_factory=list)

    @field_validator("schema_version")
    @classmethod
    def _v(cls, value: int) -> int:
        if value != 1:
            raise ValueError(f"Triage.schema_version must be 1; got {value}")
        return value

    @field_validator("recommended_depth")
    @classmethod
    def _depth_known(cls, value: str) -> str:
        if value not in DEPTH_LEVELS:
            raise ValueError(
                f"Triage.recommended_depth must be one of {list(DEPTH_LEVELS)}; got {value!r}"
            )
        return value


class FindingsFile(BaseModel):
    """Base shape for any pass that emits a list of `Finding` records.

    Subclassed per pass so future per-pass validators can attach without
    touching the base model. The pass-specific subclasses (Pass1Findings,
    Pass2Findings, Pass25Findings, Pass3Findings) inherit unchanged in A.2;
    A.2.4 onward may add pass-specific invariants (e.g. Pass 3 requires
    every finding to carry a `steelman_verdict != pending`).
    """

    model_config = ConfigDict(populate_by_name=True)

    schema_version: int = 1
    findings: list[Finding] = Field(default_factory=list)

    @field_validator("schema_version")
    @classmethod
    def _v(cls, value: int) -> int:
        if value != 1:
            raise ValueError(f"FindingsFile.schema_version must be 1; got {value}")
        return value


def _check_pass_and_prefix(
    findings: list[Finding],
    *,
    expected_pass: str,
    expected_prefix: str,
    class_name: str,
) -> None:
    """Enforce that every finding has the expected pass name and id prefix.

    Catches a class of LLM mistakes where the model emits, e.g., a Pass 2
    finding into the Pass 1 tool output (wrong `pass_` field) or invents
    an id with the wrong prefix.
    """
    for i, f in enumerate(findings):
        if f.pass_ != expected_pass:
            raise ValueError(
                f"{class_name}.findings[{i}].pass is {f.pass_!r}; "
                f"expected {expected_pass!r}"
            )
        if not f.id.startswith(expected_prefix):
            raise ValueError(
                f"{class_name}.findings[{i}].id is {f.id!r}; "
                f"expected prefix {expected_prefix!r}"
            )


class Pass1Findings(FindingsFile):
    """Best-practices pass output. Every finding must have `pass=best-practices` and id `BP-NNN`."""

    @model_validator(mode="after")
    def _findings_consistent(self) -> Pass1Findings:
        _check_pass_and_prefix(
            self.findings,
            expected_pass="best-practices",
            expected_prefix="BP-",
            class_name="Pass1Findings",
        )
        return self


class Pass2Findings(FindingsFile):
    """Adversarial pass output. Every finding must have `pass=adversarial` and id `ADV-NNN`."""

    @model_validator(mode="after")
    def _findings_consistent(self) -> Pass2Findings:
        _check_pass_and_prefix(
            self.findings,
            expected_pass="adversarial",
            expected_prefix="ADV-",
            class_name="Pass2Findings",
        )
        return self


class Pass25Findings(FindingsFile):
    """Adversarial-security pass output. Every finding must have
    `pass=adversarial-security` and id `SEC-NNN`. Used only at `paranoid` depth.
    """

    @model_validator(mode="after")
    def _findings_consistent(self) -> Pass25Findings:
        _check_pass_and_prefix(
            self.findings,
            expected_pass="adversarial-security",
            expected_prefix="SEC-",
            class_name="Pass25Findings",
        )
        return self


class Pass3Findings(FindingsFile):
    """Defender pass output. Findings carry their original `pass` and id
    prefix (Pass 3 merges Pass 1/2/2.5 findings rather than minting new
    ones except DEF-*), but every finding must have a resolved
    `steelman_verdict` plus reason and superseded_by where required.

    Invariants:
      - `steelman_verdict` is never `"pending"` (the defender's job is to
        resolve every finding).
      - When verdict is `downgraded`, `rejected`, or `superseded`, the
        `steelman_reason` must be non-empty.
      - When verdict is `superseded`, the `superseded_by` field must
        identify the replacing finding.
    """

    @model_validator(mode="after")
    def _findings_resolved(self) -> Pass3Findings:
        by_id: dict[str, Finding] = {}
        duplicates: list[str] = []
        for f in self.findings:
            if f.id in by_id:
                duplicates.append(f.id)
            by_id[f.id] = f
        if duplicates:
            unique = ", ".join(sorted(set(duplicates)))
            raise ValueError(f"Pass3Findings contains duplicate finding IDs: {unique}")

        for i, f in enumerate(self.findings):
            if f.steelman_verdict == "pending":
                raise ValueError(
                    f"Pass3Findings.findings[{i}] ({f.id}) has steelman_verdict "
                    f"'pending'; the defender pass must resolve every finding"
                )
            if (
                f.steelman_verdict in ("downgraded", "rejected", "superseded")
                and not f.steelman_reason.strip()
            ):
                raise ValueError(
                    f"Pass3Findings.findings[{i}] ({f.id}) has empty "
                    f"steelman_reason; required when steelman_verdict is "
                    f"{f.steelman_verdict!r}"
                )
            if _is_superseded(f) and not f.superseded_by.strip():
                raise ValueError(
                    f"Pass3Findings.findings[{i}] ({f.id}) has empty "
                    f"superseded_by; required when steelman_verdict is "
                    f"'superseded' or status is 'superseded'"
                )
        for f in self.findings:
            if _is_superseded(f):
                _validate_superseded_chain(f, by_id)
        return self


def _is_superseded(f: Finding) -> bool:
    return f.steelman_verdict == "superseded" or f.status == "superseded"


def _is_active_terminal(f: Finding) -> bool:
    return (
        not _is_superseded(f)
        and f.status not in ("rejected", "fixed")
        and f.steelman_verdict in ("confirmed", "downgraded")
    )


def _validate_superseded_chain(
    start: Finding,
    by_id: dict[str, Finding],
) -> None:
    """Ensure a superseded finding resolves to one active replacement.

    Without this, a final findings file can create cycles like
    `BP-001 -> BP-002 -> BP-001`; the gate then treats both as inactive and
    reports ready. The defender may chain deduplications, but the chain must
    terminate at a non-superseded active finding the gate will evaluate.
    """
    seen: list[str] = [start.id]
    current = start
    while _is_superseded(current):
        target_id = current.superseded_by.strip()
        target = by_id.get(target_id)
        if target is None:
            raise ValueError(
                f"Pass3Findings finding {current.id} is superseded by absent "
                f"target {target_id!r}"
            )
        if target.id in seen:
            chain = " -> ".join([*seen, target.id])
            raise ValueError(f"Pass3Findings superseded chain contains cycle: {chain}")
        seen.append(target.id)
        current = target

    if not _is_active_terminal(current):
        chain = " -> ".join(seen)
        raise ValueError(
            "Pass3Findings superseded chain must terminate at an active "
            f"confirmed/downgraded replacement; got {current.id} with "
            f"status={current.status!r}, steelman_verdict={current.steelman_verdict!r} "
            f"in chain {chain}"
        )


class SynthesisDraft(BaseModel):
    """Pass 4 LLM output: human-readable synthesis + PR-readiness draft text.

    Python computes the actual `gate.yaml` from `findings-final.yaml` plus
    branch modifiers; the LLM does NOT decide gate status. The
    `pr_ready_text` field is the markdown body Python writes to
    `ready-for-pr.md` IFF the computed gate status is `ready`.
    """

    schema_version: int = 1
    summary: str
    blocking_callouts: list[str] = Field(default_factory=list)
    advisory_callouts: list[str] = Field(default_factory=list)
    pr_ready_text: str | None = None

    @field_validator("schema_version")
    @classmethod
    def _v(cls, value: int) -> int:
        if value != 1:
            raise ValueError(f"SynthesisDraft.schema_version must be 1; got {value}")
        return value


# JSON schema generation helper -------------------------------------------------


def tool_input_schema(model_cls: type[BaseModel]) -> dict:
    """Return the JSON schema for a Pydantic model, suitable for the
    Anthropic tool-use `input_schema` field.

    Pydantic v2's `model_json_schema()` produces a JSON Schema draft 2020-12
    structure. Anthropic's tool-use API accepts the standard shape, but
    certain features (`$defs`, `$ref`, strict `additionalProperties`) have
    documented edge cases. A.7 dry-run validates real-call acceptance for
    every pass tool; if a 400 surfaces, this helper is the place to flatten
    or post-process the emitted schema.
    """
    # TODO(A.7 dry-run): verify the emitted schema is accepted by Anthropic
    # tool-use for each of Triage, Pass{1,2,2.5,3}Findings, SynthesisDraft.
    # If 400s surface, post-process here (e.g. inline $defs, drop unsupported
    # JSON Schema keywords).
    return model_cls.model_json_schema()
