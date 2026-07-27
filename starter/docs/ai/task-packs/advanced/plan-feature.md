# Pack: Plan Feature

Use this pack to decompose a feature request into a concrete, ordered implementation plan before writing any code. The goal is to surface unknowns, blast-radius concerns, and sequencing risks early — when they are cheap to address — rather than after code is written.

Do not skip this pack for features that touch more than one module or that change a public interface. The cost of replanning is far lower than the cost of reworking a misaligned implementation.

---

## Inputs

- **Feature description**: a clear, scoped statement of what the feature must do and what it must not do. One paragraph maximum. If the description is vague, clarify it before running this pack.
- **Entry point**: the part of the codebase where the change begins — the relevant module, service, or file.
- **Deadline or sequencing constraint**: whether there is a hard ship date or a dependency that fixes ordering (e.g., "backend must land before frontend").

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (all sections). The AI must understand the architecture, conventions, data sensitivity rules, and known footguns before proposing a plan.
2. The contents of `docs/ai/ai-kit.yaml`. Any step that touches a `sensitive_paths` glob or a `review_escalators` entry must be flagged in the plan.
3. The file or module that will serve as the entry point for the change. Do not paste the entire codebase — paste only the files the feature will modify or extend.
4. If the feature involves a public API, database schema, or configuration format, paste the current version of that contract so the AI plans against the real interface, not an assumption.

---

## Prompt

```
You are creating an implementation plan for a feature. Do not write any code. Produce only the plan.

Feature description: {{ one paragraph — what the feature does and what it must not do }}

Entry point: {{ module, service, or file where the change begins }}

Deadline or sequencing constraint: {{ hard date, ordering dependency, or `none` }}

Using the project context, architecture, and file contents provided, produce an ordered implementation plan with the following structure:

1. Steps: a numbered list of implementation steps in the order they must be executed. Each step must name the file(s) it touches and state the specific change in one sentence. No step may be "write the feature" — break it down until each step is a single, verifiable unit of work.

2. Risks: for each step, note any risk that could block or reverse it. Use these categories:
   - Blast radius: the step changes a shared interface or utility used beyond this feature's scope.
   - Data: the step reads or writes data in a sensitive path (cross-reference docs/ai/ai-kit.yaml sensitive_paths).
   - Irreversibility: the step performs a migration, schema change, or destructive operation that cannot be cleanly rolled back.
   - Unknowns: information the plan assumes but that is not confirmed in the provided context.

3. Dependencies: list any steps that must be completed before another step can begin, and why.

4. Tests: for each step that changes behavior, name the test file and describe the test case that will verify the step is complete. Tests must be written as part of the step, not deferred.

5. Human sign-off required: list any step that has a Blast radius, Data, or Irreversibility risk. These steps must be reviewed by a human before execution, even if the AI considers the plan sound.

Do not include code. Do not suggest tooling, libraries, or architectural changes beyond what the feature description requires. If a step cannot be planned without information that is not in the provided context, state the gap explicitly rather than assuming.
```

---

## Expected output

A structured plan with five labeled sections: Steps, Risks, Dependencies, Tests, and Human sign-off required.

- Steps are specific enough that any developer on the team could execute each one without asking for clarification.
- Risks are assigned per step, not as a general list at the end.
- Human sign-off items are separated from the rest and clearly labeled so they are not overlooked.
- The plan contains no code.

If the AI produces a vague step (e.g., "implement the feature logic"), ask it to break that step down further until each step names a specific file and change.

---

## Verification steps

1. Read the plan against the feature description. Confirm every requirement in the description is addressed by at least one step. If a requirement is missing, return to the AI with the gap identified.
2. Walk the Dependencies section and confirm the ordering is feasible given your actual codebase state. If a dependency is wrong, note it and re-run the prompt with the correction.
3. Confirm that every step flagged in Human sign-off required has been reviewed by a qualified human reviewer before that step is scheduled for execution.
4. For each step that touches a path matching a `docs/ai/ai-kit.yaml` `sensitive_paths` glob, verify the Data risk flag is present. If it is missing, add it manually and treat the step as requiring sign-off regardless.
5. Share the plan with at least one other developer who knows the affected modules before coding begins. The plan is an artifact to align on, not a private checklist.

---

## Escalation triggers

Stop and require human sign-off before any execution begins if:

- Any step in the plan carries a Blast radius risk that affects a module used by more than the current feature — the scope must be reviewed and confirmed by a senior developer or tech lead before work starts.
- Any step touches a path in `docs/ai/ai-kit.yaml` `sensitive_paths` or matches a `review_escalators` entry — treat this as a mandatory human gate, not an advisory one.
- The AI's plan changes a public API contract, a database schema, or a configuration format without an explicit migration path — stop, write the migration strategy, and get it reviewed before proceeding.
- The AI flags more than two Unknowns in the Risks section — this means the feature is not well enough understood to plan safely; resolve the unknowns first.
- The plan's step count exceeds a size where a single developer can hold the full change in their head for the review — this is a signal the feature should be broken into smaller deliverables.
