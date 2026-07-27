# Demo Fixtures

This directory contains golden fixtures used for three distinct purposes: hook self-testing,
live-demo rehearsal, and Core-review regression coverage. Each fixture is intentionally small
and self-contained so it can be exercised in isolation or as part of a scripted walkthrough.

---

## leaky.env.sample

**Purpose: secret-detection hook self-test and live-demo material.**

The file contains two fake credentials that are deliberately patterned to match the pre-commit
hook's detection rules:

- `AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE` — the canonical AWS documentation example key. It
  starts with `AKIA` and is exactly 20 characters, matching the standard AWS access-key regex.
  It is not a real key and has never granted access to any AWS account.
- `GITHUB_TOKEN=ghp_0123456789abcdefghijABCDEFGHIJ0123456` — a structurally valid GitHub
  personal-access-token pattern (the `ghp_` prefix followed by 36 alphanumeric characters).
  It is entirely fictional and holds no privileges.

**The secret values are fake. They exist solely to trigger detection.** The `.sample` extension
is the conventional marker for committed example env files; the project's `.gitignore` excludes
`.env` but not `.env.sample` or `*.sample`.

**How the demo uses this fixture:**

1. Rename the file to `.env` (or any name without the `.sample` suffix):
   `cp fixtures/demo/leaky.env.sample .env`
2. Stage it: `git add .env`
3. Attempt to commit: `git commit -m "test"`
4. Observe the pre-commit hook fire, print the matched patterns, and abort the commit with a
   non-zero exit code.
5. Clean up: `git restore --staged .env && rm .env`

This sequence proves the hook works end-to-end against real-looking patterns without ever
touching an actual credential.

---

## small-diff/calc.py

**Purpose: Core-review regression sample and live-demo of AI-assisted code review.**

The file contains a single intentional bug: `average()` calls `len(numbers)` without first
checking whether `numbers` is empty. Passing an empty list raises `ZeroDivisionError` at
runtime with no helpful context for the caller.

Additional issues a thorough review should surface:

- No input-type validation (non-numeric elements will raise `TypeError` inside `sum()`).
- No docstring or type hints, so the expected contract is implicit.
- The comment names the bug explicitly, making it a reliable regression target — a Core review
  that misses the noted `ZeroDivisionError` is itself a failure.

This fixture is used as a Core-review regression sample, keeping the check focused on the
tooling rather than on understanding a large codebase. The explicit bug comment makes it a
deterministic target. Because the comment gives the answer away, it is NOT used for the live
agentic debug demo — that uses `debug-loop/` below, where the bug is unannotated so the agent
has to diagnose it.

---

## debug-loop/

**Purpose: live demo of an end-to-end agentic debug loop (diagnose -> fix -> regression test -> verify).**

Two files form a minimal, zero-dependency project the AI agent works on live:

- `calc.py` — the same `average()` bug as `small-diff/calc.py`, but with NO explanatory comment.
  The agent must locate the `ZeroDivisionError` root cause itself rather than read it off a comment.
- `test_calc.py` — one passing happy-path test (`average([2, 4, 6]) == 4`). It gives the agent an
  existing test to match in style and extend with the regression test it writes.

Runs on any machine with Python and no installed packages: tests use the standard-library
`unittest` module, so the test command is `python -m unittest`. Set this as `test_commands` in
the demo project's `docs/ai/ai-kit.yaml` so the debug pack and the agent know how to run tests.

**Red/green starting state (verify before the session):**

From the repository root, first run `cd fixtures/demo/debug-loop`; then run:

- `python -m unittest` — the happy-path test passes (green).
- `python -c "from calc import average; average([])"` — raises `ZeroDivisionError` (the red the
  agent fixes).

After the agent applies the guard (`if not numbers: return None`) and adds the empty-input
regression test, `python -m unittest` shows two passing tests, and the new test fails if the fix
is reverted (red-green proof).

---

## Usage summary

| Fixture | Hook self-test | Live demo | Core-review regression |
|---|---|---|---|
| `leaky.env.sample` | primary | secret-hook aside | no |
| `small-diff/calc.py` | no | no (annotated) | primary |
| `debug-loop/` | no | primary (agentic) | no |

All fixtures are safe to commit and safe to share. They contain no real secrets, no
proprietary business logic, and no personally identifiable information.
