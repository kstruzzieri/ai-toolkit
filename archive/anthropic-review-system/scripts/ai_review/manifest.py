"""Run manifest and per-pass provenance cache.

Two artifacts live here:

  - `run.yaml` — the reproducibility manifest. One file per cycle, written
    atomically after each pass and again at cycle end. Captures branch,
    base ref, diff hash, prompt hashes, models per pass, executed/skipped
    passes, token usage, overrides, diff truncation metadata, and the
    generated_at timestamp.

  - `.cache/pass-N.yaml` — the per-pass provenance record. Used as the
    skip-cache key: when re-running a pass, if the previously-recorded
    provenance matches the current inputs (diff, prompt, config, model,
    tool schema, input file hashes) AND the output file exists, the LLM
    call is skipped and the previous output is returned.

A.2.5 builds the data shapes, hashing helpers, atomic writers, the
`should_skip_pass` decision, and the `RunManifestBuilder` accumulator
that A.2.6's cycle orchestrator will feed. A.2.5 does NOT yet:

  - emit the manifest from the cli entrypoint (A.2.6 wires the cycle)
  - implement Pass 4 gate-aware skip semantics (depends on A.2.7's
    gate.yaml computation)
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .gitlib import ChangedFile
from .io_utils import atomic_write_yaml

CACHE_DIRNAME = ".cache"
RUN_MANIFEST_FILENAME = "run.yaml"


# ---------------------------------------------------------------------------
# Hash helpers
# ---------------------------------------------------------------------------


def hash_text(text: str) -> str:
    """sha256 hex digest of utf-8-encoded text. Stable across runs.

    Used for diff, post-strip prompt content, and any input file content
    that participates in skip-cache decisions.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_json(obj: Any) -> str:
    """sha256 of canonicalized JSON. Stable across dict orderings.

    Used for config excerpts and tool input schemas — anywhere the input
    is a dict whose key order is not meaningful but whose content
    determines skip behavior.
    """
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hash_text(canonical)


# ---------------------------------------------------------------------------
# Auxiliary models
# ---------------------------------------------------------------------------


class TokenUsage(BaseModel):
    """Per-pass token accounting. Aggregated into the manifest's
    `token_usage` field; lets adopters see cache savings in `run.yaml`.
    """

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cache_creation_input_tokens: int = Field(default=0, ge=0)
    cache_read_input_tokens: int = Field(default=0, ge=0)

    def add(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_creation_input_tokens=(
                self.cache_creation_input_tokens
                + other.cache_creation_input_tokens
            ),
            cache_read_input_tokens=(
                self.cache_read_input_tokens + other.cache_read_input_tokens
            ),
        )


class OverrideAudit(BaseModel):
    """Records when an `--override-elevators` invocation forced a depth
    below the deterministic elevator floor.

    Written to both `run.yaml` and `gate.yaml` (A.2.7) so the audit trail
    survives in the persistent review branch even if the runtime state
    directory is gitignored.
    """

    active: bool = False
    forced_depth: str | None = None
    elevator_matches: list[str] = Field(default_factory=list)
    audit_note: str = ""


class CacheFlags(BaseModel):
    """Snapshot of which caching paths were enabled for this run."""

    prompt_cache_enabled: bool = True
    diff_cache_enabled: bool = True


class DiffMetadata(BaseModel):
    """Per-run diff statistics, recorded once."""

    diff_hash: str
    diff_truncated: bool = False
    diff_original_chars: int = Field(default=0, ge=0)
    diff_reviewed_chars: int = Field(default=0, ge=0)


# ---------------------------------------------------------------------------
# Run manifest (run.yaml)
# ---------------------------------------------------------------------------


class RunManifest(BaseModel):
    """The per-cycle reproducibility manifest written to
    `docs/ai/state/<branch>/run.yaml`.

    Field semantics:

      - `prompt_hashes`, `models`, `token_usage` are keyed by pass id
        (string: "0", "1", "2", "2.5", "3", "4") to match the rest of
        the toolkit's vocabulary.
      - `executed_passes` and `skipped_passes` are ordered lists in the
        order the cycle would have run them.
      - `generated_at` is an RFC 3339 / ISO 8601 UTC string ending in `Z`.
    """

    model_config = ConfigDict(populate_by_name=True)

    schema_version: int = 1
    branch: str
    base_ref: str
    merge_base: str
    head_sha: str
    diff_hash: str
    diff_truncated: bool = False
    diff_original_chars: int = Field(default=0, ge=0)
    diff_reviewed_chars: int = Field(default=0, ge=0)
    changed_files: list[dict[str, Any]] = Field(default_factory=list)
    config_hash: str
    prompt_hashes: dict[str, str] = Field(default_factory=dict)
    models: dict[str, str] = Field(default_factory=dict)
    executed_passes: list[str] = Field(default_factory=list)
    skipped_passes: list[str] = Field(default_factory=list)
    cache: CacheFlags = Field(default_factory=CacheFlags)
    override: OverrideAudit = Field(default_factory=OverrideAudit)
    token_usage: dict[str, TokenUsage] = Field(default_factory=dict)
    generated_at: str

    @field_validator("schema_version")
    @classmethod
    def _v(cls, value: int) -> int:
        if value != 1:
            raise ValueError(
                f"RunManifest.schema_version must be 1; got {value}"
            )
        return value


# ---------------------------------------------------------------------------
# Per-pass provenance (.cache/pass-N.yaml)
# ---------------------------------------------------------------------------


class PassProvenance(BaseModel):
    """Skip-cache key for one pass. A pass is skipped iff a previously
    written `PassProvenance` for the same `pass_id` equals the current
    one AND the recorded output file still exists.

    All hashes are sha256 hex digests so the cache file is plain ASCII
    and survives diff-friendly review-branch commits.

    `input_file_hashes` carries the hash of every prior-pass output
    that was passed in via `prior_pass_inputs`, keyed by the label the
    caller supplied. Changes to any upstream pass's output therefore
    invalidate downstream skip decisions.
    """

    model_config = ConfigDict(populate_by_name=True)

    schema_version: int = 1
    pass_id: str
    diff_hash: str
    prompt_hash: str
    config_hash: str
    model: str
    tool_schema_hash: str
    input_file_hashes: dict[str, str] = Field(default_factory=dict)
    output_filename: str
    generated_at: str

    @field_validator("schema_version")
    @classmethod
    def _v(cls, value: int) -> int:
        if value != 1:
            raise ValueError(
                f"PassProvenance.schema_version must be 1; got {value}"
            )
        return value

    def cache_key_fields(self) -> dict[str, Any]:
        """Return the subset of fields that participate in skip decisions.

        Deliberately excludes `generated_at` (always changes between
        runs) and `output_filename` (deterministic from pass_id but
        useful to record). The output's existence is checked separately.
        """
        return {
            "pass_id": self.pass_id,
            "diff_hash": self.diff_hash,
            "prompt_hash": self.prompt_hash,
            "config_hash": self.config_hash,
            "model": self.model,
            "tool_schema_hash": self.tool_schema_hash,
            "input_file_hashes": dict(self.input_file_hashes),
        }


def should_skip_pass(
    *,
    previous: PassProvenance | None,
    candidate: PassProvenance,
    output_path: Path,
) -> bool:
    """True iff a previous provenance exists, all cache-key fields match,
    AND the output file still exists.

    The output existence check is the third safety: if an adopter
    deleted `findings-bp.yaml` to force a re-run, the cache won't lie.
    """
    if previous is None:
        return False
    if previous.cache_key_fields() != candidate.cache_key_fields():
        return False
    return output_path.is_file()


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------


def write_run_manifest(state_dir: Path, manifest: RunManifest) -> Path:
    """Atomically write run.yaml. Returns the written path."""
    path = state_dir / RUN_MANIFEST_FILENAME
    atomic_write_yaml(path, manifest.model_dump(by_alias=True))
    return path


def read_run_manifest(state_dir: Path) -> RunManifest | None:
    """Read a previously-written run.yaml. Returns None when missing."""
    path = state_dir / RUN_MANIFEST_FILENAME
    if not path.is_file():
        return None
    with path.open() as fh:
        data = yaml.safe_load(fh) or {}
    return RunManifest.model_validate(data)


def _provenance_path(state_dir: Path, pass_id: str) -> Path:
    """Map a pass id to its on-disk provenance path.

    Pass id `2.5` becomes `pass-2-5.yaml` because filesystems and shells
    don't love dots in stems; the semantic id stays `2.5` in YAML content.
    """
    safe_id = pass_id.replace(".", "-")
    return state_dir / CACHE_DIRNAME / f"pass-{safe_id}.yaml"


def write_pass_provenance(
    state_dir: Path, provenance: PassProvenance
) -> Path:
    """Atomically write `.cache/pass-N.yaml`. Returns the written path."""
    path = _provenance_path(state_dir, provenance.pass_id)
    atomic_write_yaml(path, provenance.model_dump(by_alias=True))
    return path


def read_pass_provenance(
    state_dir: Path, pass_id: str
) -> PassProvenance | None:
    """Read previously-written provenance for `pass_id`. Returns None
    when the file is missing (first run, or cache was cleared).
    """
    path = _provenance_path(state_dir, pass_id)
    if not path.is_file():
        return None
    with path.open() as fh:
        data = yaml.safe_load(fh) or {}
    return PassProvenance.model_validate(data)


# ---------------------------------------------------------------------------
# Time
# ---------------------------------------------------------------------------


def now_iso8601_utc() -> str:
    """Return current UTC time as `YYYY-MM-DDTHH:MM:SSZ`. Stable format
    that survives YAML round-trip without quoting surprises.
    """
    return _dt.datetime.now(tz=_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------


class RunManifestBuilder:
    """Accumulates per-pass results into a `RunManifest`.

    The cycle orchestrator (A.2.6) creates one builder at cycle start,
    feeds each `run_pass` result via `record_pass`, and calls `build()`
    at cycle end. Single-pass mode (A.2.5 isolation) constructs a
    builder with one pass's data.

    Builder is not thread-safe; the script is single-threaded by design.
    """

    def __init__(
        self,
        *,
        branch: str,
        base_ref: str,
        merge_base: str,
        head_sha: str,
        diff_metadata: DiffMetadata,
        changed_files: list[ChangedFile],
        config_hash: str,
        cache: CacheFlags,
        override: OverrideAudit | None = None,
    ) -> None:
        self._branch = branch
        self._base_ref = base_ref
        self._merge_base = merge_base
        self._head_sha = head_sha
        self._diff_metadata = diff_metadata
        self._changed_files = changed_files
        self._config_hash = config_hash
        self._cache = cache
        self._override = override or OverrideAudit()
        self._prompt_hashes: dict[str, str] = {}
        self._models: dict[str, str] = {}
        self._token_usage: dict[str, TokenUsage] = {}
        self._executed: list[str] = []
        self._skipped: list[str] = []

    def record_pass(
        self,
        *,
        pass_id: str,
        provenance: PassProvenance,
        model: str,
        skipped: bool,
        token_usage: TokenUsage | None = None,
    ) -> None:
        """Record one pass's outcome. Called after `run_pass` returns.

        `skipped=True` indicates the skip cache hit; `token_usage` is
        None in that case and a populated `TokenUsage` otherwise.
        """
        self._prompt_hashes[pass_id] = provenance.prompt_hash
        self._models[pass_id] = model
        if skipped:
            self._skipped.append(pass_id)
        else:
            self._executed.append(pass_id)
        if token_usage is not None:
            self._token_usage[pass_id] = token_usage

    def build(self) -> RunManifest:
        return RunManifest(
            schema_version=1,
            branch=self._branch,
            base_ref=self._base_ref,
            merge_base=self._merge_base,
            head_sha=self._head_sha,
            diff_hash=self._diff_metadata.diff_hash,
            diff_truncated=self._diff_metadata.diff_truncated,
            diff_original_chars=self._diff_metadata.diff_original_chars,
            diff_reviewed_chars=self._diff_metadata.diff_reviewed_chars,
            changed_files=[
                {
                    "path": cf.path,
                    "status": cf.status,
                    "old_path": cf.old_path,
                }
                for cf in self._changed_files
            ],
            config_hash=self._config_hash,
            prompt_hashes=dict(self._prompt_hashes),
            models=dict(self._models),
            executed_passes=list(self._executed),
            skipped_passes=list(self._skipped),
            cache=self._cache,
            override=self._override,
            token_usage=dict(self._token_usage),
            generated_at=now_iso8601_utc(),
        )


__all__ = [
    "CACHE_DIRNAME",
    "RUN_MANIFEST_FILENAME",
    "CacheFlags",
    "DiffMetadata",
    "OverrideAudit",
    "PassProvenance",
    "RunManifest",
    "RunManifestBuilder",
    "TokenUsage",
    "hash_json",
    "hash_text",
    "now_iso8601_utc",
    "read_pass_provenance",
    "read_run_manifest",
    "should_skip_pass",
    "write_pass_provenance",
    "write_run_manifest",
]
