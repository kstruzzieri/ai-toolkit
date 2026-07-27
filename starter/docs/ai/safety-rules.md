# Safety Rules (portable contract)

This is the short-form safety contract referenced by task packs and review prompts in this kit. It mirrors the full guidance in `docs/SAFETY.md`. Keep this file in the project alongside `ai-kit.yaml`.

---

## Checklist (apply before every AI-assisted change)

- [ ] **Review before commit.** Read every AI-suggested change. AI is confidently wrong sometimes. You are responsible for what you commit.

- [ ] **No secrets in AI chat.** Never paste API keys, passwords, tokens, or credentials into an AI prompt or editor extension. Store secrets in a gitignored `.env` or a secret manager.

- [ ] **No regulated or client data in AI tools.** Classify data before sharing. Regulated data (PII, HIPAA, CUI, export-controlled) and client-owned data must not be pasted into AI tools. Use approved tools only. When in doubt, do not.

- [ ] **Understand destructive commands.** Before running `rm -rf`, force-push, `DROP TABLE`, or any migration, confirm you understand what it does. Never run one blindly because AI suggested it.

- [ ] **Verify every AI-suggested package.** Confirm the package exists on the official registry, has a legitimate maintainer, and that the name matches exactly. Hallucinated package names are an attack surface.

- [ ] **Do not invent production data.** Never fabricate service responses, metrics, records, or silent fallbacks when required data is unavailable. Intentional constants and defaults are allowed when they are part of the domain or documented configuration. Surface missing required data with an explicit error, empty state, or user-facing message.

---

## Escalate when

- The change touches paths listed in `sensitive_paths` in `ai-kit.yaml`
- The diff includes any pattern in `destructive_command_patterns`
- The change touches authentication, authorization, or cryptography
- You are unsure whether the data involved is regulated or client-owned

---

For the full guidance, including layered-defense details and the Copilot content-exclusion caveat, see `docs/SAFETY.md`. For the mandatory policy reference, see `docs/AI-POLICY.md`.
