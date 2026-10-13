# Changelog

Notable changes per release, newest first. Pre-1.0, a minor release may change
any contract (report grammar, overlay layout, manifest format); breaking changes
are called out explicitly.

## v0.1.0 — 2026-07-31 (pre-release)

First tagged release: the green bar in public.

- CI on GitHub Actions runs the three green-bar commands (pytest, ruff, and the
  invocation drift check) on every push and PR to `main`.
- The report grammar rejects unknown finding keys with a named line and key
  instead of silently dropping the value. Breaking for records only in the
  fail-closed direction: a record carrying a key this renderer does not know is
  now a parse error.
- `starter/SETUP.md` names the VS Code settings the Copilot onboarding path
  depends on, with the observable confirmation for each.
- Version scheme and this changelog.

Everything before v0.1.0 is unversioned history; see the git log.
