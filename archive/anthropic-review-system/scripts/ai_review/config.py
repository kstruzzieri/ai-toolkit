"""Pydantic config models and YAML loader for `docs/ai/config.yaml`.

This module is the schema-validation boundary for adopter-controlled policy:
elevators, depth tiers, branch modifiers, model defaults, provider/cache
settings. Validators here are the only place that translates YAML strings into
enforced enum vocabulary; downstream code can assume values are well-formed.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .constants import (
    DEPTH_LEVELS,
    DIFF_CACHE_MODES,
    GATE_MODES,
    PASS_IDS,
    PROVIDERS,
    SEVERITY_LEVELS,
    STATIC_CACHE_TTLS,
)


class PromptCacheConfig(BaseModel):
    enabled: bool = True
    static_ttl: str = "1h"
    diff_cache: str = "default"

    @field_validator("static_ttl")
    @classmethod
    def _static_ttl_known(cls, value: str) -> str:
        if value not in STATIC_CACHE_TTLS:
            raise ValueError(
                f"prompt_cache.static_ttl must be one of {list(STATIC_CACHE_TTLS)}; got {value!r}"
            )
        return value

    @field_validator("diff_cache")
    @classmethod
    def _diff_cache_known(cls, value: str) -> str:
        if value not in DIFF_CACHE_MODES:
            raise ValueError(
                f"prompt_cache.diff_cache must be one of {list(DIFF_CACHE_MODES)}; got {value!r}"
            )
        return value


class ProviderConfig(BaseModel):
    default: str = "anthropic"
    prompt_cache: PromptCacheConfig = Field(default_factory=PromptCacheConfig)

    @field_validator("default")
    @classmethod
    def _provider_known(cls, value: str) -> str:
        if value not in PROVIDERS:
            raise ValueError(
                f"provider.default must be one of {list(PROVIDERS)}; got {value!r}"
            )
        return value


class ModelsConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    default: str
    pass_: dict[str, str] = Field(..., alias="pass")

    @field_validator("pass_")
    @classmethod
    def _pass_keys_known(cls, value: dict[str, str]) -> dict[str, str]:
        unknown = sorted(set(value) - set(PASS_IDS))
        if unknown:
            raise ValueError(
                f"models.pass contains unknown pass ids: {unknown}; "
                f"allowed: {list(PASS_IDS)}"
            )
        return value


class ElevatorRule(BaseModel):
    id: str
    paths: list[str]
    minimum_depth: str
    severity_floor: str

    @field_validator("paths")
    @classmethod
    def _paths_well_formed(cls, paths: list[str]) -> list[str]:
        """Catch the silent-under-coverage failure mode where an adopter writes
        a directory rule without the trailing slash.

        Heuristic: if a path contains `/`, has no glob metachars, and the final
        segment has no file extension, treat it as directory-shaped and demand
        the trailing slash. The adopter gets a loud config error at startup
        instead of silently zero-matching their security-critical directory.
        """
        for path in paths:
            if not path:
                raise ValueError("elevator paths must be non-empty")
            has_glob = any(ch in path for ch in "*?[")
            if has_glob or path.endswith("/"):
                continue
            if "/" not in path:
                # Top-level filename like go.mod, package.json — exact match is fine.
                continue
            last_segment = path.rsplit("/", 1)[-1]
            if "." in last_segment:
                # Looks like a file path (has an extension); exact match is intended.
                continue
            raise ValueError(
                f"elevator path {path!r} looks like a directory but is missing a "
                f"trailing '/'. Use {path + '/'!r} to match by directory prefix, "
                f"add a file extension to match a specific file exactly, or use "
                f"a glob like {path + '/*'!r} for explicit wildcard matching."
            )
        return paths

    @field_validator("minimum_depth")
    @classmethod
    def _depth_known(cls, value: str) -> str:
        if value not in DEPTH_LEVELS:
            raise ValueError(
                f"elevator minimum_depth must be one of {list(DEPTH_LEVELS)}; got {value!r}"
            )
        return value

    @field_validator("severity_floor")
    @classmethod
    def _severity_known(cls, value: str) -> str:
        if value not in SEVERITY_LEVELS:
            raise ValueError(
                f"elevator severity_floor must be one of {list(SEVERITY_LEVELS)}; got {value!r}"
            )
        return value


class BranchModifier(BaseModel):
    gate: str
    require_hotfix_debt: bool = False

    @field_validator("gate")
    @classmethod
    def _gate_known(cls, value: str) -> str:
        if value not in GATE_MODES:
            raise ValueError(
                f"branch_modifier gate must be one of {list(GATE_MODES)}; got {value!r}"
            )
        return value


class ReviewConfig(BaseModel):
    schema_version: int
    provider: ProviderConfig
    models: ModelsConfig
    depths: dict[str, list[str]]
    elevators: list[ElevatorRule] = Field(default_factory=list)
    branch_modifiers: dict[str, BranchModifier] = Field(default_factory=dict)

    @field_validator("schema_version")
    @classmethod
    def _version_supported(cls, value: int) -> int:
        if value != 1:
            raise ValueError(
                f"Unsupported config schema_version: {value}; this script accepts only 1."
            )
        return value

    @field_validator("depths")
    @classmethod
    def _depth_keys_and_passes(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        unknown_depths = sorted(set(value) - set(DEPTH_LEVELS))
        if unknown_depths:
            raise ValueError(
                f"depths contains unknown depth keys: {unknown_depths}; "
                f"allowed: {list(DEPTH_LEVELS)}"
            )
        for depth_name, pass_list in value.items():
            unknown_passes = sorted(set(pass_list) - set(PASS_IDS))
            if unknown_passes:
                raise ValueError(
                    f"depths.{depth_name} contains unknown pass ids: {unknown_passes}"
                )
        return value


def load_config(path: Path) -> ReviewConfig:
    """Load and validate a review config YAML file."""
    with path.open() as fh:
        data = yaml.safe_load(fh) or {}
    return ReviewConfig.model_validate(data)
