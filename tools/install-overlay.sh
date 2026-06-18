#!/usr/bin/env bash
# install-overlay.sh — copy the starter/ overlay into a target git project.
# Convenience only; copying starter/ by hand is equally valid (see starter/SETUP.md).
set -euo pipefail
target="${1:-}"
[ -z "$target" ] && { echo "usage: tools/install-overlay.sh <target-project-dir>" >&2; exit 2; }
[ -d "$target/.git" ] || { echo "error: $target is not a git repo root" >&2; exit 3; }
src="$(cd "$(dirname "$0")/.." && pwd)/starter"
cp -Rn "$src/." "$target/"   # -n: never clobber existing adopter files; copies dotfiles via /.
echo "Copied overlay into $target"
echo "Next: cd $target && git config core.hooksPath .githooks  (then append gitignore-additions.txt)"
