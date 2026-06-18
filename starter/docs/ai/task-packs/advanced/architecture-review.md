# Pack: Architecture Review

Use this pack to evaluate a design proposal, a large change, or an existing module structure for systemic risks, hidden dependencies, and alternatives that the proposal may not have considered. This pack is appropriate when the scope of a change is large enough that a line-by-line code review would miss the structural issues.

Run this pack before beginning implementation on any change that crosses module boundaries, introduces a new pattern, replaces a significant component, or could not easily be reverted after release.

---

## Inputs

- **Subject**: a description of what is being reviewed. This may be a design document, a proposed architecture, a set of files that constitute a module, or a large pull request. Be specific about what is in scope.
- **Decision being made**: the specific question the review is meant to answer. For example: "Is this design sound enough to build?" or "Does this module structure support the planned scaling path?" A review without a specific question produces unfocused output.
- **Alternatives considered**: any alternative designs or approaches that have already been evaluated and rejected, and the reason they were rejected. If no alternatives were considered, state that explicitly.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The full contents of `docs/ai/PROJECT-CONTEXT.md` (all sections). The AI must understand the project's architecture, conventions, data sensitivity rules, and known footguns to evaluate a design against the real system, not an abstraction.
2. The full contents of `docs/ai/ai-kit.yaml`. If the design touches `sensitive_paths` or `review_escalators` entries, the AI must apply the appropriate scrutiny.
3. The design document, architecture diagram, or module structure being reviewed. If the subject is a pull request, paste the full diff from base to head alongside any design notes.
4. If the review covers a proposed replacement or migration, paste the current implementation alongside the proposal. Evaluating a replacement without knowing what it replaces leads to gaps.

---

## Prompt

```
You are performing an architecture review. You are not writing code, approving a design, or advocating for any particular outcome. Your job is to identify trade-offs, risks, and overlooked alternatives with enough specificity that a human can make an informed decision.

Subject: {{ description of what is being reviewed }}
Decision being made: {{ the specific question this review must answer }}
Alternatives considered: {{ what was evaluated and rejected, with reasons — or "none stated" }}

Using the project context and the material provided, produce a review with the following sections:

1. Summary: in three sentences or fewer, describe what the proposal does and what problem it solves. Do not editorialize. This section confirms you understood the proposal correctly.

2. Trade-offs: for the proposed design, list the concrete trade-offs it makes. For each trade-off, name:
   - What is gained: the benefit the trade-off is intended to capture.
   - What is given up: the capability, simplicity, or safety property that is sacrificed.
   - Under what conditions the trade-off is favorable or unfavorable for this project specifically.

3. Risks: identify systemic risks — issues that could cause the design to fail, degrade, or become a liability over time. For each risk:
   - Name the risk in one phrase.
   - Describe the failure mode: what specifically goes wrong, and when.
   - Rate the likelihood as HIGH, MEDIUM, or LOW given the project context and known scale.
   - State whether the risk can be mitigated within the current design or requires a structural change.

4. Alternatives: for each alternative listed in the inputs (and any additional ones the material suggests were not considered), describe:
   - The alternative in one sentence.
   - The primary advantage over the proposal.
   - The primary disadvantage that explains why the proposal may have been preferred.

5. Questions for the team: list the specific questions this review cannot answer from the provided material alone. These are the decision points that require human judgment, context from stakeholders, or information not present in the documents.

Do not give a verdict (approve / reject). Do not recommend a specific path. The goal is a clear-eyed trade-off analysis, not a decision.
```

---

## Expected output

A structured review with five labeled sections: Summary, Trade-offs, Risks, Alternatives, and Questions for the team.

- Summary confirms the reviewer understood the proposal. If the Summary mischaracterizes the proposal, correct it before reading the rest of the review.
- Trade-offs and Risks are specific to this project and proposal — they are not generic software engineering observations.
- Each Risk has a likelihood rating and a statement about mitigation. Risks without these two fields are incomplete.
- Questions for the team are actionable: they identify a specific unknown or a specific person who needs to be consulted.

If the AI produces a verdict or recommends a specific path, note that this is outside the scope of the pack. The review is input to a human decision, not a substitute for one.

---

## Verification steps

1. Read the Summary against the actual proposal. If there is a mischaracterization, identify it and re-run with a corrected description — a review built on a misunderstood premise is not useful.
2. For each Risk with a HIGH likelihood, verify the failure mode manually. Trace the scenario through the actual system components listed in `docs/ai/PROJECT-CONTEXT.md` section 2. Confirm the failure mode is real before treating it as a blocking concern.
3. Bring the Trade-offs and Questions sections to the team in a synchronous discussion. Architecture decisions should not be made by one person reading an AI review in isolation.
4. Check every item in Questions for the team. Each question must be answered or explicitly deferred with a documented reason before the design is approved for implementation.
5. If the subject touches a path matched by `docs/ai/ai-kit.yaml` `review_escalators` or `sensitive_paths`, this review is a prerequisite for — not a substitute for — a full security check. Run `advanced/security-check.md` separately.

---

## Escalation triggers

Stop and require senior human review before the design proceeds if:

- Any Risk is rated HIGH and the mitigation is stated as requiring a structural change — this means the proposed design has a known systemic weakness that cannot be fixed without reworking it; a human architect must decide whether to fix the design or accept the risk explicitly.
- The proposal changes how the system handles authentication, authorization, session state, or regulated data — these areas have correctness requirements that cannot be verified from a design document alone; require a security specialist's review in addition to this architecture review.
- The Alternatives section reveals an option that was not considered and that has a materially better risk profile — do not proceed with the original design until the team has explicitly evaluated and rejected the overlooked alternative.
- The Questions for the team section contains an unanswered question about a point of no return — a migration, a protocol version, a data format, or a contract commitment that cannot be changed after release — do not proceed until that question is answered.
- The review subject crosses organizational or team ownership boundaries (e.g., a change that requires coordination with another team's service) — decisions of this scope require synchronous human alignment, not just a document review.
