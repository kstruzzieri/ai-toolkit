# PROJECT-CONTEXT.md

<!-- This file is the central context contract for AI tools on this project.
     Fill in every section. Omitting a section degrades AI output quality and
     may expose regulated data. Sections are ordered to prevent common omissions.
     After filling this in, multi-tool users can run the kit's
     tools/generate-context.sh to regenerate context adapters (CLAUDE.md,
     AGENTS.md, GEMINI.md, .github/copilot-instructions.md) from this file.
     Single-tool Copilot users can instead edit .github/copilot-instructions.md
     directly.
     Note: tools/generate_invocations.py (which builds the /ai-* skill artifacts)
     is maintainer-side only. Adopters do not need to run it — the prebuilt
     artifacts are already present in starter/ and work on copy. -->


---

## 1. Project overview

<!-- Describe what this project does and who uses it. One short paragraph.
     Example: "A REST API that ingests field survey data and exposes it to
     internal GIS analysts. Used by ~20 staff; not customer-facing." -->

> **Fill in:** What does this project do? Who are its users or consumers?

---

## 2. Architecture

<!-- List the major components (services, packages, modules, external systems)
     and explain how they connect. A bullet list or short diagram is fine.
     Example:
       - `api/` — FastAPI service, receives POSTed payloads
       - `worker/` — Celery tasks, processes and stores records
       - PostgreSQL (RDS) — primary store
       - S3 — raw file archive -->

> **Fill in:** Major components and their relationships.

---

## 3. Build / run commands

<!-- Provide the exact commands to install dependencies, build, and run the
     project locally. Copy-pasteable. Also list any required env vars or
     secrets (names only — never values here).
     Example:
       ```
       uv sync
       cp .env.example .env   # set DATABASE_URL, AWS_PROFILE
       uv run uvicorn api.main:app --reload
       ``` -->

> **Fill in:** Install, build, and run commands. Required env var names.

---

## 4. Test flow

<!-- How do you run the test suite? What does "green" mean for this project?
     Include the exact command(s), any required setup, and the minimum bar
     for a passing state (e.g. "all unit tests pass; coverage >= 80%").
     Example:
       ```
       uv run pytest -q
       ```
       Green = zero failures, zero errors, coverage report emitted. -->

> **Fill in:** Test command(s) and definition of "green."

---

## 5. Conventions

<!-- Document the naming, directory structure, and style decisions that are
     specific to this project and not enforced by a linter.
     Examples: file naming patterns, module layout rules, commit message format,
     branch naming, PR size guidelines. -->

> **Fill in:** Project-specific naming and structural conventions.

---

## 6. Code standards

<!-- List the lint, format, and type-checking rules enforced by tooling.
     Name the tools and any non-default config files.
     Examples: ruff (ruff.toml), ESLint (.eslintrc.cjs), mypy (strict),
     Prettier (.prettierrc), tsc (tsconfig.json strict). -->

> **Fill in:** Tooling names, config file locations, and any critical rules.

---

## 7. Data sensitivity

<!-- REQUIRED. Identify what regulated, confidential, or client-owned data
     exists in this project and where it lives. State explicitly what AI tools
     must never read, generate, or transmit.

     The line `Sensitivity status: unreviewed` below marks this section as not yet
     answered. While it stands, review reports carry a notice and the safeguards
     configured in `docs/ai/ai-kit.yaml` (`sensitive_paths`, `review_escalators`)
     apply; a report does not establish that sensitive data is absent. Anything
     written inside a comment such as this one counts for nothing, so move your
     answer into the body below, then delete the status line and the prompt.

     Cross-reference `docs/ai/ai-kit.yaml` -> `sensitive_paths`: globs in that
     list are automatically flagged by review prompts. Add any paths here that
     need human-readable explanation beyond the glob.

     Draft answer to copy below and edit. Keep a line for each category that
     applies, and say where it lives:
       - Credentials and keys: <where they live, or write that the project holds no such data>
       - Personal data (PII): <where it lives>
       - Regulated data (HIPAA, CUI, export-controlled): <where it lives>
       - Client-owned data (survey data, licensed datasets): <where it lives>
       - Confidential material (proprietary algorithms, unreleased work): <where it lives>
       - Production datasets and backups: <where they live>
       AI tools must never read, generate, or transmit any of the above; use
       synthetic examples instead.
       AI policy: <link to the policy>, or write that the project has
       no organization policy.

     If no regulated data is present, state that explicitly so reviewers know
     the question was considered.

     Name the AI policy that governs AI use on this project. Link it rather
     than copying it, since policies change. If no organization policy
     applies, say that explicitly too. -->

Sensitivity status: unreviewed

> **Fill in:** What regulated or client data exists? Where does it live?
> What must AI tools never access or reproduce?
> Then list the matching paths in `docs/ai/ai-kit.yaml` `sensitive_paths`, or write here that this
> project holds no such data.
> Which AI policy applies to this project? Link it, or write here that the project has no
> organization AI policy.
> When this section is answered, delete the status line above and this prompt.

---

## 8. Gotchas / footguns

<!-- List any non-obvious hazards: commands that look safe but are destructive,
     environment quirks, migration steps that cannot be undone, third-party
     rate limits, known flaky tests, secrets rotation procedures, etc.
     A short bullet list is fine. -->

> **Fill in:** Known hazards, non-obvious behaviors, and things that have
> burned people before.
