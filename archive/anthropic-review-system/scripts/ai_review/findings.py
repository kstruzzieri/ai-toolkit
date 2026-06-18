"""Pydantic models for review findings and severity-floor normalization metadata.

These models mirror the YAML schema documented in
`templates/universal-docs/finding-schema.md`. Validators enforce ID format,
enum vocabularies, and line-range consistency; the elevator severity-floor
upgrade path in `policy.apply_severity_floor` re-validates through these
models rather than bypassing them.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .constants import (
    CONFIDENCE_LEVELS,
    FINDING_ID_PATTERN,
    FINDING_ID_REGEX,
    PASS_NAMES,
    SEVERITY_LEVELS,
    STATUS_VALUES,
    STEELMAN_VERDICTS,
)


class FindingNormalization(BaseModel):
    """Metadata recorded on a finding when an elevator severity floor was applied."""

    original_severity: str
    elevator_applied: bool = True
    elevator_rule_id: str
    severity_floor: str
    reason: str

    @field_validator("original_severity", "severity_floor")
    @classmethod
    def _severity_known(cls, value: str) -> str:
        if value not in SEVERITY_LEVELS:
            raise ValueError(
                f"FindingNormalization severity must be one of {list(SEVERITY_LEVELS)}; got {value!r}"
            )
        return value


class Finding(BaseModel):
    """A single review finding.

    Mirrors the YAML schema in templates/universal-docs/finding-schema.md. Most
    fields default to permissive values so tests can construct minimal findings;
    real findings emitted by passes will populate the full structure.
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str
    pass_: str = Field(..., alias="pass")
    severity: str
    category: str
    file: str
    line: int = Field(..., gt=0)
    line_end: int | None = Field(default=None, gt=0)
    claim: str
    evidence: str = ""
    why_it_matters: str = ""
    suggested_fix: str | None = None
    confidence: str = "medium"
    status: str = "open"
    steelman_verdict: str = "pending"
    steelman_reason: str = ""
    superseded_by: str = ""
    fix_commit: str = ""
    normalization: FindingNormalization | None = None

    @model_validator(mode="after")
    def _line_range_consistent(self) -> Finding:
        if self.line_end is not None and self.line_end < self.line:
            raise ValueError(
                f"Finding.line_end ({self.line_end}) must be >= line ({self.line})"
            )
        return self

    @field_validator("id")
    @classmethod
    def _id_well_formed(cls, value: str) -> str:
        if not FINDING_ID_REGEX.match(value):
            raise ValueError(
                f"Finding.id must match {FINDING_ID_PATTERN}; got {value!r}"
            )
        return value

    @field_validator("severity")
    @classmethod
    def _severity_known(cls, value: str) -> str:
        if value not in SEVERITY_LEVELS:
            raise ValueError(
                f"Finding.severity must be one of {list(SEVERITY_LEVELS)}; got {value!r}"
            )
        return value

    @field_validator("confidence")
    @classmethod
    def _confidence_known(cls, value: str) -> str:
        if value not in CONFIDENCE_LEVELS:
            raise ValueError(
                f"Finding.confidence must be one of {list(CONFIDENCE_LEVELS)}; got {value!r}"
            )
        return value

    @field_validator("status")
    @classmethod
    def _status_known(cls, value: str) -> str:
        if value not in STATUS_VALUES:
            raise ValueError(
                f"Finding.status must be one of {list(STATUS_VALUES)}; got {value!r}"
            )
        return value

    @field_validator("steelman_verdict")
    @classmethod
    def _verdict_known(cls, value: str) -> str:
        if value not in STEELMAN_VERDICTS:
            raise ValueError(
                f"Finding.steelman_verdict must be one of {list(STEELMAN_VERDICTS)}; got {value!r}"
            )
        return value

    @field_validator("pass_")
    @classmethod
    def _pass_name_known(cls, value: str) -> str:
        if value not in PASS_NAMES:
            raise ValueError(
                f"Finding.pass must be one of {list(PASS_NAMES)}; got {value!r}"
            )
        return value
