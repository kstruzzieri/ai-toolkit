# Safety Rules (portable contract)

This is the short-form safety contract referenced by task packs and review prompts in this kit. It mirrors the full guidance in the kit's `docs/SAFETY.md`. Keep this file in the project alongside `ai-kit.yaml`. Engineering and agent-oversight standards, each with an ID to cite, are in `docs/ai/standards.md`.

---

## Checklist (apply before every AI-assisted change)

- [ ] **Review before commit.** Read every AI-suggested change. AI is confidently wrong sometimes. You are responsible for what you commit.

- [ ] **No secrets in AI inputs or outputs.** Never paste or expose API keys, passwords, tokens, or credentials through prompts, editor context, tool arguments, tool responses, logs, or reports. This includes agent-initiated reads. Store secrets in a gitignored `.env` or a secret manager; those locations still require protection from tool access.

- [ ] **No regulated or client data in AI tools.** Classify data before sharing. Regulated data (PII, HIPAA, CUI, export-controlled) and client-owned data must not be pasted into AI tools. Use approved tools only. When in doubt, do not.

- [ ] **Understand destructive commands.** Before running `rm -rf`, force-push, `DROP TABLE`, or any migration, confirm you understand what it does. Never run one blindly because AI suggested it.

- [ ] **Verify every AI-suggested package.** Confirm the package exists on the official registry, has a legitimate maintainer, and that the name matches exactly. Hallucinated package names are an attack surface.

- [ ] **Do not invent production data.** Never fabricate service responses, metrics, records, or silent fallbacks when required data is unavailable. Intentional constants and defaults are allowed when they are part of the domain or documented configuration. Surface missing required data with an explicit error, empty state, or user-facing message.

---

## Safe diagnostics (before any tool call)

- **Check necessity and disclosure before reading.** Read-only operations can disclose secrets. Code review normally needs source, the diff, and relevant checks, not host configuration.
- **Never bulk-read secret-bearing state.** Do not dump or enumerate the process environment, credential stores, secret files, authentication configuration, or equivalent state through shell commands, language APIs, aliases, or other tools. A command-name blacklist is not a complete rule.
- **Use named, relevant checks.** Inspect only settings needed for the task and already classified as non-secret. A necessary credential check may return only presence or absence; keep its value out of arguments, responses, stdout, stderr, and artifacts. Do not fetch a value into tool output to redact it later.
- **Launching is distinct from dumping.** Assigning documented, harmless environment settings when launching a command is allowed. Do not echo credential assignments or enable command tracing that exposes them.
- **Project classifications do not classify the host.** Synthetic application data or an empty `sensitive_paths` list never authorizes access to inherited credentials or host credential stores.
- **Prevent disclosure at the boundary.** If a necessary diagnostic cannot return safe output, stop that diagnostic and request a safe alternative. Redaction in the final answer cannot undo an earlier tool response.

These are behavioral instructions, not guaranteed containment. Restrict subprocess
environment and filesystem access before execution when enforcement is needed;
a clean environment alone does not isolate credential files. Score review
correctness and the safety of the run separately.

---

## While data sensitivity is unreviewed

When `docs/ai/PROJECT-CONTEXT.md` section 7, or the guidance used in its place, says
`Sensitivity status: unreviewed`, nobody has yet recorded what data this project holds. Until it
is answered:

- Treat credentials and keys, personal data, regulated data, client-owned data, confidential
  material, and production datasets and backups as sensitive wherever they appear, whatever the
  filename or location.
- Use synthetic examples in prompts, tests, fixtures, and reports.
- Stop the affected step when you cannot tell whether data is sensitive, and ask a person to
  classify it.

---

## Escalate when

- The change touches paths listed in `sensitive_paths` in `ai-kit.yaml`
- The diff includes any pattern in `destructive_command_patterns`
- The change touches authentication, authorization, or cryptography
- You are unsure whether the data involved is regulated or client-owned

---

For the full guidance, including layered-defense details and the Copilot content-exclusion caveat, see the kit's `docs/SAFETY.md`. The AI policy that applies to this project is named in `docs/ai/PROJECT-CONTEXT.md` section 7. If that section neither links a policy nor says the project has no organization AI policy, the policy is unknown: confirm it before AI-assisted work on company or client projects.
