# Standards (portable contract)

Engineering and agent-oversight rules for projects that use this kit. Each rule has a
stable ID, so a review finding, a plan, or a tool can cite it. Safety rules live in
`docs/ai/safety-rules.md` and are not repeated here. Rules for one project only, such as
language conventions or error-message prefixes, belong in section 6 of
`docs/ai/PROJECT-CONTEXT.md`.

IDs are permanent. A retired rule keeps its ID, marked **Retired** with the reason, and a
new rule takes the next free number. **Checked by** says what catches a break: *Review* (a
person or AI reviewer), a named tool, or *Project* (each project chooses how).

---

## Engineering (ENG)

**ENG-01 Validate at boundaries; reject invalid input.** Public functions check their
inputs before doing work and return an error for bad input instead of substituting a
default. Documented, intentional defaults are fine.
Why: a silent correction hides the caller's bug. Checked by: Review.

**ENG-02 Never swallow errors.** Handle, propagate with context, or report every error.
Logging an error and then returning success counts as swallowing it.
Why: the caller acts on a result that is not true. Checked by: Review.

**ENG-03 Errors say what, why, and where.** An error names the operation that failed, the
specific problem, and the IDs, paths, or indices needed to find it.
Why: "failed" costs the next person an investigation. Checked by: Review.

**ENG-04 Detect, don't assume.** Values that can change (configuration, available
features, what a dependency supports) are derived at run time from the environment, files,
or a probe, not from constants or version guesses.
Why: assumptions go stale without any error. Checked by: Review.

**ENG-05 Degrade visibly.** When a dependency is unavailable, a feature may switch off, but
the user is told what stopped and how to restore it.
Why: graceful degradation without notice is a silent failure. Checked by: Review.

**ENG-06 Realistic test data; fakes only in tests.** Tests use inputs shaped like real ones:
real files, realistic sizes, responses that match the real API. Mock and sample data live
only in test code, and production code never shows invented data
(`docs/ai/safety-rules.md`).
Why: toy data passes tests that real data fails. Checked by: Review.

**ENG-07 One source of truth.** Each piece of logic or fact has one home that everything
else imports or links to.
Why: a copy drifts, and a fix lands in one copy and misses the other. Checked by: Review.

**ENG-08 Long and I/O-bound work is cancellable.** Operations that wait on I/O or may run
long accept cancellation or a deadline and stop promptly when it fires.
Why: work nobody is waiting for still holds resources and locks. Checked by: Review.

---

## Agent oversight (AGT)

**AGT-01 Pick the format by its reader.** Instructions an agent acts on later: Markdown in
version control. Output a person reads: a rendered page or document. State passed between
tools or agents: structured data validated against a schema. Task state a person approves
and reads: Markdown in a documented format that tests check (AGT-03). Evidence:
append-only.
Why: each reader fails differently on the wrong format. Checked by: Review.

**AGT-02 Agent instructions are code.** Every file an agent loads as instructions
(`AGENTS.md`, `CLAUDE.md`, skills, task packs, this directory) is tracked in version
control and changes only through a reviewed diff. An ignored instruction file is a defect.
Task state (AGT-03) is not an instruction file.
Why: these files run later, often unattended, with the agent's tool access (OWASP
LLM01:2025, Prompt Injection). Checked by: the kit's installer, which names any installed
file Git ignores; then Review.

**AGT-03 Agent-written memory is reference, not instruction.** Notes an agent writes for
itself and reads in a later session (lessons files, memory stores) are reference data,
whether the agent searches for them or a tool injects them into a session or prompt:
labeled as reference, never given the authority of instructions. A note that should change
how agents work moves into an instruction file through a reviewed diff (AGT-02). Each note
records when it was written and what it came from, so a stale or wrong one can be found
and removed. Task state for one job (a work file, or a locked plan and its ledgers) is not
memory: it records what the person approved and where the job stands, is read only to
resume that job, and is deleted or archived when the job ends. It carries no authority
beyond the person's approval.
Why: a note loaded into every session is an instruction nobody approved, and one wrong or
injected note repeats in every later run (OWASP LLM01:2025, Prompt Injection). Checked by:
Project.

**AGT-04 Keep always-loaded context small.** Files loaded into every session state the
rules and point to detail elsewhere. Each project sets a byte budget for them.
Why: text too long to read is legible but not reviewed, and it crowds out the task's own
context. Checked by: Project.

**AGT-05 Keep evidence out of the agent's reach.** Logs, receipts, and proof hashes used to
judge an agent's work are produced or kept where that agent cannot change them: CI, a
server, or a signed store.
Why: in the METR incident, agents spoofed tool output in about 7% of reviewed transcripts
and tried to edit their own logs. Checked by: Project.

**AGT-06 The reviewer is not the author.** Agent work is reviewed by a person, a different
model, or a deterministic check, and the record names which.
Why: a model grading its own output shares its blind spots (the kit's `docs/PITFALLS.md`,
"Self-graded output"). Checked by: Review; `tools/render_report.py` derives a report's
verdict from its findings instead of accepting the stated one.

**AGT-07 Least agency.** An agent gets only the tools, data, and permissions its task
needs, and a person approves irreversible actions.
Why: excess permissions turn a model error or an injected instruction into real damage
(OWASP LLM06:2025, Excessive Agency). Checked by: Project.

**AGT-08 Pull request descriptions follow the repository's template.** An agent drafting
one uses the repository's own pull request template when it has one. Look at the root,
in `.github/`, and in `docs/` for a default template, such as `pull_request_template.md`
or `pull_request_template.txt`, matching filenames case-insensitively. Also look for
named templates in a `PULL_REQUEST_TEMPLATE/` directory in those locations. Use the kit's
example in `docs/ai/pr-template.md` if the repository has no template.
When the repository has both a default file and a directory, the agent uses the default
file unless the person names another. It fills every section or says why one is left out.
A body passed on the command line, as with `gh pr create --body`, skips the template,
so the agent applies it itself.
Why: the description is where a reviewer sees what was checked and what was not; one
shaped by whichever assistant drafted it hides the gaps. Checked by: Review.

---

## Sources

Checked 2026-11-12 unless noted.

- Shared Development Principles, the origin of ENG-01 to ENG-08: source excerpt captured
  2026-11-15 in the kit's `docs/DEVELOPMENT-PRINCIPLES.md`.
- METR, Hugging Face incident investigation report, August 2026 (checked 2026-11-04):
  https://metr.org/hugging-face-incident-report-aug-2026.pdf
- OWASP Top 10 for LLM Applications 2025: https://genai.owasp.org/llm-top-10/
