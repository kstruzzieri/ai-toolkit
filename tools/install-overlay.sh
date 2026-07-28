#!/usr/bin/env bash
# install-overlay.sh — copy the starter/ overlay into a target git project.
# Convenience only; copying starter/ by hand is equally valid (see starter/SETUP.md).
set -euo pipefail
target="${1:-}"
[ -z "$target" ] && { echo "usage: tools/install-overlay.sh <target-project-dir>" >&2; exit 2; }

# rev-parse, not `[ -d "$target/.git" ]`: in a linked worktree or a submodule
# .git is a FILE holding a gitdir: pointer, so the old directory test rejected
# both outright even though they are perfectly valid install targets.
target_root=$(git -C "$target" rev-parse --show-toplevel 2>/dev/null) || {
  echo "error: $target is not inside a git repo" >&2
  exit 3
}
if [ "$(cd "$target" && pwd -P)" != "$(cd "$target_root" && pwd -P)" ]; then
  echo "error: $target is not the repo root (root is $target_root)" >&2
  exit 3
fi
target=$(cd "$target" && pwd -P)

repo_root=$(cd "$(dirname "$0")/.." && pwd -P)
source_root=$(git -C "$repo_root" rev-parse --show-toplevel 2>/dev/null) || {
  echo "error: source must be a Git checkout root: $repo_root" >&2
  echo "       From an archive, copy starter/ directly (see starter/SETUP.md)." >&2
  exit 4
}
if [ "$(cd "$source_root" && pwd -P)" != "$repo_root" ]; then
  echo "error: source must be a Git checkout root: $repo_root" >&2
  echo "       Found enclosing repo: $source_root" >&2
  exit 4
fi
git -C "$repo_root" ls-files --error-unmatch starter/SETUP.md >/dev/null 2>&1 || {
  echo "error: source must be the ai-toolkit checkout with a tracked starter/ overlay" >&2
  exit 4
}

# Copy tracked files only. `cp -R starter/.` also ships whatever untracked build
# junk happens to be sitting there -- tools/__pycache__/*.pyc, .DS_Store -- into
# the adopter's project, where it lands in their first commit.
copied=0
skipped_count=0
skipped_list=""
while IFS= read -r -d '' tracked; do
  rel=${tracked#starter/}
  dest="$target/$rel"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    skipped_list="$skipped_list  $rel
"
    skipped_count=$((skipped_count + 1))
    continue
  fi
  parent=$(dirname "$dest")
  probe=$parent
  while [ "$probe" != "$target" ]; do
    if [ -L "$probe" ]; then
      echo "error: symlinked destination directory for $rel: $probe" >&2
      exit 5
    fi
    probe=$(dirname "$probe")
  done
  mkdir -p "$parent"
  cp -p "$repo_root/$tracked" "$dest"   # -p keeps .githooks/pre-commit executable
  copied=$((copied + 1))
done < <(git -C "$repo_root" ls-files -z -- starter/)

echo "Copied $copied overlay file(s) into $target"

# Collisions were previously silent. The likeliest one is an existing
# .github/copilot-instructions.md, which leaves a Copilot team with the /ai-*
# prompt files and no instructions index behind them -- and no way to know.
if [ "$skipped_count" -gt 0 ]; then
  echo "Left $skipped_count existing file(s) untouched; the overlay version was NOT installed:"
  printf '%s' "$skipped_list"
  echo "Compare each against $repo_root/starter/ and merge by hand if you want the kit's version."
fi

echo
# This step used to print unconditionally, telling teams already on husky or
# pre-commit to overwrite the hook path their whole toolchain depends on.
existing_hooks=$(git -C "$target" config --get core.hooksPath || true)
if [ -n "$existing_hooks" ] && [ "$existing_hooks" != ".githooks" ]; then
  echo "warning: $target already sets core.hooksPath=$existing_hooks"
  echo "         Pointing it at .githooks would disable that toolchain. Either call"
  echo "         .githooks/pre-commit from your existing hook, or skip the commit guard."
else
  echo "Next: cd $target && git config core.hooksPath .githooks"
fi
echo "Then: cd $target && cat gitignore-additions.txt >> .gitignore"
