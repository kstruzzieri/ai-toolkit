"""Enables `python -m ai_review --depth=auto`.

The thin compatibility wrapper at `templates/scripts/ai-review.py` and adopter
installations at `.github/scripts/ai-review.py` import `ai_review.cli.main`
directly; this module exists so `python -m ai_review ...` also works.
"""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
