# Pack: Write Tests

Use this pack when you need unit tests for an existing function or module. The AI generates tests; you verify they run, fail without the implementation, and pass with it.

---

## Inputs

- **Target**: the function, class, or module to be tested. Provide the file path and the specific unit name.
- **Coverage goal**: what you want covered — happy path only, edge cases, error paths, or all three.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` section 4 (test flow) and section 6 (code standards). The AI needs to know your test framework, the test runner command, and any style rules.
2. The full source file containing the target unit. Do not truncate it.
3. Any existing test file for this module, if one exists. The AI must match existing test style and not duplicate tests that already exist.

---

## Prompt

```
You are writing unit tests for an existing implementation. Do not modify the implementation file.

Target unit: {{ function or class name }}
File: {{ file path }}

Using the project context, test flow, and existing tests provided, write unit tests that cover:
1. Happy path: the normal, expected inputs and their correct outputs.
2. Edge cases: boundary inputs, empty inputs, zero, null/None, maximum values — whichever apply to this unit.
3. Failure paths: inputs or conditions that should raise an error or return a failure value.

Requirements:
- Use the test framework already in use in this project.
- Match the naming and structure conventions visible in any existing tests.
- Each test function must have a single, clear assertion (or a small group of assertions for a single logical case).
- Do not import anything that is not already available in the project.
- Do not mock unless mocking is already used in the existing tests for this module.

Output only the test code. No explanation, no markdown prose around the code block.
```

---

## Expected output

A complete, runnable test file or test block that:

- Imports from the target module correctly.
- Contains distinct test functions for happy path, edge cases, and failure paths.
- Uses the project's test framework (not a different one).
- Follows the naming conventions in the existing test files.
- Contains no placeholder comments like `# TODO: implement this test`.

If the output contains placeholders or is clearly incomplete, ask the AI to complete any unfinished test before proceeding.

---

## Verification steps

1. Add the tests to the project's test directory using the existing file naming convention.
2. Run the test commands from `docs/ai/ai-kit.yaml` (`test_commands`). All new tests must pass without any modification to the implementation.
3. Temporarily remove or stub out the target function body (replace with `raise NotImplementedError` or equivalent). Re-run the tests. Every new test must fail. If a test passes with the implementation removed, it is not testing the implementation — delete or rewrite it.
4. Restore the implementation and confirm all tests pass again.
5. If the number of new test files or test functions added is large (a subjective threshold — use judgment, but more than 5 new test files is a signal), pause and run the `advanced/security-check.md` or `code-review.md` pack on the tests themselves before committing.

---

## Escalation triggers

Stop and handle manually (or escalate to a senior reviewer) if:

- The target unit touches paths or data types listed in `docs/ai/ai-kit.yaml` `sensitive_paths` and the AI's tests do not include any assertions about security-relevant behavior (access control, sanitization, encryption) — write those tests manually.
- The AI-generated tests require modifying the implementation to pass — the implementation should not change; discard the tests and regenerate with a more specific prompt.
- The number of new test files would require touching more than a handful of modules — this is a sign the target unit has too many dependencies; escalate to a deep review of the unit's design before writing tests.
- Any AI-generated test uses a hard-coded credential, token, or personally identifiable value, even as a placeholder — discard all generated tests and start over manually.
