# Context Is King

The quality of AI output is bounded by the quality of the context it receives.
A model given no project context will produce generic output. A model given wrong
context will produce confidently wrong output. A model given accurate, complete
context will produce output that fits the actual codebase, respects actual
constraints, and flags actual risks.

Context is not a nice-to-have. It is the primary lever.

---

## What Good Context Contains

The `starter/docs/ai/PROJECT-CONTEXT.md` template is organized in the order that
prevents common omissions. Each section maps to a category of AI output quality
or risk:

| Section | Why it matters |
|---------|----------------|
| **1. Project overview** | Frames scope so the model does not invent features or audiences |
| **2. Architecture** | Prevents suggestions that violate module boundaries or ignore existing components |
| **3. Build / run commands** | Lets the model give runnable instructions; avoids hallucinated flags and missing steps |
| **4. Test flow** | Aligns the model with your definition of "done" and "green" |
| **5. Conventions** | Prevents naming and structure suggestions that do not match the codebase |
| **6. Code standards** | Keeps generated code aligned with enforced lint and type rules |
| **7. Data sensitivity** | The most critical section — tells the model what it must never access, generate, or transmit |
| **8. Gotchas** | Prevents the model from suggesting things that have already burned the team |

Section 7 (data sensitivity) is marked REQUIRED in the template for a reason. It ships
as `Sensitivity status: unreviewed`: the kit's protective defaults apply, reviews can
approve when no other gate blocks, with a notice that nobody has assessed the project's
data. Every workflow is instructed to say so in chat; check model output for compliance.
That is a stated baseline, not a considered answer. Replace it with an explicit one,
even if the answer is "no regulated data present." Blank, or the prompt left alone with no
status line, is worse: reviewers cannot tell whether the question was considered, and
reports block.

---

## Context Rot

A context file that was accurate at project start drifts over time. The model continues
to reason from the old facts, producing output that fits a project that no longer exists.

Signs of context rot:
- The context names a module that was deleted or renamed.
- The build command no longer works as written.
- The sensitive paths list does not include a new data category added since setup.

Update `PROJECT-CONTEXT.md` as part of normal project maintenance — when the stack
changes, when a new data category is introduced, when a module is restructured.
Context rot is the most common cause of AI output that is bafflingly wrong despite
the model working correctly.

---

## The Contract + Adapter Pattern

This kit separates context from tool configuration using a contract-and-adapter model:

**The contract** is `docs/ai/PROJECT-CONTEXT.md` — one file, tool-neutral, filled in
by the team. It describes the project, not any AI tool.

**Adapters** are thin, generated files that each tool reads at startup:
- `.github/copilot-instructions.md` — GitHub Copilot
- `CLAUDE.md` — Anthropic Claude Code
- `AGENTS.md` — OpenAI Codex / Agents
- `GEMINI.md` — Google Gemini CLI

Each adapter is essentially a header plus the contract content. Adapters are generated
by `tools/generate-context.sh` and should not be edited by hand — they are disposable.

The practical consequence: the team maintains one file instead of four. When the project
changes, one update regenerates all adapters. When the team switches or adds tools,
the contract does not change — only a new thin adapter is generated.

This is why no tool is named in the kit's main documentation: the architecture is
designed so that the choice of AI tool is a one-command swap, not a content decision.
