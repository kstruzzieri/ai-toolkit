"""Cycle orchestrator: Pass 0 triage, depth dispatch, full-cycle execution.

Ties together everything from A.2.1 - A.2.5. The cycle owns:

  - When to run Pass 0 (triage) and how to combine its recommendation
    with the deterministic elevator floor.
  - When to refuse an explicit depth that is below the floor (and how
    to honor --override-elevators with an audit block).
  - Walking the configured pass schedule for the effective depth.
  - Passing prior findings as advisory context to non-cold passes.
  - Collecting canaries from prior findings and passing them to cold
    passes so `run_pass`'s assert_cold_context catches any leak.
  - Per-pass skip-cache decisions (the provenance check from A.2.5).
  - Recording each pass into a RunManifestBuilder and writing run.yaml
    after every pass plus once more at cycle end.

Single-pass mode (`--pass=N`) shares the same per-pass machinery but
loads prior findings from disk rather than from in-memory accumulation,
because the user can invoke Pass 3 / Pass 4 in isolation after Pass 1 /
Pass 2 ran earlier.

Pass 4 in A.2.6 produces `synthesis-draft.yaml` only. The deterministic
`gate.yaml` writer and the gate-blocked exit code lands in A.2.7; A.2.6
always returns EXIT_OK on a successful cycle.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from .config import ReviewConfig
from .constants import DEPTH_LEVELS, EXIT_GATE_BLOCKED, EXIT_OK, PASS_IDS
from .gate import (
    FINDINGS_BP_FILENAME,
    FINDINGS_FINAL_FILENAME,
    finalize_pass4_outputs,
)
from .gitlib import ChangedFile
from .manifest import (
    CacheFlags,
    DiffMetadata,
    OverrideAudit,
    PassProvenance,
    RunManifestBuilder,
    TokenUsage,
    hash_json,
    hash_text,
    now_iso8601_utc,
    read_pass_provenance,
    should_skip_pass,
    write_pass_provenance,
    write_run_manifest,
)
from .passes import (
    PASSES,
    PassSpec,
    PromptFileMissing,
    collect_canaries,
    extract_system_prompt,
    run_pass,
)
from .policy import ElevatorMatch, depth_rank, minimum_depth_from_matches
from .provider import LLMClient, ToolUseResult
from .tool_schemas import FindingsFile, SynthesisDraft, Triage, tool_input_schema

# -----------------------------------------------------------------------------
# Exceptions
# -----------------------------------------------------------------------------


class DepthBelowFloor(Exception):
    """Explicit --depth was below the deterministic elevator floor and
    --override-elevators was not supplied.

    The cli maps this to EXIT_SCRIPT_ERROR (2). The message names both the
    requested and floor depths so the adopter can decide whether to bump
    the depth or pass --override-elevators.
    """

    def __init__(
        self, *, requested: str, floor: str, elevator_rule_ids: Sequence[str]
    ) -> None:
        self.requested = requested
        self.floor = floor
        self.elevator_rule_ids = list(elevator_rule_ids)
        super().__init__(
            f"--depth={requested} is below the elevator floor {floor!r} "
            f"(rules matched: {', '.join(self.elevator_rule_ids) or 'none'}). "
            f"Bump --depth to {floor} or pass --override-elevators to force "
            f"the lower depth with an audit-logged override."
        )


# -----------------------------------------------------------------------------
# Depth resolution
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ResolvedDepth:
    """Output of resolve_effective_depth.

    `effective` is the depth the cycle will actually execute. `override`
    is the audit block (active=False when no override fired).
    """

    effective: str
    floor: str | None
    pass_zero_recommendation: str | None
    override: OverrideAudit


def resolve_effective_depth(
    *,
    cli_depth: str,
    elevator_matches: Sequence[ElevatorMatch],
    override_elevators: bool,
    pass_zero_recommendation: str | None,
) -> ResolvedDepth:
    """Combine CLI flag + elevator floor + Pass 0 recommendation deterministically.

    Rules (in order):
      1. Compute floor from elevator matches (may be None when no rules fire).
      2. Compute "requested" depth:
           - explicit --depth=X -> X
           - --depth=auto -> Pass 0 recommendation (must be supplied)
      3. If explicit cli_depth < floor:
           - --override-elevators set -> effective = cli_depth, audit recorded
           - else -> raise DepthBelowFloor (cli exits 2)
      4. Otherwise effective = max(requested, floor) by depth rank.

    The `--override-elevators` flag is intentionally NOT honored for
    --depth=auto: Pass 0 is the LLM's recommendation and the floor is the
    ceiling-of-deepness on top of it. Overriding the floor only makes
    sense when the human explicitly typed --depth=quick on auth code.
    """
    if cli_depth not in (*DEPTH_LEVELS, "auto"):
        raise ValueError(
            f"unknown cli_depth {cli_depth!r}; "
            f"expected one of: {list(DEPTH_LEVELS)} or 'auto'"
        )

    floor = minimum_depth_from_matches(elevator_matches)
    matched_rule_ids = [m.rule.id for m in elevator_matches]

    if cli_depth == "auto":
        if pass_zero_recommendation is None:
            raise ValueError(
                "resolve_effective_depth(cli_depth='auto') requires "
                "pass_zero_recommendation to be supplied"
            )
        requested = pass_zero_recommendation
    else:
        requested = cli_depth

    # Explicit override path (only for non-auto)
    if cli_depth != "auto" and floor is not None and depth_rank(cli_depth) < depth_rank(floor):
        if not override_elevators:
            raise DepthBelowFloor(
                requested=cli_depth, floor=floor, elevator_rule_ids=matched_rule_ids
            )
        return ResolvedDepth(
            effective=cli_depth,
            floor=floor,
            pass_zero_recommendation=pass_zero_recommendation,
            override=OverrideAudit(
                active=True,
                forced_depth=cli_depth,
                elevator_matches=matched_rule_ids,
                audit_note=(
                    f"explicit --depth={cli_depth} below elevator floor {floor}; "
                    f"--override-elevators honored. matched: "
                    f"{', '.join(matched_rule_ids) or 'none'}"
                ),
            ),
        )

    # Default: pick the deeper of requested vs floor
    effective = requested if floor is None else max((requested, floor), key=depth_rank)

    return ResolvedDepth(
        effective=effective,
        floor=floor,
        pass_zero_recommendation=pass_zero_recommendation,
        override=OverrideAudit(),
    )


# -----------------------------------------------------------------------------
# Model resolution
# -----------------------------------------------------------------------------


# Env-var names per the plan's "Model Override Resolution" section.
_GLOBAL_MODEL_ENV = "AI_REVIEW_MODEL"
_PER_PASS_MODEL_ENV = {
    "0": "AI_REVIEW_MODEL_PASS_0",
    "1": "AI_REVIEW_MODEL_PASS_1",
    "2": "AI_REVIEW_MODEL_PASS_2",
    "2.5": "AI_REVIEW_MODEL_PASS_2_5",
    "3": "AI_REVIEW_MODEL_PASS_3",
    "4": "AI_REVIEW_MODEL_PASS_4",
}


def resolve_model_for_pass(
    pass_id: str,
    *,
    config: ReviewConfig,
    cli_model_global: str | None = None,
    cli_model_per_pass: str | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """Return the model ID to use for `pass_id` using the documented precedence.

    Order (first non-None wins):
      1. per-pass CLI flag      (--model-pass-1)
      2. per-pass env var       (AI_REVIEW_MODEL_PASS_1)
      3. global CLI flag        (--model)
      4. global env var         (AI_REVIEW_MODEL)
      5. config default         (config.models.pass_[pass_id] / config.models.default)

    Tests inject `env` explicitly so the resolver is fully pure; production
    code passes `os.environ`-shaped dict.
    """
    if pass_id not in PASS_IDS:
        raise ValueError(
            f"unknown pass_id {pass_id!r}; expected one of: {list(PASS_IDS)}"
        )
    env = env if env is not None else dict(os.environ)

    if cli_model_per_pass:
        return cli_model_per_pass
    per_pass_env_name = _PER_PASS_MODEL_ENV[pass_id]
    if env.get(per_pass_env_name):
        return env[per_pass_env_name]
    if cli_model_global:
        return cli_model_global
    if env.get(_GLOBAL_MODEL_ENV):
        return env[_GLOBAL_MODEL_ENV]
    per_pass_config = config.models.pass_.get(pass_id)
    if per_pass_config:
        return per_pass_config
    return config.models.default


# -----------------------------------------------------------------------------
# Token-recording LLM client wrapper
# -----------------------------------------------------------------------------


class _TokenRecordingClient:
    """Thin LLMClient wrapper that captures the last ToolUseResult.

    Lets the cycle aggregate per-pass token usage into the manifest
    without changing run_pass's return type (which would break ~20
    existing tests that assert on `path = run_pass(...)`).
    """

    def __init__(self, inner: LLMClient) -> None:
        self._inner = inner
        self.last_result: ToolUseResult | None = None

    def execute_tool_use(
        self,
        *,
        model: str,
        system_blocks: list[dict[str, Any]],
        user_blocks: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_choice_name: str,
        max_tokens: int = 4096,
    ) -> ToolUseResult:
        result = self._inner.execute_tool_use(
            model=model,
            system_blocks=system_blocks,
            user_blocks=user_blocks,
            tools=tools,
            tool_choice_name=tool_choice_name,
            max_tokens=max_tokens,
        )
        self.last_result = result
        return result


def _token_usage_from_result(result: ToolUseResult | None) -> TokenUsage | None:
    if result is None:
        return None
    return TokenUsage(
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cache_creation_input_tokens=result.cache_creation_input_tokens,
        cache_read_input_tokens=result.cache_read_input_tokens,
    )


# -----------------------------------------------------------------------------
# Per-pass execution with skip-cache and manifest recording
# -----------------------------------------------------------------------------


def _load_prompt_for_provenance(prompts_dir: Path, spec: PassSpec) -> str:
    """Return the post-strip prompt text used for hashing.

    Hashing the post-strip text (rather than the raw file) keeps the
    cache key consistent across Live-context-block edits that do not
    change what the LLM actually sees.
    """
    prompt_path = prompts_dir / spec.prompt_filename
    if not prompt_path.is_file():
        raise PromptFileMissing(
            f"prompt file for pass {spec.pass_id} not found at {prompt_path}"
        )
    try:
        prompt_text = prompt_path.read_text()
    except OSError as exc:
        raise PromptFileMissing(
            f"prompt file for pass {spec.pass_id} at {prompt_path} could not "
            f"be read: {exc}"
        ) from exc
    return extract_system_prompt(prompt_text)


def _build_prior_inputs(
    spec: PassSpec,
    in_memory_prior_findings: dict[str, FindingsFile],
) -> tuple[dict[str, str] | None, list[str] | None, dict[str, str]]:
    """Construct prior-input extras, forbidden canaries, and input-file hashes.

    Returns (prior_pass_inputs, forbidden_canaries, input_file_hashes).

    Cold passes (2, 2.5): prior_pass_inputs=None; canaries are collected
    from EVERY in-memory prior finding so assert_cold_context catches a
    leak regardless of which upstream pass emitted the leaked string.
    The input_file_hashes still reflects all in-memory priors so the skip
    cache invalidates when any upstream pass's content changes.

    Non-cold passes (3, 4): prior_pass_inputs is filtered down to the
    files this pass actually consumes (see PASS_CONSUMES_FILENAMES).
    Pass 4 prefers findings-final.yaml because Pass 3 is the authoritative
    reconciliation; when standard depth skips Pass 3, Pass 4 falls back to
    findings-bp.yaml so synthesis and skip-cache provenance still reflect the
    finding set that the deterministic gate will use.
    """
    input_file_hashes: dict[str, str] = {}
    if spec.requires_cold:
        forbidden_canaries: list[str] = []
        for fname, findings_file in in_memory_prior_findings.items():
            yaml_text = yaml.safe_dump(
                findings_file.model_dump(by_alias=True), sort_keys=False
            )
            input_file_hashes[fname] = hash_text(yaml_text)
            forbidden_canaries.extend(collect_canaries(findings_file.findings))
        return None, forbidden_canaries, input_file_hashes

    allowed = _select_consumed_filenames(
        spec.pass_id, tuple(in_memory_prior_findings)
    )
    prior_pass_inputs: dict[str, str] = {}
    for fname in allowed:
        findings_file = in_memory_prior_findings[fname]
        yaml_text = yaml.safe_dump(
            findings_file.model_dump(by_alias=True), sort_keys=False
        )
        prior_pass_inputs[f"prior findings: {fname}"] = yaml_text
        input_file_hashes[fname] = hash_text(yaml_text)
    return prior_pass_inputs, None, input_file_hashes


def _execute_pass_with_cache(
    *,
    spec: PassSpec,
    client: LLMClient,
    config: ReviewConfig,
    state_dir: Path,
    prompts_dir: Path,
    diff_text: str,
    changed_files: Sequence[ChangedFile],
    elevator_matches: Sequence[ElevatorMatch],
    in_memory_prior_findings: dict[str, FindingsFile],
    model: str,
    config_hash: str,
    enable_prompt_cache: bool,
    enable_diff_cache: bool,
    builder: RunManifestBuilder,
) -> BaseModel:
    """Execute one pass with skip-cache and manifest recording.

    Returns the validated tool output (Triage / Pass*Findings /
    SynthesisDraft). Side effects:
      - Writes the output YAML file to state_dir / spec.output_filename.
      - Writes per-pass provenance to state_dir / .cache / pass-<id>.yaml.
      - Records the pass in `builder`.
      - Writes run.yaml atomically (incremental audit trail).
      - Mutates `in_memory_prior_findings` to include this pass's output
        if it is a FindingsFile (downstream passes need it).
    """
    prior_pass_inputs, forbidden_canaries, input_file_hashes = _build_prior_inputs(
        spec, in_memory_prior_findings
    )

    stripped_prompt = _load_prompt_for_provenance(prompts_dir, spec)

    candidate = PassProvenance(
        pass_id=spec.pass_id,
        diff_hash=hash_text(diff_text),
        prompt_hash=hash_text(stripped_prompt),
        config_hash=config_hash,
        model=model,
        tool_schema_hash=hash_json(tool_input_schema(spec.output_model)),
        input_file_hashes=input_file_hashes,
        output_filename=spec.output_filename,
        generated_at=now_iso8601_utc(),
    )
    output_path = state_dir / spec.output_filename

    if enable_diff_cache:
        previous = read_pass_provenance(state_dir, spec.pass_id)
        if should_skip_pass(
            previous=previous, candidate=candidate, output_path=output_path
        ):
            loaded = _reload_output(spec, output_path)
            if spec.pass_id == "3" and isinstance(loaded, FindingsFile):
                _validate_pass3_coverage(loaded, in_memory_prior_findings)
            if isinstance(loaded, FindingsFile):
                in_memory_prior_findings[spec.output_filename] = loaded
            # Use the previous provenance for the recorded prompt_hash: it
            # is what produced the on-disk output. (candidate would also
            # match by definition, but recording the actual prior hash
            # makes the manifest reflect what really ran.)
            builder.record_pass(
                pass_id=spec.pass_id,
                provenance=previous,  # type: ignore[arg-type]
                model=model,
                skipped=True,
            )
            write_run_manifest(state_dir, builder.build())
            logging.info(
                "pass %s: skip-cache HIT — output preserved, LLM not called",
                spec.pass_id,
            )
            return loaded

    recorder = _TokenRecordingClient(client)
    run_pass(
        client=recorder,
        spec=spec,
        state_dir=state_dir,
        prompts_dir=prompts_dir,
        config=config,
        diff_text=diff_text,
        changed_files=changed_files,
        elevator_matches=elevator_matches,
        model=model,
        prior_pass_inputs=prior_pass_inputs,
        forbidden_canaries=forbidden_canaries,
        enable_prompt_cache=enable_prompt_cache,
    )

    loaded = _reload_output(spec, output_path)
    if spec.pass_id == "3" and isinstance(loaded, FindingsFile):
        _validate_pass3_coverage(loaded, in_memory_prior_findings)
    if isinstance(loaded, FindingsFile):
        in_memory_prior_findings[spec.output_filename] = loaded

    write_pass_provenance(state_dir, candidate)
    builder.record_pass(
        pass_id=spec.pass_id,
        provenance=candidate,
        model=model,
        skipped=False,
        token_usage=_token_usage_from_result(recorder.last_result),
    )
    write_run_manifest(state_dir, builder.build())
    return loaded


def _reload_output(spec: PassSpec, output_path: Path) -> BaseModel:
    """Re-read and re-validate a pass's output through its declared model.

    The re-read deliberately re-validates via the same Pydantic model
    `run_pass` used on write, so an on-disk corruption (or a future
    schema-version bump that skipped a migration) surfaces as a
    ValidationError here rather than as a downstream KeyError.
    """
    with output_path.open() as fh:
        data = yaml.safe_load(fh) or {}
    return spec.output_model.model_validate(data)


def _validate_pass3_coverage(
    pass3_output: FindingsFile,
    in_memory_prior_findings: dict[str, FindingsFile],
) -> None:
    """Fail if Pass 3 drops any prior finding instead of resolving it.

    The defender pass is allowed to add DEF-* findings, downgrade, reject,
    or supersede inputs, but every finding from Pass 1 / 2 / 2.5 must still
    appear in `findings-final.yaml` so the deterministic gate can see its
    resolved disposition. Superseded findings must also point at an ID that
    exists in the final file.
    """
    prior_ids: dict[str, str] = {}
    for filename in PASS_CONSUMES_FILENAMES["3"]:
        prior_file = in_memory_prior_findings.get(filename)
        if prior_file is None:
            continue
        for finding in prior_file.findings:
            prior_ids[finding.id] = filename

    if not prior_ids:
        return

    final_ids: dict[str, str] = {}
    duplicates: list[str] = []
    for finding in pass3_output.findings:
        if finding.id in final_ids:
            duplicates.append(finding.id)
        final_ids[finding.id] = finding.id

    if duplicates:
        unique = ", ".join(sorted(set(duplicates)))
        raise ValueError(f"Pass 3 output contains duplicate finding IDs: {unique}")

    missing = sorted(set(prior_ids) - set(final_ids))
    if missing:
        detail = ", ".join(f"{fid} ({prior_ids[fid]})" for fid in missing)
        raise ValueError(
            "Pass 3 output omitted prior findings that must be resolved: "
            f"{detail}"
        )

    bad_superseded_targets = [
        f"{finding.id}->{finding.superseded_by}"
        for finding in pass3_output.findings
        if finding.steelman_verdict == "superseded"
        and finding.superseded_by not in final_ids
    ]
    if bad_superseded_targets:
        detail = ", ".join(sorted(bad_superseded_targets))
        raise ValueError(
            "Pass 3 output has superseded findings whose targets are absent "
            f"from findings-final.yaml: {detail}"
        )


# -----------------------------------------------------------------------------
# Public entry points: run_cycle and run_single_pass
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class CycleInputs:
    """Bundle of inputs that don't change across passes in a cycle.

    Grouped into a dataclass so run_cycle / run_single_pass / tests can
    pass them once rather than threading ~10 kwargs through every call.

    Two branch fields:
      - `branch`: sanitized form used for filesystem paths and the run
        manifest. Slashes become dashes (`feature/x` -> `feature-x`).
      - `raw_branch`: original branch name preserved through sanitization.
        Used for `match_branch_modifier` (config patterns are slash-bearing
        like `feature/*` and would never match the sanitized form) and for
        the `branch` field in `gate.yaml` (adopters need the raw name to
        correlate with GitHub). Defaults to `branch` so tests that don't
        care about modifier matching can omit it.
    """

    client: LLMClient
    config: ReviewConfig
    state_dir: Path
    prompts_dir: Path
    diff_text: str
    diff_metadata: DiffMetadata
    changed_files: Sequence[ChangedFile]
    elevator_matches: Sequence[ElevatorMatch]
    branch: str
    base_ref: str
    merge_base: str
    head_sha: str
    config_hash: str
    enable_prompt_cache: bool = True
    enable_diff_cache: bool = True
    cli_model_global: str | None = None
    cli_model_per_pass: dict[str, str | None] | None = None
    env: dict[str, str] | None = None
    raw_branch: str | None = None

    @property
    def branch_for_modifier(self) -> str:
        """Branch name to feed into `match_branch_modifier` and to record
        in `gate.yaml`. Prefers raw_branch when supplied so config patterns
        like `feature/*` can match; falls back to `branch` for backward
        compat with callers that haven't been updated yet.
        """
        return self.raw_branch if self.raw_branch is not None else self.branch


def _resolve_model(
    pass_id: str, inputs: CycleInputs
) -> str:
    per_pass = (inputs.cli_model_per_pass or {}).get(pass_id)
    return resolve_model_for_pass(
        pass_id,
        config=inputs.config,
        cli_model_global=inputs.cli_model_global,
        cli_model_per_pass=per_pass,
        env=inputs.env,
    )


def _finalize_pass4_if_scheduled(
    *,
    schedule: Sequence[str],
    pass4_result: BaseModel | None,
    inputs: CycleInputs,
    override: OverrideAudit,
) -> int:
    """Run the deterministic gate writer when Pass 4 was on the schedule.

    Returns the exit code (EXIT_GATE_BLOCKED when status is blocked,
    otherwise EXIT_OK). A schedule without Pass 4 (quick depth) returns
    EXIT_OK without computing a gate — there is no synthesis to gate on.

    Contract: when "4" is in the schedule, the caller MUST have captured
    Pass 4's tool output into `pass4_result`. A `None` here indicates a
    programming error in the orchestrator (a code path that scheduled
    Pass 4 but did not wire its result), which we surface as a
    `RuntimeError` rather than silently substituting an empty draft —
    the user spec is explicit that critical absences must be raised, not
    swallowed.
    """
    if "4" not in schedule:
        return EXIT_OK
    if not isinstance(pass4_result, SynthesisDraft):
        raise RuntimeError(
            f"Pass 4 was on the schedule but pass4_result is "
            f"{type(pass4_result).__name__}; expected SynthesisDraft. "
            f"This is a programming error in the cycle orchestrator."
        )
    gate = finalize_pass4_outputs(
        state_dir=inputs.state_dir,
        config=inputs.config,
        branch=inputs.branch_for_modifier,
        base_ref=inputs.base_ref,
        elevator_matches=inputs.elevator_matches,
        override=override,
        draft=pass4_result,
    )
    return EXIT_GATE_BLOCKED if gate.status == "blocked" else EXIT_OK


def run_cycle(
    inputs: CycleInputs,
    *,
    cli_depth: str,
    override_elevators: bool,
) -> int:
    """Execute the full cycle and return an exit code.

    Algorithm:
      1. Pre-determine override audit (only fires for explicit cli_depth
         below floor without --override-elevators -> DepthBelowFloor).
      2. Construct the manifest builder with the override audit baked in.
      3. If cli_depth == 'auto', run Pass 0 first.
      4. Resolve effective depth (Pass 0 recommendation + floor + override).
      5. Walk config.depths[effective_depth] and execute each pass via
         _execute_pass_with_cache.
      6. Write the final run.yaml.
      7. When Pass 4 ran, invoke the deterministic gate writer and
         translate `gate.status` into the cycle's exit code
         (EXIT_GATE_BLOCKED vs EXIT_OK).

    Raises DepthBelowFloor (caller maps to EXIT_SCRIPT_ERROR),
    PromptFileMissing / PriorPassOutputMissing on misconfiguration, and
    GateInvariantViolation (caller maps to EXIT_INVARIANT_VIOLATION)
    when Pass 4 finalize reports success but a required output is
    missing on disk.
    """
    # 1 + 2. Eager override determination (so the manifest carries the
    # right audit block even if a later pass fails mid-cycle).
    matched_rule_ids = [m.rule.id for m in inputs.elevator_matches]
    floor = minimum_depth_from_matches(inputs.elevator_matches)
    override = OverrideAudit()
    if (
        cli_depth != "auto"
        and floor is not None
        and depth_rank(cli_depth) < depth_rank(floor)
    ):
        if not override_elevators:
            raise DepthBelowFloor(
                requested=cli_depth, floor=floor, elevator_rule_ids=matched_rule_ids
            )
        override = OverrideAudit(
            active=True,
            forced_depth=cli_depth,
            elevator_matches=matched_rule_ids,
            audit_note=(
                f"explicit --depth={cli_depth} below elevator floor {floor}; "
                f"--override-elevators honored. matched: "
                f"{', '.join(matched_rule_ids) or 'none'}"
            ),
        )

    builder = RunManifestBuilder(
        branch=inputs.branch,
        base_ref=inputs.base_ref,
        merge_base=inputs.merge_base,
        head_sha=inputs.head_sha,
        diff_metadata=inputs.diff_metadata,
        changed_files=list(inputs.changed_files),
        config_hash=inputs.config_hash,
        cache=CacheFlags(
            prompt_cache_enabled=inputs.enable_prompt_cache,
            diff_cache_enabled=inputs.enable_diff_cache,
        ),
        override=override,
    )

    in_memory_prior_findings: dict[str, FindingsFile] = {}

    # 3. Pass 0 (only for auto).
    pass_zero_recommendation: str | None = None
    if cli_depth == "auto":
        spec0 = PASSES["0"]
        triage_out = _execute_pass_with_cache(
            spec=spec0,
            client=inputs.client,
            config=inputs.config,
            state_dir=inputs.state_dir,
            prompts_dir=inputs.prompts_dir,
            diff_text=inputs.diff_text,
            changed_files=inputs.changed_files,
            elevator_matches=inputs.elevator_matches,
            in_memory_prior_findings=in_memory_prior_findings,
            model=_resolve_model("0", inputs),
            config_hash=inputs.config_hash,
            enable_prompt_cache=inputs.enable_prompt_cache,
            enable_diff_cache=inputs.enable_diff_cache,
            builder=builder,
        )
        assert isinstance(triage_out, Triage)
        pass_zero_recommendation = triage_out.recommended_depth

    # 4. Effective depth.
    resolved = resolve_effective_depth(
        cli_depth=cli_depth,
        elevator_matches=inputs.elevator_matches,
        override_elevators=override_elevators,
        pass_zero_recommendation=pass_zero_recommendation,
    )
    logging.info(
        "depth resolved: cli=%s pass0=%s floor=%s effective=%s override=%s",
        cli_depth,
        pass_zero_recommendation,
        resolved.floor,
        resolved.effective,
        resolved.override.active,
    )

    # 5. Schedule.
    if resolved.effective not in inputs.config.depths:
        raise ValueError(
            f"effective depth {resolved.effective!r} not present in "
            f"config.depths; available: {list(inputs.config.depths)}"
        )
    schedule = inputs.config.depths[resolved.effective]
    pass4_result: BaseModel | None = None
    for pass_id in schedule:
        if pass_id not in PASSES:
            raise ValueError(
                f"config.depths[{resolved.effective!r}] references unknown "
                f"pass_id {pass_id!r}; valid: {list(PASSES)}"
            )
        spec = PASSES[pass_id]
        result = _execute_pass_with_cache(
            spec=spec,
            client=inputs.client,
            config=inputs.config,
            state_dir=inputs.state_dir,
            prompts_dir=inputs.prompts_dir,
            diff_text=inputs.diff_text,
            changed_files=inputs.changed_files,
            elevator_matches=inputs.elevator_matches,
            in_memory_prior_findings=in_memory_prior_findings,
            model=_resolve_model(pass_id, inputs),
            config_hash=inputs.config_hash,
            enable_prompt_cache=inputs.enable_prompt_cache,
            enable_diff_cache=inputs.enable_diff_cache,
            builder=builder,
        )
        if pass_id == "4":
            pass4_result = result

    # 6. Final write (no-op if last pass already wrote it, but cheap insurance).
    write_run_manifest(inputs.state_dir, builder.build())

    # 7. Deterministic gate when Pass 4 ran.
    return _finalize_pass4_if_scheduled(
        schedule=schedule,
        pass4_result=pass4_result,
        inputs=inputs,
        override=override,
    )


# Per-pass declared consumes: which prior-pass output files this pass
# uses as input.
#
# Two uses:
#   - In cycle mode, _build_prior_inputs filters in_memory_prior_findings
#     to this set before constructing prior_pass_inputs for non-cold passes.
#   - In single-pass mode, run_single_pass loads these files from disk
#     into in_memory_prior_findings so the pass can run in isolation.
#
# Same table for both modes so the skip-cache key (input_file_hashes) is
# symmetric across invocation paths. Pass 4 declares both possible inputs, and
# _select_consumed_filenames applies the final-over-BP fallback rule.
#
# Cold passes (2, 2.5) deliberately have an empty entry: they do not
# consume prior findings as input, but they DO receive canaries from
# every in-memory prior finding (handled in _build_prior_inputs's cold
# branch, which ignores this table).
PASS_CONSUMES_FILENAMES: dict[str, tuple[str, ...]] = {
    "0": (),
    "1": (),
    "2": (),
    "2.5": (),
    "3": (FINDINGS_BP_FILENAME, "findings-adv.yaml", "findings-adv-security.yaml"),
    "4": (FINDINGS_FINAL_FILENAME, FINDINGS_BP_FILENAME),
}


def _select_consumed_filenames(
    pass_id: str,
    available_filenames: Sequence[str],
) -> tuple[str, ...]:
    """Return the prior findings files this invocation should consume.

    Pass 4 has a conditional contract:
      - prefer findings-final.yaml when Pass 3 ran,
      - otherwise use findings-bp.yaml for standard depth.

    This keeps Pass 4 from seeing raw Pass 1/2 findings when a reconciled
    final file exists, while still making standard-depth synthesis and cache
    provenance reflect the BP fallback that gate.py will evaluate.
    """
    declared = PASS_CONSUMES_FILENAMES.get(pass_id, ())
    available = set(available_filenames)
    if pass_id == "4":
        if FINDINGS_FINAL_FILENAME in available:
            return (FINDINGS_FINAL_FILENAME,)
        if FINDINGS_BP_FILENAME in available:
            return (FINDINGS_BP_FILENAME,)
        return ()
    return tuple(fname for fname in declared if fname in available)


def run_single_pass(
    inputs: CycleInputs,
    *,
    pass_id: str,
) -> int:
    """Execute exactly one pass (`--pass=N`) and return an exit code.

    Loads any prior findings files from disk on a best-effort basis so
    Pass 3 / Pass 4 can be re-run independently after the cycle laid
    down findings-bp.yaml / findings-adv.yaml / findings-final.yaml.
    Missing prior files are NOT errors here — single-pass mode is a
    targeted re-run, and the LLM tolerates a smaller input set.

    Does NOT run depth resolution; --pass takes precedence over --depth
    per the CLI contract (depth is accepted only for audit metadata).
    """
    if pass_id not in PASSES:
        raise ValueError(
            f"unknown pass_id {pass_id!r}; valid: {list(PASSES)}"
        )
    spec = PASSES[pass_id]

    builder = RunManifestBuilder(
        branch=inputs.branch,
        base_ref=inputs.base_ref,
        merge_base=inputs.merge_base,
        head_sha=inputs.head_sha,
        diff_metadata=inputs.diff_metadata,
        changed_files=list(inputs.changed_files),
        config_hash=inputs.config_hash,
        cache=CacheFlags(
            prompt_cache_enabled=inputs.enable_prompt_cache,
            diff_cache_enabled=inputs.enable_diff_cache,
        ),
        override=OverrideAudit(),
    )

    candidate_prior_names = PASS_CONSUMES_FILENAMES.get(pass_id, ())
    available_prior_names = [
        fname for fname in candidate_prior_names
        if (inputs.state_dir / fname).is_file()
    ]
    in_memory_prior_findings: dict[str, FindingsFile] = {}
    for fname in _select_consumed_filenames(pass_id, available_prior_names):
        prior_path = inputs.state_dir / fname
        with prior_path.open() as fh:
            data = yaml.safe_load(fh) or {}
        in_memory_prior_findings[fname] = FindingsFile.model_validate(data)

    result = _execute_pass_with_cache(
        spec=spec,
        client=inputs.client,
        config=inputs.config,
        state_dir=inputs.state_dir,
        prompts_dir=inputs.prompts_dir,
        diff_text=inputs.diff_text,
        changed_files=inputs.changed_files,
        elevator_matches=inputs.elevator_matches,
        in_memory_prior_findings=in_memory_prior_findings,
        model=_resolve_model(pass_id, inputs),
        config_hash=inputs.config_hash,
        enable_prompt_cache=inputs.enable_prompt_cache,
        enable_diff_cache=inputs.enable_diff_cache,
        builder=builder,
    )

    write_run_manifest(inputs.state_dir, builder.build())

    # Pass 4 in isolation: also finalize the gate so adopters can re-run
    # `--pass=4` after editing findings-final.yaml and get a fresh
    # gate.yaml + synthesis.md + exit code. Override audit is empty here
    # because single-pass mode does not consult --override-elevators.
    if pass_id == "4":
        return _finalize_pass4_if_scheduled(
            schedule=("4",),
            pass4_result=result,
            inputs=inputs,
            override=OverrideAudit(),
        )

    return EXIT_OK


__all__ = [
    # Exceptions
    "DepthBelowFloor",
    # Pure resolvers
    "ResolvedDepth",
    "resolve_effective_depth",
    "resolve_model_for_pass",
    # Per-pass consumes table (public for test / introspection use)
    "PASS_CONSUMES_FILENAMES",
    # Inputs bundle
    "CycleInputs",
    # Entry points
    "run_cycle",
    "run_single_pass",
]
