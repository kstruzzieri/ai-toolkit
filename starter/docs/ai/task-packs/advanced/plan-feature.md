# Pack: Plan Feature

Use this pack to decompose a feature request into a concrete, ordered implementation plan before writing any code. The goal is to surface unknowns, blast-radius concerns, and sequencing risks early — when they are cheap to address — rather than after code is written.

Do not skip this pack for features that touch more than one module or that change a public interface. The cost of replanning is far lower than the cost of reworking a misaligned implementation.

---

## Inputs

- **Feature description**: a clear, scoped statement of what the feature must do and what it must not do. One paragraph maximum. The person writing it settles anything vague beforehand; once the run starts, whatever is still unclear is listed as an Unknown.
- **Entry point**: the part of the codebase where the change begins — the relevant module, service, or file.
- **Deadline or sequencing constraint**: whether there is a hard ship date or a dependency that fixes ordering (e.g., "backend must land before frontend").

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (all sections). The AI must understand the architecture, conventions, data sensitivity rules, and known footguns before proposing a plan. In a project without that file, its nearest repository guidance (agent instruction files, README, contributing docs) is the project context.
2. The contents of `docs/ai/ai-kit.yaml`. Any step that touches a `sensitive_paths` glob or a `review_escalators` entry must be flagged in the plan. No other document supplies those two lists; without the manifest, the plan names them as a context gap.
3. The file or module that will serve as the entry point for the change, and the files the feature will modify or extend. Do not paste the entire codebase. For every existing interface or shared state whose contract the feature changes, also paste its callers or readers and its tests, including automatically applied test fixtures — a repository search for its name finds them.
4. If the feature involves a public API, database schema, or configuration format, paste the current version of that contract so the AI plans against the real interface, not an assumption.
5. If an open work file for this feature exists under `docs/ai/work/`, paste it.

---

## Prompt

```
You are creating an implementation plan for a feature. Do not write implementation code. Produce only the plan.

Feature description: {{ one paragraph — what the feature does and what it must not do }}

Entry point: {{ module, service, or file where the change begins }}

Deadline or sequencing constraint: {{ hard date, ordering dependency, or `none` }}

Using the project context, architecture, and file contents provided, produce an ordered implementation plan.

Open the plan with one line, `Context gaps:`, naming any project context the plan needs (architecture, conventions, data sensitivity rules, the manifest's lists) that no provided document supplies, or `none`. Do not repeat a gap anywhere else, including as a Risk or an Unknown, with one exception: if `docs/ai/ai-kit.yaml` was not provided, `sensitive_paths` and `review_escalators` are unknown, so add one line under Human sign-off required asking a human to confirm that no step touches either.

If section 7 of `PROJECT-CONTEXT.md`, or the guidance used in its place, holds `Sensitivity status: unreviewed`, neither of them answers data sensitivity, and `sensitive_paths` is not empty, the line carries `project data sensitivity unreviewed; kit safeguards apply` and is never `none`. A section that still holds that status line is unreviewed, whatever else it says, and does not count as an answer. Beside an empty `sensitive_paths`, the status line settles nothing: data sensitivity is unknown.

Then use the following structure:

1. Steps: a numbered list of implementation steps in the order they must be executed. Each step must name the file(s) it touches and state the specific change in one sentence. No step may be "write the feature" — break it down until each step is a single, verifiable unit of work. Every new API, endpoint, command, or other entry point must name its consumer: a step in this plan, an existing caller, or a client named in the feature description or sequencing constraint. A test is not a consumer. An entry point the feature description asks for stays a step when no consumer is named: list the missing consumer as an Unknown. Any other entry point without a named consumer is not a step: list it on a single `Deferred:` line after the steps.

2. Interfaces: for each interface the plan adds or changes, give its signature, the errors it raises, and any configuration keys with their defaults — no implementation bodies. State each behavioral decision (ownership, lifetime, cancellation, error handling) as a short line under the signature it governs, not as free-standing prose. Omit this section if no interface changes.

3. Risks: for each step, note any risk that could block or reverse it. Use these categories:
   - Blast radius: the step changes a shared interface or utility used beyond this feature's scope. For every existing interface or shared state whose contract changes, list its callers or readers and its tests, including automatically applied fixtures, with counts. Search the repository for them (for example with grep) when you can; otherwise use the callers and readers provided.
   - Data: the step reads or writes data in a sensitive path (cross-reference docs/ai/ai-kit.yaml sensitive_paths).
   - Irreversibility: the step performs a migration, schema change, or destructive operation that cannot be cleanly rolled back.
   - Concurrency: the step adds threads, awaits, locks, or other concurrent execution. List the shared mutable state that crosses the new boundary (attributes on shared or singleton instances, module-level state, caches), every function that reads or writes it, including functions this plan does not modify, and how each is protected.
   - Unknowns: every piece of information the plan assumes but the provided context does not confirm. List each one and mark it blocking (a different answer would change a step, an interface, or the step order) or non-blocking. Any blocking unknown stops the plan: no step is ready to execute until it is resolved.

4. Dependencies: list any steps that must be completed before another step can begin, and why.

5. Tests: for each step that changes behavior, name the test file and describe the test case that will verify the step is complete. Tests must be written as part of the step, not deferred.

6. Deliverables: group the steps into independently shippable pull requests, in merge order. Each deliverable names its steps and leaves the build and tests green on its own.

7. Human sign-off required: list any step that has a Blast radius, Data, or Irreversibility risk. These steps must be reviewed by a human before execution, even if the AI considers the plan sound.

Cite every claim about existing code behavior with its file path and line number; a claim you cannot cite is an Unknown. Do not include implementation code: the signatures under Interfaces are the only code allowed. Do not suggest tooling, libraries, or architectural changes beyond what the feature description requires. If a step cannot be planned without information that is not in the provided context, list it as a blocking Unknown rather than assuming or stopping to ask. Every run ends with a plan.
```

---

## Expected output

A structured plan that opens with a one-line `Context gaps:` statement, followed by labeled sections: Steps (then a `Deferred:` line when the plan leaves out an entry point nobody asked for or uses), Interfaces (when an interface is added or changed), Risks, Dependencies, Tests, Deliverables, and Human sign-off required.

- Steps are specific enough that any developer on the team could execute each one without asking for clarification.
- Risks are assigned per step, not as a general list at the end. Blast radius lists the callers or readers and tests of every changed interface or shared state, with counts, and every Unknown is marked blocking or non-blocking.
- Claims about existing code cite a file path and line number.
- Each context gap appears once, on the `Context gaps:` line, not restated in Risks or elsewhere.
- Human sign-off items are separated from the rest and clearly labeled so they are not overlooked.
- The plan contains no implementation code; Interfaces holds signatures only.

If the AI produces a vague step (e.g., "implement the feature logic"), ask it to break that step down further until each step names a specific file and change.

---

## Verification steps

1. Read the plan against the feature description. Confirm every requirement in the description is addressed by at least one step or named on the `Deferred:` line. If a requirement is missing, return to the AI with the gap identified.
2. Walk the Dependencies section and confirm the ordering is feasible given your actual codebase state. If a dependency is wrong, note it and re-run the prompt with the correction.
3. Pick one changed interface and search the repository for its callers yourself. If your count differs from the one under Blast radius, the caller search was incomplete; return the plan to the AI.
4. Confirm that every step flagged in Human sign-off required has been reviewed by a qualified human reviewer before that step is scheduled for execution.
5. For each step that touches a path matching a `docs/ai/ai-kit.yaml` `sensitive_paths` glob, verify the Data risk flag is present. If it is missing, add it manually and treat the step as requiring sign-off regardless.
6. Share the plan with at least one other developer who knows the affected modules before coding begins. The plan is an artifact to align on, not a private checklist.

---

## Escalation triggers

Stop and require human sign-off before any execution begins if:

- Any step in the plan carries a Blast radius risk that affects a module used by more than the current feature — the scope must be reviewed and confirmed by a senior developer or tech lead before work starts.
- Any step touches a path in `docs/ai/ai-kit.yaml` `sensitive_paths` or matches a `review_escalators` entry — treat this as a mandatory human gate, not an advisory one.
- The AI's plan changes a public API contract, a database schema, or a configuration format without an explicit migration path — stop, write the migration strategy, and get it reviewed before proceeding.
- Any Unknown is marked blocking — the feature is not understood well enough to plan safely; run `ai-build` to settle the unknowns, then re-run this pack.
- A single deliverable exceeds a size where one developer can hold the full change in their head for the review — split it into smaller deliverables before work starts.

---

## Report record

Finish every plan with its **report record**. Follow "Plan records" in
`docs/ai/report-format.md` for the exact plain-text grammar.

Print it in chat. Save it to `docs/ai/state/reports/` **only when asked or explicitly
permitted to save the record**. In either case, write the `.txt` file and validate it
before the final reply. “Saving a report record is allowed” gives that permission.
Otherwise keep the record in chat and include the complete report record in the final
reply in a fenced `text` block after the plan. Create no file in this case.

Your verdict goes in `ai_stated_verdict`. It is **recorded and compared**, never accepted:
`tools/render_report.py` derives the verdict from the Unknowns, any findings, and any
context you declare missing. It shows a disagreement banner when the two differ.

Copy every Unknown from the plan's Risks into `## Unknowns`, in plan order, with the mark
the plan gave it: `- blocking:` or `- non-blocking:`. Never drop an Unknown, and never mark
a blocking one non-blocking to obtain approval. Any blocking Unknown derives
`NEEDS_HUMAN_REVIEW`, as the escalation trigger above requires. With no Unknowns, write
`unknowns: none`. A context gap stays in `## Context` and is not repeated as an Unknown.
Each item under Human sign-off required becomes an `- asserted:` line under
`## Escalation`; it does not change the derived verdict, and `APPROVE` does not clear it.

A `- command:` line under `## Verification` holds exactly one command a reader can copy
and run, and nothing else. A search you ran belongs with the plan step it supports.

Information that prevented planning a step goes in `## Context` as a `missing:` line, as it
does for a review, and derives `NEEDS_HUMAN_REVIEW`. An unfilled template section is not by
itself missing context: note it on that file's `loaded:` line. Data sensitivity is declared
under the same rules as
`docs/ai/review/core-review.md`, Report record.

Before saving, check the `loaded: docs/ai/PROJECT-CONTEXT.md` line against the file.
Name its unfilled sections on that line alongside the sensitivity status. For example,
on a stock install: `loaded: docs/ai/PROJECT-CONTEXT.md — sections 1–6 and 8 unfilled;
project data sensitivity unreviewed; kit safeguards apply`. Use the sections and status
you actually observed.

After saving the record, run this command before your final chat response, and keep
its output and exit status:

```bash
python3 tools/render_report.py docs/ai/state/reports/<file>.txt --root . --validate
```

For a saved record, quote the renderer's derived verdict and exit status in the final reply.
For example, write `Derived verdict: APPROVE (exit 0)` when that is the observed result.
Include the saved path and each blocking Unknown the renderer printed. A format error or
execution failure has no derived verdict to report.

Exit 0 means the renderer derives APPROVE. An exit 1 with a printed derived verdict is a
valid blocking record: report the blocker and the blocking Unknowns it prints. If the
diagnostic identifies a record-format error, correct the record syntax and rerun. Do not
remove real findings or blocking gaps to obtain approval. Do not edit project files or
configuration to make validation pass. If command tools are unavailable, check the grammar
by hand and say that validation was not run. A chat-only record does not authorize
creating a file for this check.
