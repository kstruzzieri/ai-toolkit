# Pack: Debug

Use this pack when you have a specific error or failure and need to identify the root cause and apply a minimal, targeted fix.

---

## Inputs

- **Error**: the full error message or exception, including stack trace if available.
- **Reproduction steps**: the exact command, request, or code path that triggers the failure.
- **Expected behavior**: what should happen instead.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (sections 1, 3, and 4: project overview, build/run commands, and test flow).
2. The full contents of `docs/ai/ai-kit.yaml` (so the AI knows your test commands and sensitive paths).
3. The failing test output, if a test is failing. Include the full test file and the test runner output — do not summarize either.
4. The file(s) most likely involved in the failure. If you are unsure, include the stack trace and let the AI identify the relevant files.

---

## Prompt

```
You are debugging a specific failure. Do not refactor or improve code beyond what is needed to fix the described bug.

Error:
{{ paste the full error message and stack trace }}

Reproduction:
{{ exact command or steps to reproduce }}

Expected behavior:
{{ what should happen }}

Using the project context and file contents provided, do the following:
1. Identify the root cause. Name the file, function, and line (or line range) where the failure originates.
2. Propose a minimal fix — change only what is necessary to resolve this specific error. Do not reorganize unrelated code.
3. Write or update one regression test that would have caught this bug before it reached production. The test must fail without the fix applied.

Format your response as:
- Root cause: [file:line] — one sentence explanation.
- Fix: a code diff or replacement block, clearly delimited.
- Regression test: a complete test function or block, ready to add to the test file.
```

---

## Expected output

- **Root cause**: a specific file and line reference with a one-sentence explanation. Not a guess or a range of possibilities.
- **Fix**: a minimal diff or replacement block. If the fix spans more than ~20 lines, verify it is truly minimal before applying.
- **Regression test**: a single, complete test function that fails before the fix and passes after. It must use the project's existing test framework.

If the AI returns multiple possible causes without committing to one, ask: "Which single cause is most likely given the stack trace? Commit to one."

---

## Verification steps

1. Apply the fix to a clean working copy or branch.
2. Run the test commands listed in `docs/ai/ai-kit.yaml` (`test_commands`). All tests must pass, including the new regression test.
3. Run the regression test against the unfixed code to confirm it fails (red-green check). If it passes before the fix, the test is not testing the right thing.
4. Review the diff. If the fix changes more than the root cause area, question every additional line.
5. If any changed file path matches a glob in `docs/ai/ai-kit.yaml` `sensitive_paths`, stop at step 4 and escalate to a deep review before merging.

---

## Escalation triggers

Stop and handle manually (or escalate to a senior reviewer) if:

- The fix touches a path listed in `docs/ai/ai-kit.yaml` `sensitive_paths` — this requires a deep review before the change is merged.
- The AI cannot identify a specific root cause after two attempts — the failure may involve runtime state, infrastructure, or concurrency that requires a human to diagnose.
- The regression test the AI writes is trivial (always passes, always fails, or does not actually exercise the failure path) — discard it and write the test manually.
- Applying the fix causes previously passing tests to fail — revert and escalate.
- The root cause involves a dependency version mismatch or an external service — fix the environment, not the code.
