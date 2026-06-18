#!/usr/bin/env python3
"""Thin compatibility wrapper for the `ai_review` package.

The depth-aware multi-pass review driver lives in the `ai_review/` package
alongside this file. This wrapper preserves the existing invocation:

    python .github/scripts/ai-review.py --depth=auto

Equivalent: `python -m ai_review --depth=auto` (run from the directory that
contains the package).

A.4 installs both this file and the `ai_review/` package into adopter
projects at `.github/scripts/`.
"""

from __future__ import annotations

import sys
from pathlib import Path

# When invoked directly as `python .github/scripts/ai-review.py`, the script
# directory isn't on sys.path. Add it so `import ai_review` resolves to the
# sibling package without requiring adopters to set PYTHONPATH.
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from ai_review.cli import main  # noqa: E402  (sys.path modification must precede import)

if __name__ == "__main__":
    sys.exit(main())
