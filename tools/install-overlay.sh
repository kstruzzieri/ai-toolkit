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

# Read the source identity before copying anything, so a checkout that cannot
# describe itself fails while the target is still untouched. These two name the
# nominal committed source only; the per-path blob OIDs below are hashed from
# the bytes that actually landed, which is what a dirty starter/ needs.
toolkit_commit=$(git -C "$repo_root" rev-parse HEAD 2>/dev/null) || {
  echo "error: source checkout has no commit to record as an install baseline" >&2
  exit 4
}
starter_tree=$(git -C "$repo_root" rev-parse HEAD:starter 2>/dev/null) || {
  echo "error: source HEAD carries no starter/ tree to record as an install baseline" >&2
  exit 4
}

# Writing through a symlinked destination directory lands overlay files outside
# the target repo entirely.
assert_unsymlinked_parents() {
  local rel=$1 probe
  probe=$(dirname "$target/$rel")
  while [ "$probe" != "$target" ]; do
    if [ -L "$probe" ]; then
      echo "error: symlinked destination directory for $rel: $probe" >&2
      exit 5
    fi
    probe=$(dirname "$probe")
  done
}

assert_regular_source() {
  local tracked=$1 probe
  case "$tracked" in
    *$'\t'*|*$'\n'*|*$'\r'*)
      echo "error: tracked overlay path cannot be represented in the install manifest: $tracked" >&2
      exit 7
      ;;
  esac
  probe=$(dirname "$repo_root/$tracked")
  while [ "$probe" != "$repo_root" ]; do
    if [ -L "$probe" ]; then
      echo "error: symlinked source directory for $tracked: $probe" >&2
      exit 7
    fi
    probe=$(dirname "$probe")
  done
  if [ -L "$repo_root/$tracked" ] || [ ! -f "$repo_root/$tracked" ]; then
    echo "error: tracked overlay path is not a regular file: $tracked" >&2
    exit 7
  fi
}

# The manifest is the baseline an in-place upgrade needs; nothing else can tell
# untouched kit content from an adopter edit. It lives outside docs/ai/state/ on
# purpose: that directory is ignored by the recommended gitignore-additions.txt,
# which would hide the manifest from git status and ordinary git add, and an
# ignored receipt does not survive a clone. See docs/DECISIONS.md.
manifest_rel="docs/ai/install-manifest.txt"
manifest="$target/$manifest_rel"
manifest_marker="# ai-toolkit overlay install manifest v1"
# Each entry comes from one repository, so all OIDs use its 40- or 64-hex format.
manifest_entry_re40='^(100644|100755) blob [0-9a-f]{40} [0-9a-f]{40} [0-9a-f]{40}'$'\t''.+$'
manifest_entry_re64='^(100644|100755) blob [0-9a-f]{64} [0-9a-f]{64} [0-9a-f]{64}'$'\t''.+$'

# Read and validate the existing manifest before copying anything, so a target
# this installer must not rewrite is refused while it is still untouched. A
# malformed baseline is worse than an absent one: an upgrade that misreads an
# entry as unchanged overwrites adopter work, so parsing fails closed.
assert_unsymlinked_parents "$manifest_rel"
old_entries=""
manifest_first=""
manifest_original_oid=""
if [ -f "$manifest" ]; then
  manifest_first=$(head -n 1 "$manifest")
  manifest_first=${manifest_first%$'\r'}
fi
if [ -L "$manifest" ] || { [ -e "$manifest" ] && [ ! -f "$manifest" ]; }; then
  manifest_is_foreign=yes
elif [ -f "$manifest" ] && [ "$manifest_first" != "$manifest_marker" ]; then
  manifest_is_foreign=yes
else
  manifest_is_foreign=no
fi
if [ "$manifest_is_foreign" = yes ]; then
  echo "error: $manifest_rel exists and was not written by this installer" >&2
  echo "       Move it aside; the install baseline must not be written over it." >&2
  exit 6
fi
if [ -f "$manifest" ]; then
  manifest_original_oid=$(git -C "$repo_root" hash-object --no-filters -- "$manifest")
  seen_manifest_entry=no
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    case $line in
      '')
        if [ "$seen_manifest_entry" = no ]; then continue; fi
        ;;
      '#'*)
        if [ "$seen_manifest_entry" = no ]; then continue; fi
        ;;
    esac
    entry_path=${line#*$'\t'}
    if [[ $line == \#* ]] ||
       [[ ! $line =~ $manifest_entry_re40 && ! $line =~ $manifest_entry_re64 ]] ||
       [[ $entry_path == *$'\t'* || $entry_path == *$'\r'* ]]; then
      echo "error: $manifest_rel has a malformed entry; refusing to rewrite it" >&2
      echo "         $line" >&2
      echo "       Restore it from version control or move it aside, then re-run." >&2
      exit 6
    fi
    seen_manifest_entry=yes
    old_entries="$old_entries$line
"
  done < "$manifest"
fi

# Validate the complete source before the first target mutation. Otherwise a
# later invalid path leaves earlier copies behind without manifest entries.
while IFS= read -r -d '' tracked; do
  assert_regular_source "$tracked"
done < <(git -C "$repo_root" ls-files -z -- starter/)

# Stage publications beside their destinations, then claim absent paths with a
# hard link. Unlike a check followed by cp or mv, link never replaces a path
# that appeared concurrently.
manifest_tmp=""
manifest_published=no
manifest_lock="$manifest.lock"
manifest_lock_held=no
manifest_claim=""
manifest_claimed=no
copy_tmp=""
created_rels=()
created_modes=()
created_oids=()
created_stages=()
cleanup_install() {
  local status=$? i rel dest stage expected_mode expected_oid actual_mode actual_oid rollback_claim
  trap - EXIT
  for ((i = 0; i < ${#created_rels[@]}; i++)); do
    rel=${created_rels[$i]}
    dest="$target/$rel"
    stage=${created_stages[$i]}
    if [ "$status" -ne 0 ] && [ "$manifest_published" != yes ]; then
      expected_mode=${created_modes[$i]}
      expected_oid=${created_oids[$i]}
      if [ -f "$dest" ] && [ ! -L "$dest" ]; then
        rollback_claim=$(mktemp "$dest.rollback.XXXXXX" 2>/dev/null || true)
        if [ -n "$rollback_claim" ] && mv "$dest" "$rollback_claim"; then
          if [ -x "$rollback_claim" ]; then actual_mode=100755; else actual_mode=100644; fi
          actual_oid=$(git -C "$repo_root" hash-object --no-filters -- "$rollback_claim" 2>/dev/null || true)
          if [ "$rollback_claim" -ef "$stage" ] &&
             [ "$actual_mode" = "$expected_mode" ] &&
             [ "$actual_oid" = "$expected_oid" ]; then
            rm -f -- "$rollback_claim" || true
          elif [ ! -e "$dest" ] && [ ! -L "$dest" ] &&
               [ -f "$rollback_claim" ] && [ ! -L "$rollback_claim" ] &&
               ln "$rollback_claim" "$dest"; then
            rm -f -- "$rollback_claim" || true
            echo "warning: leaving changed file from failed install without a baseline: $rel" >&2
          else
            echo "warning: preserving changed file from failed install at $rollback_claim" >&2
          fi
        else
          echo "warning: leaving changed file from failed install without a baseline: $rel" >&2
          [ -z "$rollback_claim" ] || rm -f -- "$rollback_claim" || true
        fi
      elif [ -e "$dest" ] || [ -L "$dest" ]; then
        echo "warning: leaving changed file from failed install without a baseline: $rel" >&2
      fi
    fi
    rm -f -- "$stage" || true
  done
  if [ "$manifest_claimed" = yes ]; then
    if [ "$manifest_published" = yes ]; then
      rm -f -- "$manifest_claim" || true
    elif [ ! -e "$manifest" ] && [ ! -L "$manifest" ] &&
         [ -f "$manifest_claim" ] && [ ! -L "$manifest_claim" ] &&
         ln "$manifest_claim" "$manifest"; then
      rm -f -- "$manifest_claim" || true
    else
      echo "warning: preserving the prior manifest at $manifest_claim" >&2
      manifest_claim=""
    fi
  fi
  [ -z "$copy_tmp" ] || rm -f -- "$copy_tmp"
  [ -z "$manifest_tmp" ] || rm -f -- "$manifest_tmp"
  [ -z "$manifest_claim" ] || rm -f -- "$manifest_claim"
  if [ "$manifest_lock_held" = yes ]; then
    rmdir "$manifest_lock" 2>/dev/null || true
  fi
  exit "$status"
}
trap cleanup_install EXIT
mkdir -p "$(dirname "$manifest")"
if ! mkdir "$manifest_lock"; then
  echo "error: another install or foreign path holds $manifest_rel.lock" >&2
  exit 6
fi
manifest_lock_held=yes
manifest_tmp=$(mktemp "$manifest.XXXXXX")
chmod 644 "$manifest_tmp"

# Copy tracked files only. `cp -R starter/.` also ships whatever untracked build
# junk happens to be sitting there -- tools/__pycache__/*.pyc, .DS_Store -- into
# the adopter's project, where it lands in their first commit.
copied=0
skipped_count=0
skipped_list=""
entries=""
installed=$'\n'
while IFS= read -r -d '' tracked; do
  rel=${tracked#starter/}
  dest="$target/$rel"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    skipped_list="$skipped_list  $rel
"
    skipped_count=$((skipped_count + 1))
    continue
  fi
  assert_unsymlinked_parents "$rel"
  # `blob` below is a literal, so regular-file-ness has to be a checked invariant
  # rather than an assumption: cp -p follows a symlink, which would both copy
  # content from wherever it points and record a mode the kit never intended.
  assert_regular_source "$tracked"
  mkdir -p "$(dirname "$dest")"
  copy_tmp=$(mktemp "$dest.XXXXXX")
  cp -p "$repo_root/$tracked" "$copy_tmp"   # -p keeps the hook executable
  if [ -x "$copy_tmp" ]; then mode=100755; else mode=100644; fi
  landed_oid=$(git -C "$repo_root" hash-object --no-filters -- "$copy_tmp")
  if ! ln "$copy_tmp" "$dest"; then
    rm -f -- "$copy_tmp"
    copy_tmp=""
    if [ -e "$dest" ] || [ -L "$dest" ]; then
      skipped_list="$skipped_list  $rel
"
      skipped_count=$((skipped_count + 1))
      continue
    fi
    echo "error: could not publish overlay file: $rel" >&2
    exit 8
  fi
  created_rels+=("$rel")
  created_modes+=("$mode")
  created_oids+=("$landed_oid")
  created_stages+=("$copy_tmp")
  copy_tmp=""
  copied=$((copied + 1))
  # The hard link publishes the exact staged inode whose raw bytes were hashed.
  entries="$entries$mode blob $landed_oid $toolkit_commit $starter_tree	$rel
"
  installed="$installed$rel"$'\n'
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

# Carry forward every entry this run did not rewrite. A re-run copies only the
# paths whose destination is absent, so a manifest built from this run alone
# would drop the baseline for everything installed earlier -- silently making
# those paths ineligible for a later in-place upgrade.
while IFS= read -r line; do
  [ -n "$line" ] || continue
  case "$installed" in *$'\n'"${line#*$'\t'}"$'\n'*) continue ;; esac
  entries="$entries$line
"
done <<< "$old_entries"

# mktemp, not "$manifest.tmp": a fixed temp path is an adopter path like any
# other, and redirecting into it would truncate their file or follow their
# symlink out of the repo -- the exact overwrite this installer refuses to do.
# Sort on the path field: sorting whole lines would order by mode first. The
# single tab is the only field separator, so no tracked overlay path may contain
# a tab or a newline.
{
  echo "$manifest_marker"
  echo "# AUTO-GENERATED by tools/install-overlay.sh -- do not edit by hand."
  echo "# Commit this file. It is the only baseline an upgrade can trust, and it"
  echo "# cannot be reconstructed from the installed files alone."
  echo "# <mode> <type> <blob-oid> <toolkit-commit> <starter-tree-oid><TAB><path>"
  printf '%s' "$entries" | LC_ALL=C sort -t$'\t' -k2,2
} > "$manifest_tmp"
if [ -z "$manifest_original_oid" ]; then
  if ! ln "$manifest_tmp" "$manifest"; then
    echo "error: $manifest_rel appeared during install; refusing to overwrite it" >&2
    exit 6
  fi
else
  manifest_claim=$(mktemp "$manifest.previous.XXXXXX")
  if ! mv "$manifest" "$manifest_claim"; then
    echo "error: $manifest_rel changed during install; refusing to overwrite it" >&2
    exit 6
  fi
  manifest_claimed=yes
  current_manifest_oid=""
  if [ -f "$manifest_claim" ] && [ ! -L "$manifest_claim" ]; then
    current_manifest_oid=$(git -C "$repo_root" hash-object --no-filters -- "$manifest_claim")
  fi
  if [ "$current_manifest_oid" != "$manifest_original_oid" ]; then
    echo "error: $manifest_rel changed during install; refusing to overwrite it" >&2
    exit 6
  fi
  if ! ln "$manifest_tmp" "$manifest"; then
    echo "error: $manifest_rel appeared during install; refusing to overwrite it" >&2
    exit 6
  fi
fi
manifest_published=yes
echo "Recorded the install baseline in $manifest_rel"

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
