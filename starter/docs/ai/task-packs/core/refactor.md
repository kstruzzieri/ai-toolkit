# Pack: Refactor

Use this pack when you want to improve the internal structure of a code block without changing its external behavior. Tests must stay green before and after.

---

## Inputs

- **Target**: the file path and the specific function, class, or block to refactor.
- **Goal**: the specific improvement you are aiming for. Examples: reduce duplication, simplify a deeply nested conditional, extract a helper function, rename a variable for clarity. Be specific — a vague goal produces a vague refactor.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (sections 4, 5, and 6: test flow, conventions, and code standards). The AI must know what "green tests" means in this project and what style rules apply.
2. The full source file containing the target. Do not truncate it.
3. The test file(s) that cover the target unit. If no tests exist, stop — do not refactor untested code with AI assistance. Write tests first using the `write-tests.md` pack.

---

## Prompt

```
You are refactoring existing code. You must not change external behavior.

Target: {{ function or class name }}
File: {{ file path }}
Goal: {{ specific improvement — be concrete }}

Rules:
- The public interface (function signatures, return types, exported names) must not change.
- All existing tests must pass after the refactor without any modification to the test file.
- Do not add new features, fix unrelated bugs, or change behavior at the edges (error handling, logging, return values under failure conditions) unless the goal explicitly requires it.
- If the goal cannot be achieved without changing behavior, stop and say so. Do not guess.

Output:
- A unified diff or a complete replacement of the target block (your choice, but be consistent).
- A one-sentence explanation of what structural change was made and why it achieves the goal.

Do not include prose commentary, style suggestions, or TODOs in the output.
```

---

## Expected output

- A diff or replacement block that is limited to the target unit and its immediate helpers.
- No changes to test files.
- No new imports that are not already available in the project.
- A one-sentence explanation of the structural change.

If the output modifies files outside the target, question every additional change before applying anything.

---

## Verification steps

1. Apply the change to a clean branch.
2. Run the test commands from `docs/ai/ai-kit.yaml` (`test_commands`). All tests must pass, including any tests that were passing before the refactor. Zero new test failures is the gate — do not proceed if any test regresses.
3. Diff the applied change against the original. Confirm the public interface is identical: same function names, same parameter names and types, same return types.
4. If the refactor changes error handling or logging, trace through the failure path manually to confirm behavior is unchanged.
5. If the change is large, run the `code-review.md` pack on the diff before committing.

---

## Escalation triggers

Stop and handle manually (or escalate to a senior reviewer) if:

- The refactor crosses more than one module or requires changes to a shared utility used across the codebase — this is a cross-cutting change and warrants a full architecture review using `advanced/architecture-review.md`.
- Any existing test fails after applying the refactor — revert immediately and investigate; do not adjust tests to make the refactor pass.
- The AI states that the goal cannot be achieved without changing behavior — accept that statement, stop, and discuss the trade-offs with the team before proceeding.
- The target file path matches a glob in `docs/ai/ai-kit.yaml` `sensitive_paths` — refactoring sensitive code requires a deep review before merge.
- The AI's output touches files the developer did not include in the required context — discard the entire output and re-run with a more constrained prompt.
