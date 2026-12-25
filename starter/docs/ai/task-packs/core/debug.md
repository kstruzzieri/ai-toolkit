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

---

## Report record

After the diagnosis is reported, you may produce a **report record**: the durable form of
this run. Follow "Debug records" in `docs/ai/report-format.md` exactly. A record is plain
text with a strict line format, saved with a `.txt` extension.

Print it in chat. Save it to `docs/ai/state/reports/` **only when asked or explicitly
permitted to save the record**. In either case, write the `.txt` file and validate it
before the final reply. “Saving a report record is allowed” gives that permission.
Otherwise keep the record in chat, even if editing the code was authorized.

Your verdict goes in `ai_stated_verdict`. It is **recorded and compared**, never accepted:
`tools/render_report.py` derives the verdict from the debug chain, any findings, and any
context you declare missing. It shows a disagreement banner when the two differ.

Write one hypothesis block for every cause you considered, in the order you considered
them. Mark each `RULED OUT`, `ROOT CAUSE` or `OPEN`, and give the basis for that status.
Never drop a ruled-out hypothesis, and never merge it into another: the record keeps what
was excluded and why. Commit to one `ROOT CAUSE`. If you cannot, leave the candidates
`OPEN` and say so; the record then derives `NEEDS_HUMAN_REVIEW`, as the escalation trigger
above requires.

In the `regression_test` block, write `command-observed` for `fails_without_fix` only if
you ran the test without the fix and saw it fail, and for `passes_with_fix` only if you ran
it with the fix and saw it pass. Otherwise write `unresolved`. If a run showed the opposite
result, write `unresolved` and say what it showed in a `- human:` verification line.
Verification step 3 is the check this records; do not claim a run that did not happen.

A `- command:` line under `## Verification` holds exactly one command a reader can copy
and run, and nothing else.

Information that prevented a check goes in `## Context` as a `missing:` line, as it does
for a review. Data sensitivity is declared under the same rules as
`docs/ai/review/core-review.md`, Report record.

After saving the record, run this command before your final chat response, and keep
its output and exit status:

```bash
python3 tools/render_report.py docs/ai/state/reports/<file>.txt --root . --validate
```

Exit 0 means the renderer derives APPROVE. An exit 1 with a printed derived verdict is a
valid blocking record: report the blocker and the debug-gate gaps it prints. If the
diagnostic identifies a record-format error, correct the record syntax and rerun. Do not
remove real findings or blocking gaps to obtain approval, and do not mark a run
`command-observed` to obtain it. Do not edit project files or configuration to make
validation pass. If command tools are unavailable, check the grammar by hand and say that
validation was not run. A chat-only record does not authorize creating a file for this check.
