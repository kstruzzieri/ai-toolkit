# Review Rubric

This rubric governs all AI-assisted reviews in this kit — both core and deep. Reviewers (human and AI) use the same severity definitions and finding shape so that findings are comparable across reviews and unambiguous at merge time.

---

## Severity Definitions

**Critical**
Exploitable without authentication, or direct exposure of regulated or client-owned data, or a complete bypass of an access control. Work stops immediately on a Critical. Do not merge, do not continue the review session, and do not attempt to remediate with AI assistance alone. Escalate to a human with the appropriate expertise before any further action.

**High**
Requires a specific precondition (authentication, a role, a timing window) but carries significant impact: data loss, privilege escalation, service disruption, or irreversible state change. High findings block merge. Remediate and re-run the review before proceeding.

When ordinary supported input silently corrupts records used for transfer or recovery, assess the impact on the receiving system. Losing required record or field boundaries in normal use is a High data-integrity failure. A cosmetic difference that preserves the data does not meet that threshold.

**Medium**
Exploitable under specific conditions with moderate impact, or a pattern that raises the probability of a higher-severity issue in a future change. Medium findings do not block merge but must be tracked and resolved in a follow-up. They are not optional — document your acceptance rationale if you choose to defer.

**Low**
A defense-in-depth concern with low standalone probability or impact. Low findings are informational. Address them when convenient; note them if you choose to leave them.

---

## Finding Shape

Every finding must include these four fields:

```
severity:        Critical | High | Medium | Low
location:        file path and line number or function/symbol name
why_it_matters:  one or two sentences in plain language explaining the consequence
                 if this issue is present or exploited — avoid jargon
suggested_fix:   a concrete, actionable remediation in one sentence
```

Use this shape consistently whether you are reporting findings from a core review, a deep review, or the security sub-pass. Plain language in `why_it_matters` is required — a reader should be able to understand the risk without specialized background.

---

## Gate Guidance

Apply these gates at merge time based on the findings list from the completed review:

| Severity present | Gate action |
|---|---|
| Critical | Block. Do not merge. Escalate immediately. |
| High | Block. Remediate, re-run the review, confirm resolution before merge. |
| Medium | Warn. Track the finding. Document rationale if deferred. Do not silently discard. |
| Low | Inform. No merge block. Address when convenient. |

"No findings" is a valid outcome. State it explicitly rather than returning an empty list — an explicit statement is easier to audit than an absence.

When the reviewer (AI or human) cannot determine whether a finding applies due to missing context, treat it as a block: fill the context gap and re-run rather than assuming clear.

The same applies before a concern becomes a confirmed finding, and when a required check
cannot be completed. Name the concrete concern or check and what information is missing.
An unfilled template or absent optional specification alone does not block; disclose the
limitation. Do not mark an unresolved applicable check NOT_APPLICABLE. Unanswered data
sensitivity remains blocking under the core review's Report record rules.
