Legacy 4-pass PR-review system. Provider-bound (Anthropic). Kept intact, out of the primary kit path.

## Why archived

This system requires an Anthropic API key, Python, Docker, and a CI runner configured with secrets.
The agnostic starter kit cannot impose those dependencies on every adopter.
Moving it here keeps the system recoverable without polluting the primary kit path.

## When to use

Appropriate for compliance-heavy or security-focused teams that are already on Anthropic,
want CI-gated review (not just editor-side), and can operate the full Python/Docker stack.
Teams in that situation can copy this directory out, follow the setup guide in
`scripts/pyproject.toml.template`, and wire up the GitHub Actions workflows under
`github-actions/` pointing at their own runner.

## Status

491 tests passed pre-reboot. The archived tests are intentionally excluded from the kit's
`uv run pytest` testpaths (exclusion wired in Task 4). They are not broken; they are simply
outside the agnostic kit's test surface.

## Post-launch intent

After the 2026-06-23 talk, extract this to its own repo with a proper release history.
Add provider adapters for OpenAI and Gemini so the 4-pass cycle is no longer Anthropic-only.

## Reference

See spec section 12 for the full rationale behind the provider-agnostic reboot and the
decision to quarantine rather than delete this system.
