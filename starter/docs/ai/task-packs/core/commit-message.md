# Pack: Commit Message

Use this pack to generate a conventional, no-emoji commit message from a staged diff. Fast, low-risk, and repeatable.

---

## Inputs

- **Staged diff**: the output of `git diff --cached`. Run this command and paste the full output. Do not summarize or truncate it.

---

## Required context

No additional context files are required for this pack. The diff is sufficient. If your project has a specific commit message convention (e.g., a required ticket prefix, a scope list), paste that convention as a note before the prompt.

---

## Prompt

```
Write a conventional commit message for the following staged diff.

Rules:
- Format: `<type>(<scope>): <short description>`
- Types: feat, fix, refactor, test, docs, chore, perf, ci, build, revert.
- Scope: the module, package, or directory most affected (omit if the change spans the whole project).
- Short description: imperative mood, present tense, lowercase, no period at the end, under 72 characters total for the subject line.
- Body (optional): if the change needs more than one sentence to explain, add a blank line after the subject and write one short paragraph. Explain the "why," not the "what" (the diff shows the what).
- No emojis anywhere in the message.
- Do not include "Co-Authored-By" or any trailer unless the diff shows a co-author was involved.

Diff:
{{ paste the output of `git diff --cached` here }}

Output only the commit message. No explanation, no alternatives.
```

---

## Expected output

A single commit message with:

- A subject line in the format `type(scope): description` or `type: description`, under 72 characters.
- An optional body paragraph if the change warrants explanation.
- No emojis, no bullet points, no markdown formatting, no trailing period on the subject line.

If the AI returns multiple options, pick one and use it — do not blend them.

---

## Verification steps

1. Read the subject line. Confirm it matches the actual change: the type is correct, the scope names the right module, the description is accurate.
2. If your project requires a ticket or issue prefix (e.g., `PROJ-123`), add it manually before running `git commit`. The AI does not know your ticket numbers.
3. Check the body (if present): it should explain intent or context, not restate the diff.
4. Confirm no emojis are present.
5. Run `git log --oneline -5` after committing to verify the message looks consistent with recent commits in the repo.

---

## Escalation triggers

This pack has no escalation triggers. Commit message generation is low-risk and fully reversible with `git commit --amend` before the commit is pushed. If the generated message is wrong, amend it manually — there is no scenario that requires stopping or escalating.
