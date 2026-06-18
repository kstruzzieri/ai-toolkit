# Pack: Write Docs

Use this pack to write developer-facing documentation: docstrings, inline comments, module-level descriptions, and README sections. Documentation written with AI assistance must be verified against the actual code before it is committed — incorrect documentation is worse than no documentation because it actively misleads.

This pack is for documentation of code that already exists and is stable. Do not use it to document a speculative or in-progress implementation.

---

## Inputs

- **Target**: the specific file, module, function, class, or API that needs documentation. Provide the file path and the unit name if documenting a specific symbol.
- **Documentation type**: what kind of documentation is needed. Choose one or more:
  - Docstrings: inline documentation on functions, classes, and methods.
  - Module-level description: a top-of-file comment explaining the module's purpose, responsibilities, and usage.
  - README section: a section of a README covering installation, usage, configuration, or a specific feature.
  - API reference: a structured description of an API's operations, parameters, and responses.
- **Audience**: who will read this documentation. Examples: internal developers new to the module, external integrators, on-call engineers reading it under pressure. The audience determines the level of assumed knowledge and the appropriate level of detail.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The full source file(s) being documented. Do not truncate or paraphrase. The AI must read the actual implementation to produce accurate documentation — documentation generated from a summary of the code will be inaccurate.
2. The contents of `docs/ai/PROJECT-CONTEXT.md` (sections 5 and 6: conventions and code standards). The AI must match the documentation style and format already in use in the project.
3. Any existing documentation for related symbols or modules, so the AI can match format, level of detail, and terminology.
4. If the target handles data matching a `docs/ai/ai-kit.yaml` `sensitive_paths` glob, note this explicitly. The AI must not include sensitive field values, example secrets, or internal path names in documentation examples.

---

## Prompt

```
You are writing developer documentation for existing, stable code. You must not infer behavior — document only what the code actually does, as shown in the implementation provided. If you cannot determine what a function does from the code, say so rather than guessing.

Target: {{ file path and unit name, or "full file" }}
Documentation type: {{ docstrings / module description / README section / API reference — choose one or more }}
Audience: {{ who will read this }}

Using the source code and project conventions provided, produce the following:

For docstrings (if requested):
- Write a docstring for each public function, method, or class in the target.
- Each docstring must include: a one-sentence summary of what the unit does; a description of each parameter (name, type, purpose); the return type and what the return value represents; and any exceptions or error values the unit can raise or return.
- Do not document internal (private, underscore-prefixed) helpers unless they are complex enough that a maintainer would benefit from a description.

For module-level description (if requested):
- Write a module header that states: what the module does, what it is responsible for (and explicitly what it is not responsible for), and the primary entry points a caller would use.
- Include a short usage example showing the simplest correct way to use the module.

For README section (if requested):
- Write the requested section with the level of detail appropriate for the stated audience.
- Use concrete examples. Do not use placeholder values like "your_value_here" unless the README template already uses that convention.
- Do not include configuration keys, tokens, or paths that could expose deployment details — use generic names and instruct readers to consult their own configuration.

For API reference (if requested):
- Document each operation: name, HTTP method and path (if applicable), parameters (name, type, required/optional, description), response schema, and error codes.
- Document the error codes in the error model rather than listing only the happy path.

Do not document behavior that is not present in the source code. Do not describe what the code "should" do or "is intended to" do if you cannot confirm it from the implementation. Flag any function whose behavior is ambiguous so the developer can clarify before documenting it.
```

---

## Expected output

Documentation that is:

- Accurate: every statement in the documentation is verifiable against the source code provided. No behavioral claims that are not backed by the implementation.
- Complete: every public symbol in the target has a docstring (for the docstring type). No public function is left without a description.
- Audience-appropriate: the level of assumed knowledge matches the stated audience. An on-call engineer reading the docs under pressure needs different detail than an internal developer who wrote the code.
- Consistent: the format, naming, and level of detail match the existing documentation examples provided.

If the AI flags any function as having ambiguous behavior, address the ambiguity in the code before accepting the documentation. Ambiguous documentation is a maintenance debt.

---

## Verification steps

1. Read each generated docstring or README section alongside the actual source code. For each behavioral claim in the documentation, find the line in the code that produces that behavior. If you cannot find it, the claim is inaccurate — edit or remove it.
2. For every documented parameter or return value, confirm the type and description match the actual function signature and implementation. Type mismatches in documentation are a common and silent source of bugs.
3. Run any code examples included in the documentation. They must execute without error in the project's environment. A documented example that fails to run is worse than no example.
4. Check that no documentation example includes values that match a `docs/ai/ai-kit.yaml` `sensitive_paths` glob or that expose internal infrastructure details (host names, port numbers, internal service names).
5. If the documentation was written for a README or API reference intended for external consumers, have a second developer read it with fresh eyes before publishing. Internal familiarity masks ambiguity that an outside reader would encounter immediately.

---

## Escalation triggers

Stop and address the underlying code issue before documenting if:

- The AI cannot determine what a function does from the source code — this means the code itself is unclear, and the right fix is to clarify the code (or add a comment explaining a non-obvious design decision) rather than writing documentation that papers over the confusion.
- The AI's documentation reveals that two functions have overlapping or contradictory responsibilities — documentation that exposes this is doing its job, but the correct response is to resolve the overlap in the code before the documentation is committed.
- Any function in the target has no test coverage and the documentation reveals it has side effects — document the side effects, but also escalate to the team to add tests before this module is modified further.
- The documentation type requested is API reference for an interface that is not yet stable — do not publish an API reference for an interface that is still changing; wait until the interface is stable or explicitly mark every section as draft and subject to breaking change.
- The generated documentation for a function that handles regulated data includes field names or example values that could expose sensitive information — discard the entire output, add those fields to `docs/ai/ai-kit.yaml` `sensitive_paths`, and re-run with updated context.
