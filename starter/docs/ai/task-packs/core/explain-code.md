# Pack: Explain Code

Use this pack when you need a plain-language explanation of a file or code snippet — what it does, how it works, and where the non-obvious risks are.

---

## Inputs

- **Target**: the file path or the snippet you want explained.
- **Scope**: specify whether you want a high-level summary, a line-by-line walkthrough, or both.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (sections 1–2 at minimum: project overview and architecture).
2. The full file or snippet to be explained. Do not truncate it — partial context produces partial explanations.

---

## Prompt

```
You are helping a developer understand existing code. Do not suggest changes.

Target: {{ file path or paste the snippet here }}

Using the project context provided, explain:
1. What this code does in plain language (one paragraph, no jargon).
2. How it works — walk through the key steps or logic in order.
3. Any non-obvious risks: data it reads, writes, or transmits; error paths that could silently fail; assumptions that could break under load or with unexpected input.

Format for your final response: start with the applicable Context gaps line described
under Expected output, then these three sections:
- Section 1: "What it does" — plain paragraph.
- Section 2: "How it works" — numbered steps.
- Section 3: "Key risks" — bullet list. If there are no risks worth noting, write "None identified."

Do not suggest refactors, improvements, or alternative approaches.
```

---

## Expected output

Start the final response with the wrapper's applicable context line. When its unreviewed
state applies, copy this plain-text prefix exactly, appending other gaps after it:

```text
Context gaps: project data sensitivity unreviewed; kit safeguards apply
```

An earlier progress message does not replace this final-response line. Put no heading,
preamble or announcement before it. Do not announce that you are about to explain.
Return only the applicable context line and the three sections below. If sensitivity is
answered or unknown, use the wrapper's corresponding rule instead. Below that line,
provide these three clearly labelled sections:

- **What it does**: one concise paragraph that a developer unfamiliar with this module could understand.
- **How it works**: a numbered step-by-step walkthrough matching the actual code logic.
- **Key risks**: a bullet list of non-obvious hazards — data exposure, silent failure modes, incorrect assumptions. Not style or performance opinions.

If the AI omits any section or conflates explanation with suggestions, ask it to re-run following the format above.

---

## Verification steps

1. Read the explanation alongside the actual code. Every claim in "How it works" should be traceable to a specific line or block.
2. Check that "Key risks" reflects the code as written, not hypothetical scenarios unrelated to this file.
3. If the explanation contradicts the code at any point, discard it and re-run with a more specific prompt.
4. If `docs/ai/PROJECT-CONTEXT.md` section 7 (data sensitivity) lists regulated data and this file touches any of it, verify the "Key risks" section calls that out explicitly.

---

## Escalation triggers

Stop and handle manually (or escalate to a senior reviewer) if:

- The code handles data types listed under sensitive paths in `docs/ai/ai-kit.yaml` and the explanation does not address that clearly — run the `advanced/security-check.md` pack on this file before proceeding.
- The AI states it cannot follow the logic or that the code is ambiguous — do not guess; ask the original author.
- The "Key risks" section is empty but the code touches authentication, authorization, encryption, or external I/O — treat this as a missed risk and review manually.
