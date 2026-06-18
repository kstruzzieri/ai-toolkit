"""Anthropic prompt-caching helpers.

Centralizes `cache_control` block construction so the rest of the script does
not scatter literal cache shapes through provider-specific code. Adopters get
predictable cache behavior: stable prefixes (system prompt, config excerpt,
per-pass prompt body, tool schema) at the 1-hour TTL; the per-PR diff appended
after with default-lifetime ephemeral cache or no cache, depending on config.

Anthropic accepts at most four explicit cache breakpoints per request. These
helpers keep the constructed call under that cap by combining stable inputs
before attaching cache_control. See `templates/universal-docs/config.yaml` ->
`provider.prompt_cache` for the adopter-facing knobs.
"""

from __future__ import annotations

from typing import Any, Literal

CacheTTL = Literal["1h", "default", "none"]


def cached_text_block(
    text: str,
    *,
    ttl: CacheTTL | None = None,
) -> dict[str, Any]:
    """Build an Anthropic text content block with an optional cache_control.

    `ttl=None` or `ttl="none"`: returns a plain text block (not cached). Use
        this for the per-request varying suffix (e.g. the diff) when prompt
        caching is disabled in config.
    `ttl="default"`: ephemeral cache with the SDK default lifetime. Use for
        per-PR-but-multi-pass blocks like the diff when prompt_cache is on
        and `diff_cache: default` is set in config.
    `ttl="1h"`: ephemeral cache with extended 1-hour lifetime. Use for stable
        prefixes that survive across PRs within an adopter's working session:
        system prompts, config excerpts, per-pass prompt bodies, tool schemas.

    Raises ValueError on unknown ttl values.
    """
    block: dict[str, Any] = {"type": "text", "text": text}
    if ttl is None or ttl == "none":
        return block
    if ttl == "default":
        block["cache_control"] = {"type": "ephemeral"}
        return block
    if ttl == "1h":
        block["cache_control"] = {"type": "ephemeral", "ttl": "1h"}
        return block
    raise ValueError(
        f"unsupported cache ttl {ttl!r}; expected one of: 'none', 'default', '1h'"
    )


def build_system_blocks(
    *,
    system_prompt: str,
    config_excerpt: str,
    enable_cache: bool,
) -> list[dict[str, Any]]:
    """Construct the `system` content blocks for a tool-use call.

    The system prompt and config excerpt are combined into one stable prefix
    block so the full request stays within Anthropic's explicit cache-breakpoint
    cap once user extras, the diff, and the tool schema are also cached.
    """
    ttl: CacheTTL | None = "1h" if enable_cache else None
    combined = f"{system_prompt}\n\n{config_excerpt}"
    return [cached_text_block(combined, ttl=ttl)]


def build_user_blocks(
    *,
    diff_text: str,
    extras: list[str],
    enable_cache: bool,
    diff_cache_mode: str,
) -> list[dict[str, Any]]:
    """Construct the user-message content blocks for a tool-use call.

    `extras` are additional stable-ish inputs (e.g. changed-files YAML, prior
    findings). They are combined into a single 1h block when caching is enabled
    so callers can pass several logical inputs without exceeding Anthropic's
    explicit cache-breakpoint cap. The diff is appended last so the stable
    prefix is identical across passes within a PR.

    `diff_cache_mode` controls the diff block specifically:
      - "default": cache the diff with the SDK default ephemeral lifetime
      - "disabled": do not cache the diff
    Other modes raise ValueError.
    """
    if not enable_cache:
        extras_ttl: CacheTTL | None = None
        diff_ttl: CacheTTL | None = None
    else:
        extras_ttl = "1h"
        if diff_cache_mode == "default":
            diff_ttl = "default"
        elif diff_cache_mode == "disabled":
            diff_ttl = None
        else:
            raise ValueError(
                f"unsupported diff_cache mode {diff_cache_mode!r}; "
                f"expected 'default' or 'disabled'"
            )
    blocks: list[dict[str, Any]] = []
    if extras:
        blocks.append(cached_text_block("\n\n".join(extras), ttl=extras_ttl))
    blocks.append(cached_text_block(diff_text, ttl=diff_ttl))
    return blocks


def build_tool_schema_block(
    *,
    name: str,
    description: str,
    input_schema: dict[str, Any],
    enable_cache: bool,
) -> dict[str, Any]:
    """Build a single tool definition for the Anthropic `tools` array.

    When prompt caching is enabled, attach a 1h ephemeral cache_control so the
    tool schema (which is stable across passes within a PR and adopter's
    working session) is served from cache on subsequent calls.
    """
    tool: dict[str, Any] = {
        "name": name,
        "description": description,
        "input_schema": input_schema,
    }
    if enable_cache:
        tool["cache_control"] = {"type": "ephemeral", "ttl": "1h"}
    return tool
