# Task Packs

Task packs are structured, tool-neutral markdown files that a developer copy-pastes into any AI chat or tool to perform a common development task safely and consistently. Each pack follows the same 6-field schema so expectations are clear before the AI runs.

Every pack is plain markdown — no plugin, extension, or vendor lock-in required. Copy the content, paste it into any AI interface, and fill in the placeholders.

---

## Pack Schema

Each pack contains exactly these six sections in order.

### 1. Inputs

What the developer must supply before running the pack. Examples: a file path, a function name, a commit range, a description of the change. The pack will not work without these — they are listed explicitly so nothing is forgotten.

### 2. Required context

What the AI needs to see to do the work well. This may be different from the raw inputs. Examples: the full file, related tests, the error message, the API contract. The pack specifies exactly what to paste or attach so the AI has enough context without being flooded with irrelevant material.

### 3. Prompt

The instruction to the AI. Written to be precise and bounded — it tells the AI what to do, what format to use, and what not to do. Placeholders are marked with `{{ }}`. The prompt is the core of the pack and is not changed by the developer; only the placeholders are filled in.

### 4. Expected output

A description of what a correct AI response looks like. Gives the developer a target to evaluate against before accepting the output. Includes format, length, and any key content that must be present.

### 5. Verification steps

Concrete checks the developer runs after receiving the AI output. These are manual or automated steps — run the tests, review the diff, lint the file, check that the output compiles. The pack does not trust the AI; it requires a human gate before the output is used.

### 6. Escalation triggers

Conditions under which the developer should stop, discard the AI output, and handle the task manually or escalate to a senior reviewer. Examples: the output changes logic in an unrelated area, the AI flags uncertainty, tests fail after applying the output, the change touches a security boundary. These triggers define the limit of safe AI-assisted execution for this task type.

---

## Tiers

### Core

Six packs covering the everyday, low-risk operations that make up most development work. Suitable for use without extra review ceremony. Changes are bounded and reversible, and the verification steps are fast.

### Advanced

Ten packs for complex or higher-risk work: feature planning, building a change test-first, frontend design, platform audits, merged-work closure, security checks, API design, performance optimization, architecture review, and documentation writing. These packs include more detailed escalation triggers and expect slower, more deliberate review by the developer before any output is applied.

Advanced packs are still tool-neutral and copy-pasteable, but the tasks they cover warrant more caution — read the escalation triggers section carefully before using them.

---

## Pack Index

| Tier | Pack file | Purpose |
|------|-----------|---------|
| core | `core/explain-code.md` | Get a plain-language explanation of a code block or file |
| core | `core/debug.md` | Diagnose and locate the cause of a specific bug or error |
| core | `core/write-tests.md` | Generate unit tests for an existing function or module |
| core | `core/code-review.md` | Review a diff or file for correctness and clarity issues |
| core | `core/refactor.md` | Refactor a code block without changing external behavior |
| core | `core/commit-message.md` | Write a conventional commit message from a staged diff |
| advanced | `advanced/plan-feature.md` | Break a feature request into a scoped implementation plan |
| advanced | `advanced/build.md` | Take a request to a tested change by a short or a durable path |
| advanced | `advanced/frontend-design.md` | Build product-specific, accessible frontend UI using existing primitives |
| advanced | `advanced/platform-audit.md` | Produce an evidence-backed map of platform architecture and gaps |
| advanced | `advanced/close-merged-work.md` | Verify a merge, Agentflow proof, tracker closure, and remaining handoff |
| advanced | `advanced/security-check.md` | Audit code for common security vulnerabilities |
| advanced | `advanced/design-api.md` | Draft an API contract (endpoints, payloads, error codes) |
| advanced | `advanced/optimize-performance.md` | Identify and address performance bottlenecks in code |
| advanced | `advanced/architecture-review.md` | Evaluate a design or module structure for systemic risks |
| advanced | `advanced/write-docs.md` | Write developer-facing documentation for a module or API |

---

## Usage

1. Open the pack file for your task.
2. Read the **Inputs** and **Required context** sections and gather what is listed.
3. Fill in all `{{ }}` placeholders in the **Prompt** section.
4. Paste the completed prompt (and any required context) into any AI chat or tool.
5. Compare the response against **Expected output**.
6. Run every check in **Verification steps** before using the output.
7. If any **Escalation trigger** fires, stop and handle the task without AI assistance.
