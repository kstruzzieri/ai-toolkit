# Shared Development Principles (source excerpt)

Prose excerpt of the maintainer's shared Development Principles, captured on
2026-11-15. The original rule numbers and wording below are retained; code examples,
project-specific guidance, and language-specific conventions are omitted.

This is source reference material. ENG-01 to ENG-08 in
`starter/docs/ai/standards.md` are the portable adaptation.

---

## 1. No Silent Fallbacks

Never silently substitute a default when invalid input is provided. If a caller passes bad config, return an error — don't "fix" it for them.

**Defaults are fine when documented and intentional** (e.g., `WithBaseURL` option pattern). The rule is about *invalid* input being silently corrected.

## 2. No Hardcoded / Placeholder / Fallback / Mock / Fake / Temp Data

All values must be dynamically derived. If data cannot be obtained, the user must be notified — not shown fake data.

- No `"placeholder"`, `"TODO"`, `"example.com"`, `"test"` values in production code
- No hardcoded sample data that masquerades as real data
- No fallback strings like `"Unknown"` or `"N/A"` — if a value is unavailable, say so explicitly
- Mock/fake data belongs **only** in test files (`*_test.go`, `*.test.ts`, `*.test.tsx`)

## 3. Validate Inputs at Boundaries

Every public function/method should validate its inputs before doing work. Fail fast with clear messages.

**What to validate:**

- Required fields are present and non-empty
- Numeric ranges are sane (no negative sizes, no zero dimensions)
- Slices that must match in length actually do
- Enum-like values are within expected set
- Context is not already cancelled (for expensive operations)

## 4. Never Swallow Errors

Every error must either be handled, propagated, or reported. Never discard errors silently.

## 5. Error Messages Tell You What Went Wrong

Error messages must include:

- **What** failed (the operation)
- **Why** it failed (the specific problem)
- **Context** to locate the issue (IDs, file paths, indices)

## 6. Dynamic Over Static

Prefer runtime derivation over compile-time constants for anything that could change:

- **Language detection** from file extension, not hardcoded mappings (extend the mapping, don't hardcode per-file)
- **Configuration** from environment, files, or user input — not buried in source
- **Feature detection** over version checks (is Ollama running? Can it embed? — not "assume yes")

## 7. Graceful Degradation ≠ Silent Failure

It's fine for features to degrade when dependencies are unavailable. But the user must know:

## 8. Tests Use Real Patterns, Not Toy Data

Test data should resemble real-world inputs:

- Code chunker tests use actual Go/Python/TypeScript files, not `"hello world"`
- Vector store tests use realistic embedding dimensions (768, not 3)
- HTTP mock servers return properly structured responses matching the real API

Test files are the **only** place mock/fake/sample data belongs.

## 9. One Source of Truth

Don't duplicate logic. If language detection exists in one place, import it — don't rewrite it in another file.

## 10. Context and Cancellation

Every operation that does I/O or could take significant time must accept `context.Context` and respect cancellation:
