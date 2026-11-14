# Review Checklist

A short human checklist for manual review. This mirrors the dimensions in `core-review.md` so you can work through them yourself without an AI session — useful for quick changes, for verifying AI findings, or as a final check before merge.

Work through each item against the diff. Mark it PASS, FAIL, or N/A. A single FAIL at Critical or High severity blocks merge (see `review-rubric.md` for severity definitions and gate guidance).

---

## Stated Specification

- [ ] The change implements every supplied requirement and acceptance criterion.
- [ ] The change does not add unrelated behavior or omit required behavior.
- [ ] Missing specification context is reported instead of guessed.

## Documented Standards

- [ ] Applicable repository guidance and architecture decisions were read.
- [ ] Any reported standards violation cites the exact documented rule.
- [ ] Automated formatting, lint, and type-check output is left to those tools.

## Correctness

- [ ] The change does what the change summary says it does.
- [ ] Logic is correct: conditionals, branches, and loop bounds are right.
- [ ] Null and boundary conditions are handled (empty input, zero, max value, missing optional fields).
- [ ] No obvious off-by-one errors.

## Security

- [ ] No injection risk: queries, commands, and templates are parameterized or escaped, not concatenated.
- [ ] Authorization is enforced: callers cannot act on resources they do not own or have access to.
- [ ] No secrets in code, comments, or log statements.
- [ ] Data returned to callers does not exceed what is necessary (no leaking regulated fields, internal IDs, or stack traces).
- [ ] Paths touched by the change are checked against `docs/ai/ai-kit.yaml` `sensitive_paths`.

## Error Handling and Edge Cases

- [ ] Errors from external calls (network, database, filesystem) are handled explicitly — not swallowed silently.
- [ ] Error messages are safe to surface externally (no stack traces, no internal path names, no sensitive context).
- [ ] The change behaves correctly when called with zero, empty, or maximum-size inputs.

## Tests

- [ ] New behavior has tests.
- [ ] Tests cover at least one failure path, not only the happy path.
- [ ] If tests are absent, a reason is documented.

## Readability

- [ ] A reader unfamiliar with this code can understand what the change does without significant effort.
- [ ] Names (variables, functions, classes) reflect their purpose accurately.
- [ ] Complex logic has a brief comment explaining why, not just what.

## Obvious Performance

- [ ] No N+1 query or repeated expensive call inside a loop.
- [ ] No unbounded iteration over user-supplied input.
- [ ] No large resource loaded in a hot path where it could be loaded once.

---

## Final Gate

Review the severity of any FAIL items against `docs/ai/review/review-rubric.md`.

- Critical or High FAIL: do not merge. Remediate and re-check.
- Medium FAIL: track the issue. Document your rationale if you defer it.
- Low FAIL: note it. Address when convenient.
- Missing information prevents evaluating a concrete concern or completing a required check:
  do not merge; name the gap and resolve it. Do not mark an unresolved applicable check N/A.
- Unfilled templates alone do not block; disclose their limits. Apply the core review's
  data-sensitivity and review-escalator gates as well.
- All PASS or N/A, with no blocking gap or escalation: proceed to merge.
