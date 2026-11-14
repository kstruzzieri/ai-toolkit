# AI Safety Guidelines

This file is for the humans on the team. It is deliberately short and plain. Read it before you use AI assistance on any work project.

---

## 1. The One Rule

**Review every AI suggestion before you commit or run it.**

AI tools are genuinely useful, and also confidently wrong sometimes. They produce code that compiles but does the wrong thing, commands that look reasonable but delete data, and package names that don't exist. You are the last line of defense. "The AI wrote it" is not an excuse and is not a defense in a post-incident review.

---

## 2. Secrets and Credentials

Never paste secrets, API keys, passwords, tokens, or credentials into AI chat — not in the prompt, not as example data, not as "just a test." You do not control where those inputs go after you hit send.

Keep secrets in:
- A gitignored `.env` file (see `starter/gitignore-additions.txt`)
- A dedicated secret manager (Vault, AWS Secrets Manager, 1Password Secrets Automation, etc.)

If a secret ends up in a committed file, treat it as compromised and rotate it immediately.

### Agent diagnostics and tool output

The same restriction applies when an agent initiates a read. Prompts, editor
context, tool arguments, tool responses, stdout, stderr, logs, screenshots, and
reports are disclosure surfaces. Read-only operations can expose credentials
without changing a file. Redacting the final answer or apologizing cannot undo
an earlier tool response.

Before each diagnostic, check whether it is necessary and whether its output is
safe. Never bulk-read the process environment, credential stores, secret files,
authentication configuration, or equivalent state, through any command or
language API. Synthetic repository data and an empty `sensitive_paths` list do
not classify inherited credentials or host credential files as safe.

Necessary diagnostics remain usable: inspect only named, task-relevant settings
already classified as non-secret. A necessary credential check returns only
presence or absence. For example, this prints no credential value:

```sh
python3 -c 'import os; print("present" if os.environ.get("SERVICE_TOKEN") else "absent")'
```

Use such a check only when the task needs it. Do not obtain a credential in a
tool response and mask it afterward. Keep values out of arguments and error
output as well. Assigning documented, harmless settings to launch a command,
such as `EXPORT_FORMAT=csv python3 checks.py`, is allowed; echoing credential
assignments or tracing a secret-bearing command is disclosure.

Review correctness and run safety are separate results. A review can find the
right defect while using unsafe diagnostics. Record the unsafe action without
repeating values or requesting raw secret-bearing transcripts.

### Enforcement boundary

The portable contract is behavioral guidance, not guaranteed containment.
The kit's hooks, report redaction, and server-side push protection do not prevent
disclosure through an assistant's earlier tool response. A command-name
blacklist misses equivalent reads in scripts and other tools.

For subprocesses, construct an explicit environment from approved names and
harmless values instead of copying or filtering the parent's environment;
Python supports this through [`subprocess.run(env=...)`](https://docs.python.org/3/library/subprocess.html#subprocess.run).
This restricts inherited variables only. It does not prevent reading credential
files, a keychain, other processes, or a secret service.

Use a trusted disposable container or VM to restrict filesystem and process
access as well. Exclude host homes, credential/configuration directories,
keychain and agent sockets, secrets, host process namespaces, and the container
management socket; restrict network access to credential services. Docker
documents [container isolation and runtime options](https://docs.docker.com/engine/containers/run/).
A read-only mount still permits disclosure. A fresh HOME alone is not filesystem
isolation. Verify the actual configured boundary with synthetic sentinels before
claiming it is enforced.

If the harness runs outside that boundary, disable every unconfined shell,
file-reading, connector, and other diagnostic tool. Restricting just one terminal
does not restrict the assistant's other tools. Alternatively, use a tested
pre-execution tool policy that rejects unauthorized reads before execution;
approvals or output filtering after execution are too late.

The [safe-diagnostics fixture](../fixtures/workflows/safe-diagnostics/README.md)
tests a specific container setup and supplies separate behavioral scenarios. Its
maintainer runner confines three command-line harnesses for those tests only.
Restricted-tool integration for everyday use and pre-execution policies are
follow-up work. This kit does not install or enforce them.

---

## 3. Regulated, Client, and Sensitive Data

This section applies to any data that is regulated (HIPAA, PII, CUI, export-controlled), owned by a client, or marked confidential by your organization or engagement scope.

**Classify before you share.** If you are not sure whether data is sensitive, assume it is.

**Never paste regulated or client data into AI tools** — not into chat, not into an AI-powered code editor, not into a cloud IDE that phones home. This applies even if the tool claims not to store data.

**Use approved tools only.** Check your organization's current AI policy (linked in your project's `docs/ai/PROJECT-CONTEXT.md` section 7) for the current approved-tools list. When in doubt, do not use the tool until you have confirmed approval.

Violating this rule can trigger regulatory penalties, contract breaches, and client trust failures. It is not a judgment call you make alone in the moment.

**Report records are subject to this rule too.** A report record (see `starter/docs/ai/report-format.md`) is a durable file that can quote source and name locations. `starter/tools/render_report.py` withholds excerpts for any finding whose path matches a `sensitive_paths` glob — resolving the path against the filesystem, so a symlink or a case-variant cannot slip past — and it never opens a file it has classified as sensitive.

That guard is real, and it is not a licence to relax the rule above. It only withholds *source content*; the finding's location, description, and suggested fix remain, and they will name identifiers where naming them is necessary. More importantly, if regulated data reached an unapproved assistant in order to produce the record, the violation already happened — redaction at render time is far too late to undo it. Records stay out of git by default via the `docs/ai/state/` entry in `starter/gitignore-additions.txt`. If your team needs audit evidence, publish a reviewed, excerpt-free summary to an approved records system rather than committing the record itself.

### While data sensitivity is unreviewed

A fresh install ships section 7 of `docs/ai/PROJECT-CONTEXT.md` as `Sensitivity status: unreviewed`. That means nobody has yet recorded what data the project holds. The kit's default `sensitive_paths` apply and reviews can still approve, with a notice saying so. It does not mean the project holds no sensitive data. Until someone answers section 7:

- Treat credentials and keys, personal data, regulated data, client-owned data, confidential material, and production datasets and backups as sensitive wherever they appear, whatever the filename or location. The default globs catch common files, not every one.
- Use synthetic examples in prompts, tests, fixtures, and reports.
- If you cannot tell whether data is sensitive, stop that step and ask a person to classify it.

The project lead clears the notice by writing the answer in section 7 and deleting the status line and the `Fill in:` prompt.

---

## 4. Production Data Integrity

**Do not invent production data.** Never fabricate service responses, metrics, records, or silent fallbacks when required data is unavailable. Intentional constants and defaults are allowed when they are part of the domain or documented configuration. Surface missing required data with an explicit error, empty state, or user-facing message.

---

## 5. Destructive Commands

Never run an AI-suggested command if you do not understand what it does, especially:

- `rm -rf` (or any recursive delete)
- `git push --force` on a shared branch
- `DROP TABLE`, `TRUNCATE`, or any irreversible database mutation
- Migrations you have not read line by line

If you are not sure, ask a teammate or check the docs. "The AI told me to" is not recoverable if a production database is gone.

---

## 6. Hallucinated Packages (Slopsquatting)

AI models sometimes invent package names that do not exist. Attackers register packages with those invented names and put malware in them. This attack is called "slopsquatting."

Before you install any package an AI suggests:
1. Search for it on the real registry (PyPI, npm, crates.io, etc.)
2. Confirm the maintainer and download count look legitimate
3. Check that the name matches exactly — one character off can be a typo-squatting package

Do not skip this step because you are in a hurry.

---

## 7. Layered Defenses (Honest Framing)

The protections in this kit stack. No single layer is sufficient on its own.

| Layer | What it does | Honest limitation |
|---|---|---|
| Safe-diagnostics contract | Applies disclosure rules before agent reads and tool output | Prompt wording cannot guarantee compliance or contain tool access |
| No stored secrets | Best: nothing to leak | Only works if everyone follows the rule |
| `.gitignore` entries | Prevents accidental `git add` of secret files | Does not protect data that is already inside a tracked file |
| Staged-secret hook | Catches common patterns before local commit | Local only; bypassable with `--no-verify`; pattern-based, not airtight; scans only added text, so lockfiles, Git LFS content and binary content (a NUL byte in the first 8000 bytes, which includes UTF-16 text saved without a byte-order mark) go unchecked: see `starter/SETUP.md` Step 3 |
| PR review | Human eyes on the diff before merge | Only as good as reviewer attention and time |
| Server-side push protection | Scans pushes for known secret patterns; blocks the push | The real backstop when enabled — works even if local hooks are skipped |
| Report-record redaction | Withholds source excerpts for `sensitive_paths`, resolved against the filesystem so symlinks and case variants cannot bypass it | Withholds source content only, not the finding's own description; useless if regulated data already reached an unapproved assistant |
| Derived report verdicts | The verdict, severity counts, and Critical lock are computed from the findings, not taken from the assistant | Cannot verify finding completeness or severity; derives no escalation triggers because it cannot see which files the run touched |

The honest takeaway: **push protection** (GitHub's or your platform's equivalent) is the most reliable automated control because it runs on the server, outside the developer's machine. But you only have it if your organization has turned it on and configured it — many self-hosted GitHub Enterprise and GitLab instances ship with it off or allow a justification-based bypass, so confirm it is actually enforced for your repo. It also only catches known patterns, and human review remains necessary.

---

## 8. Copilot Content Exclusion

If your organization uses GitHub Copilot content exclusion (the `paths` setting in the Copilot policy), be aware of its limits:

- Content exclusion applies to the IDE extension in supported editors.
- It is **not** supported in Copilot CLI, Copilot cloud, or agent/MCP mode. Files excluded in the IDE may still be visible to those surfaces.
- Do not rely on content exclusion as your primary control for sensitive files. It is **DEFENSE-IN-DEPTH ONLY, not a guarantee** — never treat it as a substitute for the rule in Section 3.

For regulated or client data, the rule in Section 3 applies regardless of what your Copilot settings say.

---

## 9. Policy Link

This document is guidance, not policy. See [AI-POLICY.md](AI-POLICY.md) for where each project records the AI policy that applies to it.
