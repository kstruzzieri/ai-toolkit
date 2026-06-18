# Pack: Security Check

Use this pack to run a deep security review of a diff, file, or module. This pack goes further than the core `code-review.md` pack: it focuses exclusively on security-relevant properties and uses a structured vulnerability taxonomy rather than a general-purpose checklist.

Run this pack before merging any change that touches authentication, authorization, input handling, secrets, cryptographic operations, data export, or any path listed in `docs/ai/ai-kit.yaml` `sensitive_paths`.

**Critical finding rule**: if the AI returns any finding tagged Critical, stop immediately. Do not apply the change, do not merge, and do not continue the review session. Escalate to a human with security expertise before any further action.

---

## Inputs

- **Target**: the diff or file to review. If reviewing a pull request, use the full diff from base to head — do not filter it.
- **Change summary**: one or two sentences describing what the change is supposed to do.
- **Data classification**: whether the change touches regulated, client-owned, or otherwise sensitive data. Check `docs/ai/PROJECT-CONTEXT.md` section 7 and the `sensitive_paths` list in `docs/ai/ai-kit.yaml` before answering.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The full contents of `docs/ai/PROJECT-CONTEXT.md` (all sections, especially sections 2, 7, and 8: architecture, data sensitivity, and known footguns). The AI must understand what regulated data exists and where before it can evaluate exposure risk.
2. The full contents of `docs/ai/ai-kit.yaml`. The AI must know your `sensitive_paths`, `destructive_command_patterns`, and `review_escalators` to apply them correctly.
3. The full diff or file under review. Do not summarize or abbreviate it.
4. If the change touches an authentication or authorization layer, paste the current implementation of that layer as well. Context-free review of auth changes produces unreliable results.
5. If the change involves external input (HTTP requests, file uploads, queue messages, CLI args), paste the schema or validation logic for that input.

---

## Prompt

```
You are performing a deep security review. You are not performing a general code review — focus only on security properties. Do not comment on style, naming, or performance.

Change summary: {{ one or two sentences }}

Data classification: {{ regulated / client-owned / internal / none — explain briefly }}

Using the project context, ai-kit.yaml, and the diff or file provided, evaluate the change against each of the following vulnerability categories. For each category, state whether the change is CLEAR, CONCERN, or FINDING, and explain in one sentence. If the category is not applicable to this change, state NOT_APPLICABLE.

Vulnerability categories:
1. Authorization: does the change enforce that the caller has permission to perform the action? Look for missing ownership checks, privilege escalation paths, and reliance on caller-supplied identity.
2. Injection: does the change construct queries, commands, or templates from user-supplied input without safe parameterization or escaping?
3. Secrets handling: does the change introduce, log, transmit, or store secrets (API keys, tokens, passwords, private keys) in a way that could expose them?
4. Cryptographic correctness: does the change use cryptographic primitives correctly — correct algorithm, key length, IV uniqueness, no homebrew implementations?
5. Data exposure: does the change include regulated or sensitive data in logs, error messages, API responses, or exported files in a way that exceeds what is necessary?
6. Input validation: does the change validate and bound all external input before use? Include file paths, sizes, types, and any parameter that flows from outside the trust boundary.
7. Dependency risk: does the change introduce a new dependency or update an existing one? If so, name it and flag whether it has known vulnerabilities or is sourced from an unusual registry.
8. Sensitive path exposure: does the change read, write, or derive output from any path that matches a sensitive_paths glob in docs/ai/ai-kit.yaml?

After the per-category evaluation, produce a findings list. Each finding must include:
- Severity: Critical | High | Medium | Low
- Category: the vulnerability category name from the list above
- Location: file name and line number or function name
- Description: what the vulnerability is, in two sentences or fewer
- Suggested fix: a concrete remediation, in one sentence

Severity definitions:
- Critical: exploitable without authentication, or direct exposure of regulated data, or complete bypass of an access control. Stop work immediately.
- High: requires authentication or a specific precondition, but the impact is significant data loss, privilege escalation, or service disruption.
- Medium: exploitable under specific conditions with moderate impact, or a pattern that makes higher-severity vulnerabilities likely.
- Low: defense-in-depth concern with low probability or impact on its own.

If no findings are present, say so explicitly. Do not pad the output with reassurances.
```

---

## Expected output

A per-category evaluation (CLEAR / CONCERN / FINDING / NOT_APPLICABLE with one-sentence explanation) followed by a findings list. Each finding has Severity, Category, Location, Description, and Suggested fix.

The output must end with one of:
- NO_CRITICAL_FINDINGS — all findings are High or below; the change may proceed through normal review.
- CRITICAL_FINDINGS_PRESENT — one or more Critical findings exist; stop all work and escalate.

If the AI does not include this terminal line, ask: "State NO_CRITICAL_FINDINGS or CRITICAL_FINDINGS_PRESENT before we continue."

---

## Verification steps

1. Read every finding against the actual code. Confirm the quoted location exists and the description is accurate. Dismiss findings that are demonstrably inapplicable — but document the dismissal reason for the record.
2. For each Critical or High finding, verify the described vulnerability manually by tracing the data or control flow path yourself — do not rely solely on the AI's analysis for high-severity issues.
3. For each Medium or Low finding, apply the suggested fix or create a tracked ticket. Do not silently discard Medium findings.
4. Confirm that every path the change touches is accounted for in `docs/ai/ai-kit.yaml` `sensitive_paths` if it handles regulated or client-owned data. If a path is missing from that list, add it before merging.
5. After applying fixes, re-run this pack on the updated diff. Only close the review when the re-run returns NO_CRITICAL_FINDINGS and all High findings are resolved or accepted with documented rationale.

---

## Escalation triggers

Stop immediately and escalate to a human with security expertise if:

- The AI returns CRITICAL_FINDINGS_PRESENT. Do not apply the change, do not continue the review session, and do not attempt to fix the Critical finding with AI assistance — Critical security issues require human analysis and sign-off.
- Any finding involves a path matched by `docs/ai/ai-kit.yaml` `sensitive_paths` or a `review_escalators` entry — these paths are designated for human review regardless of finding severity.
- The AI's authorization analysis returns CONCERN or FINDING — authorization logic is high-stakes and its correctness cannot be fully validated from a diff alone without runtime context.
- The change introduces a new dependency and the AI cannot confirm whether it is free of known vulnerabilities — resolve this with a dedicated dependency audit before merging.
- Any finding involves secrets handling or cryptographic correctness — these categories have irreversible consequences if wrong, and the cost of a human review is low relative to the risk.
- The AI states it cannot fully evaluate a category due to missing context — fill the context gap and re-run rather than assuming CLEAR.
