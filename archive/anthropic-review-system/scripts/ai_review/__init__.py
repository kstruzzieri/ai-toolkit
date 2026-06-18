"""ai_review — depth-aware multi-pass code review driver.

The package owns deterministic policy (elevator floors, depth dispatch, gate
computation); the LLM owns judgment and prose. Adopters install at
`.github/scripts/ai_review/` alongside `ai-review.py` (a thin compatibility
wrapper) and invoke either:

    python .github/scripts/ai-review.py --depth=auto
    python -m ai_review --depth=auto

The flat re-exports below preserve the pre-split call surface so test code and
future internal callers can keep using `ai_review.<name>` without learning the
module layout.
"""

from __future__ import annotations

# Cache helpers (Anthropic prompt caching)
from .cache import (
    build_system_blocks,
    build_tool_schema_block,
    build_user_blocks,
    cached_text_block,
)

# CLI
from .cli import build_parser, configure_logging, main, validate_cli_invariants

# Config models
from .config import (
    BranchModifier,
    ElevatorRule,
    ModelsConfig,
    PromptCacheConfig,
    ProviderConfig,
    ReviewConfig,
    load_config,
)

# Constants
from .constants import (
    CHANGE_STATUSES,
    CONFIDENCE_LEVELS,
    DEFAULT_CONFIG_RELATIVE,
    DEFAULT_PROMPTS_RELATIVE,
    DEFAULT_STATE_ROOT_RELATIVE,
    DEPTH_CHOICES,
    DEPTH_LEVELS,
    DEPTH_RANK,
    DIFF_CACHE_MODES,
    DIFF_TRUNCATION_CHARS,
    EXIT_GATE_BLOCKED,
    EXIT_INVARIANT_VIOLATION,
    EXIT_OK,
    EXIT_SCRIPT_ERROR,
    FINDING_ID_PATTERN,
    FINDING_ID_REGEX,
    GATE_MODES,
    PASS_IDS,
    PASS_NAMES,
    PROVIDERS,
    SEVERITY_LEVELS,
    SEVERITY_RANK,
    STATIC_CACHE_TTLS,
    STATUS_VALUES,
    STEELMAN_VERDICTS,
    TOOLKIT_FALLBACK_CONFIG,
    TOOLKIT_FALLBACK_PROMPTS,
)

# Cycle orchestration (Pass 0 triage, depth dispatch, full-cycle + single-pass)
from .cycle import (
    CycleInputs,
    DepthBelowFloor,
    ResolvedDepth,
    resolve_effective_depth,
    resolve_model_for_pass,
    run_cycle,
    run_single_pass,
)

# Findings
from .findings import Finding, FindingNormalization

# Gate (Pass 4 deterministic gate writer, synthesis composer, ready-for-PR)
from .gate import (
    FINDINGS_BP_FILENAME,
    FINDINGS_FINAL_FILENAME,
    GATE_FILENAME,
    READY_FOR_PR_FILENAME,
    SYNTHESIS_FILENAME,
    GateBlocker,
    GateCounts,
    GateFile,
    GateInvariantViolation,
    HotfixDebt,
    apply_steelman_aware_normalization,
    compute_gate,
    finalize_pass4_outputs,
    render_ready_for_pr_md,
    render_synthesis_md,
)

# Git plumbing
from .gitlib import (
    ChangedFile,
    GitRunner,
    _format_git_error,
    _parse_name_status,
    _run_git,
    get_changed_files,
    get_diff,
    hash_diff,
    normalize_base_ref,
    resolve_base_ref,
)

# Run manifest and per-pass provenance cache
from .manifest import (
    CACHE_DIRNAME,
    RUN_MANIFEST_FILENAME,
    CacheFlags,
    DiffMetadata,
    OverrideAudit,
    PassProvenance,
    RunManifest,
    RunManifestBuilder,
    TokenUsage,
    hash_json,
    hash_text,
    now_iso8601_utc,
    read_pass_provenance,
    read_run_manifest,
    should_skip_pass,
    write_pass_provenance,
    write_run_manifest,
)

# Pass execution and cold-context discipline
from .passes import (
    PASSES,
    ColdContextViolation,
    PassSpec,
    PriorPassOutputMissing,
    PromptFileMissing,
    assert_cold_context,
    collect_canaries,
    extract_system_prompt,
    load_prior_findings_file,
    run_pass,
)

# Path resolution
from .paths import (
    _resolve_with_fallback,
    resolve_config_path,
    resolve_prompts_dir,
    resolve_state_root,
    sanitize_branch,
)

# Policy
from .policy import (
    ElevatorMatch,
    applicable_floor_rule,
    apply_severity_floor,
    depth_rank,
    is_file_match,
    match_branch_modifier,
    match_elevators,
    minimum_depth_from_matches,
    severity_rank,
)

# Provider abstraction
from .provider import (
    AnthropicClient,
    DeferredProviderClient,
    LLMClient,
    ProviderCallError,
    RetryConfig,
    ToolUseResult,
    compute_backoff_delay,
    get_client,
)

# Tool-use I/O schemas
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

__all__ = [
    # Entry point
    "main",
    "build_parser",
    "configure_logging",
    "validate_cli_invariants",
    # Config
    "ReviewConfig",
    "ProviderConfig",
    "PromptCacheConfig",
    "ModelsConfig",
    "ElevatorRule",
    "BranchModifier",
    "load_config",
    # Findings
    "Finding",
    "FindingNormalization",
    # Git
    "ChangedFile",
    "GitRunner",
    "_format_git_error",
    "_parse_name_status",
    "_run_git",
    "get_diff",
    "get_changed_files",
    "hash_diff",
    "resolve_base_ref",
    "normalize_base_ref",
    # Path resolution
    "_resolve_with_fallback",
    "sanitize_branch",
    "resolve_config_path",
    "resolve_prompts_dir",
    "resolve_state_root",
    # Policy
    "ElevatorMatch",
    "is_file_match",
    "match_elevators",
    "depth_rank",
    "minimum_depth_from_matches",
    "severity_rank",
    "applicable_floor_rule",
    "apply_severity_floor",
    "match_branch_modifier",
    # Cache
    "cached_text_block",
    "build_system_blocks",
    "build_user_blocks",
    "build_tool_schema_block",
    # Tool-use schemas
    "Triage",
    "FindingsFile",
    "Pass1Findings",
    "Pass2Findings",
    "Pass25Findings",
    "Pass3Findings",
    "SynthesisDraft",
    "tool_input_schema",
    # Provider
    "LLMClient",
    "AnthropicClient",
    "DeferredProviderClient",
    "ToolUseResult",
    "ProviderCallError",
    "RetryConfig",
    "compute_backoff_delay",
    "get_client",
    # Pass execution
    "PASSES",
    "PassSpec",
    "run_pass",
    "extract_system_prompt",
    "collect_canaries",
    "assert_cold_context",
    "load_prior_findings_file",
    "ColdContextViolation",
    "PriorPassOutputMissing",
    "PromptFileMissing",
    # Manifest + provenance cache
    "CACHE_DIRNAME",
    "RUN_MANIFEST_FILENAME",
    "TokenUsage",
    "OverrideAudit",
    "CacheFlags",
    "DiffMetadata",
    "RunManifest",
    "PassProvenance",
    "RunManifestBuilder",
    "hash_text",
    "hash_json",
    "now_iso8601_utc",
    "should_skip_pass",
    "write_run_manifest",
    "read_run_manifest",
    "write_pass_provenance",
    "read_pass_provenance",
    # Cycle orchestration
    "CycleInputs",
    "DepthBelowFloor",
    "ResolvedDepth",
    "resolve_effective_depth",
    "resolve_model_for_pass",
    "run_cycle",
    "run_single_pass",
    # Gate
    "GATE_FILENAME",
    "SYNTHESIS_FILENAME",
    "READY_FOR_PR_FILENAME",
    "FINDINGS_FINAL_FILENAME",
    "FINDINGS_BP_FILENAME",
    "GateCounts",
    "GateBlocker",
    "HotfixDebt",
    "GateFile",
    "GateInvariantViolation",
    "apply_steelman_aware_normalization",
    "compute_gate",
    "render_synthesis_md",
    "render_ready_for_pr_md",
    "finalize_pass4_outputs",
    # Constants (most-used)
    "PASS_IDS",
    "PASS_NAMES",
    "CHANGE_STATUSES",
    "CONFIDENCE_LEVELS",
    "DEFAULT_CONFIG_RELATIVE",
    "DEFAULT_PROMPTS_RELATIVE",
    "DEFAULT_STATE_ROOT_RELATIVE",
    "DEPTH_CHOICES",
    "DEPTH_LEVELS",
    "DEPTH_RANK",
    "DIFF_CACHE_MODES",
    "SEVERITY_LEVELS",
    "SEVERITY_RANK",
    "GATE_MODES",
    "PROVIDERS",
    "STATIC_CACHE_TTLS",
    "STATUS_VALUES",
    "STEELMAN_VERDICTS",
    "TOOLKIT_FALLBACK_CONFIG",
    "TOOLKIT_FALLBACK_PROMPTS",
    "DIFF_TRUNCATION_CHARS",
    "FINDING_ID_PATTERN",
    "FINDING_ID_REGEX",
    "EXIT_OK",
    "EXIT_GATE_BLOCKED",
    "EXIT_SCRIPT_ERROR",
    "EXIT_INVARIANT_VIOLATION",
    "CHANGE_STATUSES",
    "CONFIDENCE_LEVELS",
    "DEFAULT_CONFIG_RELATIVE",
    "DEFAULT_PROMPTS_RELATIVE",
    "DEFAULT_STATE_ROOT_RELATIVE",
    "DEPTH_CHOICES",
    "DEPTH_RANK",
    "DIFF_CACHE_MODES",
    "GATE_MODES",
    "PROVIDERS",
    "SEVERITY_RANK",
    "STATIC_CACHE_TTLS",
    "STATUS_VALUES",
    "STEELMAN_VERDICTS",
    "TOOLKIT_FALLBACK_CONFIG",
    "TOOLKIT_FALLBACK_PROMPTS",
    # Test/support helpers intentionally kept reachable from the package root.
    "_format_git_error",
    "_parse_name_status",
    "_run_git",
    "_resolve_with_fallback",
]
