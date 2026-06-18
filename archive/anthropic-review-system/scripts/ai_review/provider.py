"""LLM provider abstraction for tool-use calls with prompt caching and retry.

`LLMClient` is the runtime-checkable Protocol every provider implements.
`AnthropicClient` is the only fully implemented provider in A.2; OpenAI and
Gemini return a `DeferredProviderClient` that raises a helpful
NotImplementedError. Multi-provider re-enable lands post-B8 verification.

Retry strategy: explicit, with logging. SDK-internal retries are disabled so
the retry count and `max_total_seconds` budget below are the actual behavior
seen by CI.
"""

from __future__ import annotations

import logging
import os
import random
import time
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

# -----------------------------------------------------------------------------
# Result shape
# -----------------------------------------------------------------------------


class ToolUseResult(BaseModel):
    """Normalized response from a tool-use LLM call.

    `tool_input` is the raw dict the LLM populated; the caller validates it
    via the appropriate Pydantic model (Triage, Pass1Findings, etc.).
    """

    tool_input: dict[str, Any]
    model: str
    stop_reason: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    latency_ms: int = 0


class ProviderCallError(RuntimeError):
    """A provider call failed after retry/error normalization."""

    def __init__(self, message: str, *, provider: str = "anthropic") -> None:
        self.provider = provider
        super().__init__(message)


# -----------------------------------------------------------------------------
# Protocol
# -----------------------------------------------------------------------------


@runtime_checkable
class LLMClient(Protocol):
    """Provider-neutral interface for a single tool-use call.

    Implementations are responsible for retries, error normalization, and
    extracting the tool-use block from the provider-specific response. The
    caller passes pre-built content blocks (the `cache` module shapes these).
    """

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
        ...


# -----------------------------------------------------------------------------
# Retry/backoff
# -----------------------------------------------------------------------------


class RetryConfig(BaseModel):
    """Per-call retry policy. Defaults match the A.2 plan: max 3 retries,
    base 1s delay, exponential 2x, jitter +/- 50%.

    All fields are constrained so a config typo (e.g. `max_retries: -1`)
    fails at construction with a clear Pydantic error rather than producing
    a silent zero-retry loop that crashes with a misleading "unreachable"
    RuntimeError.

    `max_total_seconds` is an optional cumulative-sleep ceiling. When set, the
    retry loop stops retrying once total sleep would exceed it, protecting
    adopters from misconfigurations like (max_retries=20, base=10, factor=3)
    that produce double-digit-hour blocking.
    """

    max_retries: int = Field(default=3, ge=0)
    base_delay_seconds: float = Field(default=1.0, ge=0.0)
    exponential_factor: float = Field(default=2.0, gt=0.0)
    jitter_fraction: float = Field(default=0.5, ge=0.0, le=1.0)
    max_total_seconds: float | None = Field(default=None, gt=0.0)


def compute_backoff_delay(
    attempt: int,
    config: RetryConfig,
    *,
    rng: random.Random | None = None,
) -> float:
    """Return the delay (seconds) before the (attempt+1)-th try.

    `attempt` is zero-indexed: 0 -> base delay, 1 -> base*factor, etc. Jitter
    adds +/- (delay * jitter_fraction) of uniform noise. Clamped to >= 0.

    Rejects negative `attempt` values: silent misuse with surprising tiny
    delays is worse than a loud failure.
    """
    if attempt < 0:
        raise ValueError(f"attempt must be >= 0; got {attempt}")
    base = config.base_delay_seconds * (config.exponential_factor ** attempt)
    jitter_range = base * config.jitter_fraction
    rng_ = rng or random.Random()
    delta = rng_.uniform(-jitter_range, jitter_range)
    return max(0.0, base + delta)


# -----------------------------------------------------------------------------
# Anthropic implementation
# -----------------------------------------------------------------------------


class AnthropicClient:
    """Anthropic tool-use client with prompt caching and explicit retry.

    The constructor verifies an API key is available BEFORE returning, so
    `main()` can exit cleanly with EXIT_SCRIPT_ERROR rather than hitting
    a confusing 401 deep in the call stack.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        retry: RetryConfig | None = None,
        sdk_module: Any = None,
        sleep_fn: Any = None,
        rng: random.Random | None = None,
    ) -> None:
        # `sdk_module` and `sleep_fn` are dependency injection seams for tests.
        # Production callers leave them at the default (real SDK + time.sleep).
        if sdk_module is None:
            try:
                import anthropic as sdk_module
            except ImportError as exc:
                raise RuntimeError(
                    "anthropic package not installed; "
                    "run `pip install -r requirements.txt`"
                ) from exc
        self._sdk = sdk_module

        resolved_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not resolved_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set; cannot create Anthropic client. "
                "Source your env (e.g. `source .envrc` or `direnv allow`) or "
                "set the variable explicitly before invoking ai-review.py."
            )
        self._client = self._sdk.Anthropic(api_key=resolved_key, max_retries=0)
        self._retry = retry or RetryConfig()
        self._sleep = sleep_fn or time.sleep
        self._rng = rng or random.Random()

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
        # TODO(A.7 dry-run): the Anthropic API may return a `Retry-After`
        # header on RateLimitError. We currently ignore it and use our own
        # exponential backoff schedule. For production hygiene against
        # persistent rate-limit windows, surface and honor that header here
        # (clamp by max_total_seconds). A.7 will exercise real API behavior.
        last_exc: Exception | None = None
        total_sleep = 0.0
        for attempt in range(self._retry.max_retries + 1):
            try:
                start = time.monotonic()
                response = self._client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=system_blocks,
                    messages=[{"role": "user", "content": user_blocks}],
                    tools=tools,
                    tool_choice={"type": "tool", "name": tool_choice_name},
                )
                latency_ms = int((time.monotonic() - start) * 1000)
                result = _parse_anthropic_response(response, latency_ms)
                _log_token_usage(result, model=model, attempt=attempt)
                return result
            except self._sdk.RateLimitError as exc:
                last_exc = exc
                if attempt >= self._retry.max_retries:
                    logging.error(
                        "Anthropic rate-limit retries exhausted "
                        "(attempts=%d); giving up",
                        attempt + 1,
                    )
                    raise ProviderCallError(
                        "Anthropic rate-limit retries exhausted "
                        f"after {attempt + 1} attempts"
                    ) from exc
                delay = self._next_delay(attempt, total_sleep)
                if delay is None:
                    logging.error(
                        "Anthropic rate-limit retry would exceed "
                        "max_total_seconds=%s; giving up after %.2fs cumulative sleep",
                        self._retry.max_total_seconds,
                        total_sleep,
                    )
                    raise ProviderCallError(
                        "Anthropic rate-limit retry budget exhausted "
                        f"after {total_sleep:.2f}s cumulative sleep"
                    ) from exc
                logging.warning(
                    "Anthropic 429 rate limit on attempt %d/%d; "
                    "sleeping %.2fs before retry",
                    attempt + 1,
                    self._retry.max_retries + 1,
                    delay,
                )
                self._sleep(delay)
                total_sleep += delay
            except (self._sdk.APIConnectionError, self._sdk.APIStatusError) as exc:
                # Connection errors and 5xx are retryable; 4xx other than 429 are not.
                last_exc = exc
                status = getattr(exc, "status_code", None)
                if status is not None and 400 <= status < 500 and status != 429:
                    logging.error(
                        "Anthropic client error %s (non-retryable): %s", status, exc
                    )
                    raise ProviderCallError(
                        f"Anthropic client error {status} (non-retryable): {exc}"
                    ) from exc
                if attempt >= self._retry.max_retries:
                    raise ProviderCallError(
                        "Anthropic transient retries exhausted "
                        f"after {attempt + 1} attempts: {exc}"
                    ) from exc
                delay = self._next_delay(attempt, total_sleep)
                if delay is None:
                    logging.error(
                        "Anthropic retry would exceed max_total_seconds=%s; "
                        "giving up after %.2fs cumulative sleep",
                        self._retry.max_total_seconds,
                        total_sleep,
                    )
                    raise ProviderCallError(
                        "Anthropic transient retry budget exhausted "
                        f"after {total_sleep:.2f}s cumulative sleep"
                    ) from exc
                logging.warning(
                    "Anthropic transient error on attempt %d/%d (%s); "
                    "sleeping %.2fs before retry",
                    attempt + 1,
                    self._retry.max_retries + 1,
                    type(exc).__name__,
                    delay,
                )
                self._sleep(delay)
                total_sleep += delay
        # Should be unreachable: the loop either returns or raises.
        raise RuntimeError(
            "retry loop exited without success or raise; last exception: "
            f"{last_exc!r}"
        )

    def _next_delay(self, attempt: int, total_sleep: float) -> float | None:
        """Return the next backoff delay, or None when honoring it would
        exceed `max_total_seconds`.
        """
        delay = compute_backoff_delay(attempt, self._retry, rng=self._rng)
        cap = self._retry.max_total_seconds
        if cap is not None and total_sleep + delay > cap:
            return None
        return delay


def _log_token_usage(result: ToolUseResult, *, model: str, attempt: int) -> None:
    """Emit a DEBUG log of token counts so prompt-cache savings are observable.

    Prompt caching is meant to drive material cost reduction; surfacing the
    cache-read vs cache-creation tokens per call is the only way adopters
    will see whether the configured TTLs are actually hitting cache.
    """
    logging.debug(
        "anthropic call: model=%s attempt=%d latency=%dms "
        "tokens=in:%d/out:%d cache=create:%d/read:%d",
        model,
        attempt + 1,
        result.latency_ms,
        result.input_tokens,
        result.output_tokens,
        result.cache_creation_input_tokens,
        result.cache_read_input_tokens,
    )


def _parse_anthropic_response(response: Any, latency_ms: int) -> ToolUseResult:
    """Extract the tool_use block from an Anthropic Messages API response."""
    blocks = list(getattr(response, "content", []) or [])
    tool_uses = [b for b in blocks if getattr(b, "type", None) == "tool_use"]
    if not tool_uses:
        block_types = [getattr(b, "type", None) for b in blocks]
        raise ValueError(
            f"Anthropic response contained no tool_use block; "
            f"block types: {block_types}; stop_reason: "
            f"{getattr(response, 'stop_reason', None)!r}"
        )
    if len(tool_uses) > 1:
        logging.warning(
            "Anthropic response contained %d tool_use blocks; "
            "using the first one and ignoring the rest",
            len(tool_uses),
        )
    tool_use = tool_uses[0]
    tool_input = getattr(tool_use, "input", None)
    if not isinstance(tool_input, dict):
        raise ValueError(
            f"Anthropic tool_use.input was not a dict; "
            f"got {type(tool_input).__name__}: {tool_input!r}"
        )

    usage = getattr(response, "usage", None)
    return ToolUseResult(
        tool_input=tool_input,
        model=getattr(response, "model", "unknown"),
        stop_reason=getattr(response, "stop_reason", "unknown") or "unknown",
        input_tokens=_safe_int(getattr(usage, "input_tokens", 0)),
        output_tokens=_safe_int(getattr(usage, "output_tokens", 0)),
        cache_creation_input_tokens=_safe_int(
            getattr(usage, "cache_creation_input_tokens", 0)
        ),
        cache_read_input_tokens=_safe_int(
            getattr(usage, "cache_read_input_tokens", 0)
        ),
        latency_ms=latency_ms,
    )


def _safe_int(value: Any) -> int:
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# -----------------------------------------------------------------------------
# Deferred-provider stub
# -----------------------------------------------------------------------------


class DeferredProviderClient:
    """Stub LLM client that explains why a provider is not usable in A.2.

    Returned by `get_client(provider)` for `provider in ('openai', 'gemini')`.
    The `LLMClient` Protocol is satisfied structurally; calls raise
    `NotImplementedError` with adopter-facing guidance.
    """

    def __init__(self, provider_name: str) -> None:
        self._name = provider_name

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
        raise NotImplementedError(
            f"{self._name!r} provider is deferred to a later phase "
            "(post-B8 verification). Only 'anthropic' is implemented in A.2. "
            "Set `provider.default: anthropic` in docs/ai/config.yaml "
            "and ensure ANTHROPIC_API_KEY is set."
        )


# -----------------------------------------------------------------------------
# Factory
# -----------------------------------------------------------------------------


def get_client(
    provider: str,
    *,
    api_key: str | None = None,
    retry: RetryConfig | None = None,
    sdk_module: Any = None,
    sleep_fn: Any = None,
    rng: random.Random | None = None,
) -> LLMClient:
    """Return the right LLMClient for `provider`.

    Currently:
      - 'anthropic' -> AnthropicClient (real provider, default)
      - 'openai', 'gemini' -> DeferredProviderClient (raises on use)
      - anything else -> ValueError
    """
    if provider == "anthropic":
        return AnthropicClient(
            api_key=api_key,
            retry=retry,
            sdk_module=sdk_module,
            sleep_fn=sleep_fn,
            rng=rng,
        )
    if provider in ("openai", "gemini"):
        return DeferredProviderClient(provider)
    raise ValueError(
        f"unknown LLM provider {provider!r}; "
        f"expected one of: 'anthropic', 'openai', 'gemini'"
    )
