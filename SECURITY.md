# Security policy

Report a vulnerability privately: open this repository's **Security** tab and choose
**Report a vulnerability**. Please do not open a public issue for it.

In scope: the installer (`tools/install-overlay.sh`), the report renderer
(`starter/tools/render_report.py`), the commit guard (`starter/.githooks/pre-commit`), and any
instruction in `starter/` that could lead an AI assistant to expose a secret or run a command
nobody reviewed.

Out of scope: the assistants themselves (Claude Code, Codex, Copilot); report those to their
vendors.

Only the latest release gets fixes. This is a one-maintainer project, and replies are best
effort.
