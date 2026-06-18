"""Shared constants for the ai_review package.

Defining these once and importing across modules avoids drift in the schema
vocabulary that downstream code depends on.
"""

from __future__ import annotations

import re
from pathlib import Path

# Pass identifiers (semantic IDs used in config keys and CLI --pass).
PASS_IDS = ("0", "1", "2", "2.5", "3", "4")

# Pass names emitted in Finding records (matches templates/universal-docs/finding-schema.md).
PASS_NAMES = (
    "best-practices",
    "adversarial",
    "adversarial-security",
    "defender",
)

# Depth tiers (ordered low to high).
DEPTH_LEVELS = ("quick", "standard", "thorough", "paranoid")
DEPTH_CHOICES = (*DEPTH_LEVELS, "auto")

# Severity / confidence / status enum vocabularies.
SEVERITY_LEVELS = ("critical", "high", "medium", "low")
CONFIDENCE_LEVELS = ("high", "medium", "low")
STATUS_VALUES = ("open", "accepted", "rejected", "superseded", "fixed")
STEELMAN_VERDICTS = ("pending", "confirmed", "downgraded", "rejected", "superseded")

# Gate modes and provider/cache validation sets.
GATE_MODES = ("full", "critical_only", "strict_medium_blocks", "advisory_only")
PROVIDERS = ("anthropic",)
STATIC_CACHE_TTLS = ("1h",)
DIFF_CACHE_MODES = ("default", "disabled")

# Rank maps (higher index = more severe / deeper).
SEVERITY_RANK = {name: i for i, name in enumerate(("low", "medium", "high", "critical"))}
DEPTH_RANK = {name: i for i, name in enumerate(DEPTH_LEVELS)}

# git diff --name-status leading-letter alphabet.
CHANGE_STATUSES = ("A", "M", "D", "R", "C", "T", "U")

# Diff truncation cap for A.2.
DIFF_TRUNCATION_CHARS = 100_000

# Finding ID regex (BP|ADV|SEC|DEF-NNN). Pass 4 writes synthesis/gate files,
# not findings, so there is intentionally no SYN prefix.
FINDING_ID_PATTERN = r"^(BP|ADV|SEC|DEF)-\d{3}$"
FINDING_ID_REGEX = re.compile(FINDING_ID_PATTERN)

# Default install paths and toolkit fallbacks (used by path resolution).
DEFAULT_CONFIG_RELATIVE = Path("docs/ai/config.yaml")
DEFAULT_PROMPTS_RELATIVE = Path("docs/ai/prompts")
DEFAULT_STATE_ROOT_RELATIVE = Path("docs/ai/state")
TOOLKIT_FALLBACK_CONFIG = Path("templates/universal-docs/config.yaml")
TOOLKIT_FALLBACK_PROMPTS = Path("templates/universal-docs/prompts")

# Exit codes per phase-a2-implementation-plan.md decision 10.
EXIT_OK = 0
EXIT_GATE_BLOCKED = 1
EXIT_SCRIPT_ERROR = 2
EXIT_INVARIANT_VIOLATION = 3
