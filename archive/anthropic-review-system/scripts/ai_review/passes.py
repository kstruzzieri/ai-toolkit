"""Pass execution: dispatch table, run_pass, cold-context assertion.

`run_pass` is the provider-neutral orchestration boundary. It accepts an
`LLMClient`, builds the API payload from prompt + config + diff + extras,
optionally verifies the payload is cold for adversarial passes, calls the
client's tool-use entry point, validates the result through the pass's
output model, applies severity-floor normalization where applicable, and
writes the YAML output atomically.

Cold-context discipline: cold passes (2 and 2.5) MUST NOT receive prior
findings via `prior_pass_inputs`, and MUST receive a `forbidden_canaries`
list (often empty in single-pass mode; populated by the cycle orchestrator
in cycle mode from in-memory prior results). `assert_cold_context` is a
pure payload scanner — it does not read findings files. The cold guarantee
comes from dependency-graph discipline plus this assertion, not from any
"trust the implementation to skip the read" hope.

Errors raised here are mapped to exit codes by `cli.py`:
  - `PriorPassOutputMissing` -> EXIT_SCRIPT_ERROR (2)
  - `ColdContextViolation` -> EXIT_SCRIPT_ERROR (2)
  - `pydantic.ValidationError` -> EXIT_SCRIPT_ERROR (2)
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from .cache import build_system_blocks, build_tool_schema_block, build_user_blocks
from .config import ReviewConfig
from .constants import FINDING_ID_REGEX
from .findings import Finding
from .gitlib import ChangedFile
from .io_utils import atomic_write_yaml
from .policy import ElevatorMatch, apply_severity_floor
from .provider import LLMClient
from .tool_schemas import (
    FindingsFile,
    Pass1Findings,
    Pass2Findings,
    Pass3Findings,
    Pass25Findings,
    SynthesisDraft,
    Triage,
    tool_input_schema,
)

# -----------------------------------------------------------------------------
# Exceptions
# -----------------------------------------------------------------------------


class ColdContextViolation(Exception):
    """A cold pass's API-bound payload contained a forbidden canary.

    `canary` is the offending string (a prior finding's id or claim prefix).
    `path` describes where it appeared, e.g. `user_blocks[1].text`.
    """

    def __init__(self, canary: str, path: str) -> None:
        self.canary = canary
        self.path = path
        super().__init__(
            f"cold-context violation: canary {canary!r} found at {path}"
        )


class PriorPassOutputMissing(Exception):
    """A scheduled prior pass output is missing on disk.

    Raised by the cycle orchestrator (A.2.6) when a pass earlier in the
    schedule failed to produce its findings file. Treated as a hard error
    rather than silently proceeding with incomplete inputs.
    """


class PromptFileMissing(Exception):
    """The prompt file for a pass could not be located.

    Distinct from `PriorPassOutputMissing` so cli.py / the orchestrator can
    report the difference to adopters.
    """


# -----------------------------------------------------------------------------
# Pass specification table
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class PassSpec:
    """Static metadata for one review pass.

    Fields are immutable so callers can rely on the table as a contract.
    Output filenames and prompt filenames match the schema in
    `templates/universal-docs/finding-schema.md`.
    """

    pass_id: str
    pass_name: str
    prompt_filename: str
    tool_name: str
    tool_description: str
    output_model: type[BaseModel]
    output_filename: str
    requires_cold: bool
    produces_findings: bool


PASSES: dict[str, PassSpec] = {
    "0": PassSpec(
        pass_id="0",
        pass_name="triage",
        prompt_filename="pass-0-triage.md",
        tool_name="emit_triage",
        tool_description=(
            "Emit a triage recommendation: depth + risk signals. "
            "Python remains authoritative on the elevator floor."
        ),
        output_model=Triage,
        output_filename="triage.yaml",
        requires_cold=False,
        produces_findings=False,
    ),
    "1": PassSpec(
        pass_id="1",
        pass_name="best-practices",
        prompt_filename="pass-1-best-practices.md",
        tool_name="submit_best_practices_findings",
        tool_description="Submit best-practices review findings (BP-NNN ids).",
        output_model=Pass1Findings,
        output_filename="findings-bp.yaml",
        requires_cold=False,
        produces_findings=True,
    ),
    "2": PassSpec(
        pass_id="2",
        pass_name="adversarial",
        prompt_filename="pass-2-adversarial.md",
        tool_name="submit_adversarial_findings",
        tool_description="Submit adversarial review findings (ADV-NNN ids).",
        output_model=Pass2Findings,
        output_filename="findings-adv.yaml",
        requires_cold=True,
        produces_findings=True,
    ),
    "2.5": PassSpec(
        pass_id="2.5",
        pass_name="adversarial-security",
        prompt_filename="pass-2-5-adversarial-security.md",
        tool_name="submit_adversarial_security_findings",
        tool_description=(
            "Submit security-focused adversarial review findings (SEC-NNN ids). "
            "Used only at paranoid depth."
        ),
        output_model=Pass25Findings,
        output_filename="findings-adv-security.yaml",
        requires_cold=True,
        produces_findings=True,
    ),
    "3": PassSpec(
        pass_id="3",
        pass_name="defender",
        prompt_filename="pass-3-defender.md",
        tool_name="submit_defender_findings",
        tool_description=(
            "Submit defender review: steelman, dedupe, resolve every "
            "prior-pass finding with a verdict + reason."
        ),
        output_model=Pass3Findings,
        output_filename="findings-final.yaml",
        requires_cold=False,
        produces_findings=True,
    ),
    "4": PassSpec(
        pass_id="4",
        pass_name="synthesis",
        prompt_filename="pass-4-synthesis-gate.md",
        tool_name="emit_synthesis_draft",
        tool_description=(
            "Emit human-readable synthesis and PR-ready text. Python "
            "computes the gate; the LLM does not decide gate.status."
        ),
        output_model=SynthesisDraft,
        # The LLM draft is persisted separately so A.2.7's gate writer can
        # compose synthesis.md from it. A.2.4 only writes the draft.
        output_filename="synthesis-draft.yaml",
        requires_cold=False,
        produces_findings=False,
    ),
}


# -----------------------------------------------------------------------------
# Prompt handling
# -----------------------------------------------------------------------------


# H2 detection accepts any whitespace after `##` (single space, multiple
# spaces, tabs). Live-context detection is case-insensitive to forgive
# adopter typos like `## Live Context` (capital C).
_H2_HEADING_RE = re.compile(r"^##\s+(.*?)\s*$")
_LIVE_CONTEXT_HEADING_LOWER = "live context"


def extract_system_prompt(prompt_text: str) -> str:
    """Strip the `## Live context` H2 section from a prompt markdown file.

    The Live Context section uses Claude Code slash-command `!`backtick``
    syntax which is inert when sent through the Anthropic API. The driver
    builds the live context itself (config excerpt, diff, changed files);
    this function removes the inert block while preserving every other
    section, including the H1 title and the rest of the prompt body.

    Robust to:
      - case variations: `## Live context`, `## Live Context`, `## LIVE CONTEXT`
      - whitespace variations: `##  Live context`, `##\tLive context`
      - sub-headings (`### Diff`) inside the Live context section are
        correctly dropped because the flag only flips on H2 lines.

    Algorithm: scan lines; whenever an H2 heading appears, flip a flag
    based on whether the heading text (case-folded, trimmed) starts with
    `live context`; emit lines while the flag is false.
    """
    output: list[str] = []
    in_live_context = False
    for line in prompt_text.splitlines(keepends=True):
        match = _H2_HEADING_RE.match(line)
        if match:
            heading_text = match.group(1).strip().lower()
            in_live_context = heading_text.startswith(_LIVE_CONTEXT_HEADING_LOWER)
        if not in_live_context:
            output.append(line)
    return "".join(output).rstrip() + "\n"


# -----------------------------------------------------------------------------
# Cold-context canaries
# -----------------------------------------------------------------------------


def collect_canaries(findings: Sequence[Finding]) -> list[str]:
    """Return the canary strings to forbid in cold-pass payloads.

    Canaries are:
      - each finding's exact id (e.g. `BP-042`)
      - the first 80 normalized characters of each finding's `claim`
        (whitespace collapsed)

    Used by the cycle orchestrator (A.2.6) to assemble canaries from
    in-memory prior-pass results. Cold passes never read findings files
    themselves; the orchestrator passes the canary list explicitly.

    Returned list is deduplicated, order preserved.
    """
    canaries: list[str] = []
    for f in findings:
        canaries.append(f.id)
        normalized = " ".join(f.claim.split())
        if normalized:
            canaries.append(normalized[:80])
    seen: set[str] = set()
    out: list[str] = []
    for c in canaries:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


# Keys whose values are short typed metadata (e.g. "text", "ephemeral",
# "tool_use", "1h"), not prose. Canaries cannot appear here without the
# whole block being malformed; skipping them avoids false positives.
_METADATA_KEYS: frozenset[str] = frozenset({"type", "ttl"})


def _walk_text_blocks(payload: Any, path: str) -> list[tuple[str, str]]:
    """Recursively walk a payload tree, returning (path, value) for every
    string value that could carry a canary.

    Anthropic content blocks carry text under `block["text"]`; tool entries
    carry it under `tool["description"]`; some content blocks may also have
    text under other prose-bearing keys. We scan every string value EXCEPT
    those under known short-enum metadata keys (`type`, `ttl`), so the
    scanner stays robust to future SDK additions of new prose-bearing keys.
    """
    results: list[tuple[str, str]] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            child_path = f"{path}.{key}" if path else str(key)
            if isinstance(value, str):
                if key not in _METADATA_KEYS:
                    results.append((child_path, value))
            else:
                results.extend(_walk_text_blocks(value, child_path))
    elif isinstance(payload, list):
        for i, item in enumerate(payload):
            results.extend(_walk_text_blocks(item, f"{path}[{i}]"))
    return results


def assert_cold_context(
    *,
    system_blocks: list[dict[str, Any]],
    user_blocks: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    forbidden_canaries: Sequence[str],
) -> None:
    """Raise `ColdContextViolation` if any forbidden canary appears in the
    API-bound payload.

    Pure function: scans the in-memory payload only. Does NOT read prior
    findings files. The cold guarantee comes from:
      1. Dependency-graph discipline — callers must not include prior
         findings in `extras` / `user_blocks` for cold passes.
      2. This payload-level assertion as defense-in-depth.

    Path reporting looks like `user_blocks[1].text` so the violation is
    easy to triage.
    """
    targets = (
        ("system_blocks", system_blocks),
        ("user_blocks", user_blocks),
        ("tools", tools),
    )
    normalized_cache: dict[str, str] = {}
    for label, payload in targets:
        for path, text in _walk_text_blocks(payload, label):
            for canary in forbidden_canaries:
                if not canary:
                    continue
                if FINDING_ID_REGEX.match(canary):
                    found = canary in text
                else:
                    normalized_text = normalized_cache.setdefault(
                        path, " ".join(text.split())
                    )
                    found = canary in text or canary in normalized_text
                if found:
                    raise ColdContextViolation(canary=canary, path=path)


# -----------------------------------------------------------------------------
# Prior-output loading (used by the cycle orchestrator in A.2.6)
# -----------------------------------------------------------------------------


def load_prior_findings_file(
    state_dir: Path, filename: str
) -> FindingsFile:
    """Load and validate a previously-written findings YAML file.

    Raises `PriorPassOutputMissing` if the file does not exist. Used by
    the cycle orchestrator to gather prior-pass outputs before invoking
    later passes; raising loudly here is what makes "scheduled prior
    output missing -> exit 2" enforceable.

    The returned `FindingsFile` is the base class; the orchestrator
    decides whether to coerce to a per-pass subclass.
    """
    path = state_dir / filename
    if not path.is_file():
        raise PriorPassOutputMissing(
            f"prior pass output missing: expected file at {path}"
        )
    with path.open() as fh:
        data = yaml.safe_load(fh) or {}
    return FindingsFile.model_validate(data)


# -----------------------------------------------------------------------------
# Single-pass orchestration
# -----------------------------------------------------------------------------


def _build_config_excerpt(config: ReviewConfig, spec: PassSpec) -> str:
    """Render the parts of config relevant to a pass as advisory YAML.

    The LLM sees this as context for severity calibration; Python remains
    authoritative on policy (elevator floors are re-applied after the LLM
    emits findings).
    """
    excerpt: dict[str, Any] = {
        "pass": spec.pass_name,
        "elevators": [
            {
                "id": rule.id,
                "paths": list(rule.paths),
                "severity_floor": rule.severity_floor,
            }
            for rule in config.elevators
        ],
    }
    return yaml.safe_dump(excerpt, sort_keys=False)


def _build_changed_files_extra(changed_files: Sequence[ChangedFile]) -> str:
    """Render changed-files metadata as YAML for the user-block extras.

    Status letters (A/M/D/R/C) and rename source paths are included so
    the LLM can see exactly what changed without re-parsing the diff.
    """
    return yaml.safe_dump(
        {
            "changed_files": [
                {
                    "path": cf.path,
                    "status": cf.status,
                    "old_path": cf.old_path,
                }
                for cf in changed_files
            ]
        },
        sort_keys=False,
    )


def _normalize_findings_file(
    validated: FindingsFile,
    matches: Sequence[ElevatorMatch],
) -> FindingsFile:
    """Apply elevator severity floors to every finding and re-validate the
    whole file via Pydantic so per-pass invariants run again.
    """
    normalized = [
        apply_severity_floor(f, matches) for f in validated.findings
    ]
    payload = validated.model_dump(by_alias=True)
    payload["findings"] = [f.model_dump(by_alias=True) for f in normalized]
    return type(validated).model_validate(payload)


def run_pass(
    *,
    client: LLMClient,
    spec: PassSpec,
    state_dir: Path,
    prompts_dir: Path,
    config: ReviewConfig,
    diff_text: str,
    changed_files: Sequence[ChangedFile],
    elevator_matches: Sequence[ElevatorMatch],
    model: str,
    prior_pass_inputs: dict[str, str] | None = None,
    forbidden_canaries: Sequence[str] | None = None,
    enable_prompt_cache: bool = True,
    max_tokens: int = 4096,
) -> Path:
    """Run a single pass end-to-end. Returns the written YAML path.

    Arguments:
      `client`           -- the LLMClient (real or fake)
      `spec`             -- the PassSpec from PASSES
      `state_dir`        -- `docs/ai/state/<branch>/`; created if missing
      `prompts_dir`      -- resolved prompts directory (A.2.1 resolver)
      `config`           -- the loaded ReviewConfig
      `diff_text`        -- truncated diff text (from gitlib.get_diff)
      `changed_files`    -- list of ChangedFile (from gitlib.get_changed_files)
      `elevator_matches` -- precomputed list of ElevatorMatch
      `model`            -- the model id to call (post-override resolution)
      `prior_pass_inputs` -- additional YAML-text blocks to inject as
                             extras for NON-COLD passes that need prior
                             findings (Pass 3 / Pass 4). Keys are display
                             labels, values are YAML text. Cold passes
                             must pass None or {}.
      `forbidden_canaries` -- exact strings whose presence in the payload
                              triggers ColdContextViolation. Required for
                              cold passes (pass [] if no prior findings
                              exist); ignored for non-cold passes.

    Raises:
      `ColdContextViolation`  -- forbidden canary appeared in payload
      `PromptFileMissing`     -- prompt file not at prompts_dir/spec.prompt_filename
      `pydantic.ValidationError` -- tool output failed schema validation
    """
    if spec.requires_cold:
        if prior_pass_inputs:
            raise ValueError(
                f"pass {spec.pass_id} requires cold context; "
                f"prior_pass_inputs must be None or empty"
            )
        if forbidden_canaries is None:
            raise ValueError(
                f"pass {spec.pass_id} requires cold context; "
                f"forbidden_canaries must be supplied (use [] when no prior "
                f"findings exist)"
            )

    prompt_path = prompts_dir / spec.prompt_filename
    if not prompt_path.is_file():
        raise PromptFileMissing(
            f"prompt file for pass {spec.pass_id} not found at {prompt_path}"
        )
    try:
        prompt_text = prompt_path.read_text()
    except OSError as exc:
        # Permission denied, broken symlink, or other filesystem error.
        # Re-raise as PromptFileMissing so cli.py maps it to the same
        # exit-2 path as a truly missing file rather than dumping a raw
        # traceback on the adopter.
        raise PromptFileMissing(
            f"prompt file for pass {spec.pass_id} at {prompt_path} could not "
            f"be read: {exc}"
        ) from exc
    system_prompt = extract_system_prompt(prompt_text)
    config_excerpt = _build_config_excerpt(config, spec)

    extras: list[str] = [_build_changed_files_extra(changed_files)]
    if not spec.requires_cold and prior_pass_inputs:
        for label, content in prior_pass_inputs.items():
            extras.append(f"# {label}\n{content}")

    enable_cache = enable_prompt_cache and config.provider.prompt_cache.enabled
    diff_cache_mode = config.provider.prompt_cache.diff_cache

    system_blocks = build_system_blocks(
        system_prompt=system_prompt,
        config_excerpt=config_excerpt,
        enable_cache=enable_cache,
    )
    user_blocks = build_user_blocks(
        diff_text=diff_text,
        extras=extras,
        enable_cache=enable_cache,
        diff_cache_mode=diff_cache_mode,
    )
    tools = [
        build_tool_schema_block(
            name=spec.tool_name,
            description=spec.tool_description,
            input_schema=tool_input_schema(spec.output_model),
            enable_cache=enable_cache,
        )
    ]

    if spec.requires_cold:
        assert_cold_context(
            system_blocks=system_blocks,
            user_blocks=user_blocks,
            tools=tools,
            forbidden_canaries=forbidden_canaries or [],
        )

    logging.info(
        "pass %s (%s) -> model=%s tool=%s cold=%s canaries=%d",
        spec.pass_id,
        spec.pass_name,
        model,
        spec.tool_name,
        spec.requires_cold,
        len(forbidden_canaries or []) if spec.requires_cold else 0,
    )

    result = client.execute_tool_use(
        model=model,
        system_blocks=system_blocks,
        user_blocks=user_blocks,
        tools=tools,
        tool_choice_name=spec.tool_name,
        max_tokens=max_tokens,
    )

    validated: BaseModel = spec.output_model.model_validate(result.tool_input)

    # Severity-floor normalization is applied to findings-producing passes
    # IMMEDIATELY after model validation, with one exception: Pass 3 is the
    # defender step and may legitimately downgrade a finding below an
    # applicable elevator floor when it supplies a `steelman_reason`
    # rejecting the elevator application (see plan: Severity-Floor
    # Normalization > Pass 3 downgrade exception). A.2.4 ships the basic
    # normalization for Pass 1 / 2 / 2.5 only; A.2.7 wires the
    # steelman-aware re-normalization for Pass 3 as part of gate computation,
    # where it has full context to compare original vs LLM-emitted severity
    # and honor a defender's deliberate downgrade.
    if (
        spec.produces_findings
        and isinstance(validated, FindingsFile)
        and spec.pass_id != "3"
    ):
        validated = _normalize_findings_file(validated, elevator_matches)

    state_dir.mkdir(parents=True, exist_ok=True)
    output_path = state_dir / spec.output_filename
    atomic_write_yaml(output_path, validated.model_dump(by_alias=True))
    return output_path
