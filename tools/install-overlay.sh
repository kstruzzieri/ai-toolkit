#!/usr/bin/env bash
# install-overlay.sh — copy the starter/ overlay into a target git project, and
# upgrade a recorded install in place against its manifest baseline.
# Copying starter/ by hand is equally valid for a first install (see
# starter/SETUP.md), but only installer-recorded installs are eligible for
# --upgrade: nothing else can prove which paths are untouched kit content.
set -euo pipefail

usage() {
  echo "usage: tools/install-overlay.sh [--local | --upgrade [--dry-run]] <target-project-dir>" >&2
  exit 2
}

# The flag grammar is fixed on purpose: with strict ordering a mistyped flag can
# never be mistaken for a target directory and acted on.
mode=install
dry_run=no
local_mode=no
case $# in
  1) target=$1 ;;
  2)
    case $1 in
      --upgrade) mode=upgrade ;;
      --local) local_mode=yes ;;
      *) usage ;;
    esac
    target=$2
    ;;
  3)
    [ "$1" = "--upgrade" ] || usage
    [ "$2" = "--dry-run" ] || usage
    mode=upgrade
    dry_run=yes
    target=$3
    ;;
  *) usage ;;
esac
[ -n "$target" ] || usage
case $target in -*) usage ;; esac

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
target_git_dir=$(git -C "$target" rev-parse --absolute-git-dir)
target_git_dir=$(cd "$target_git_dir" && pwd -P)
target_common_dir=$(git -C "$target" rev-parse --git-common-dir)
case $target_common_dir in /*) ;; *) target_common_dir="$target/$target_common_dir" ;; esac
target_common_dir=$(cd "$target_common_dir" && pwd -P)

# Local mode keeps every kit file out of the target's commits. Git reads
# info/exclude from the COMMON dir only, so a linked worktree shares it. The
# marked block is also how --upgrade knows an install is local: nothing about an
# ignored file can say whether ignoring it was a choice or an accident.
exclude_file="$target_common_dir/info/exclude"
exclude_begin="# >>> ai-toolkit overlay (local install; tools/install-overlay.sh rewrites this block) >>>"
exclude_end="# <<< ai-toolkit overlay <<<"
if [ "$mode" = upgrade ] && [ -f "$exclude_file" ] && grep -qxF "$exclude_begin" "$exclude_file"; then
  local_mode=yes
fi

command -v link >/dev/null || {
  echo "error: the POSIX link utility is required for exact-path publication" >&2
  exit 4
}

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

# Read the source identity before touching anything, so a checkout that cannot
# describe itself fails while the target is still untouched. These two name the
# nominal committed source only; the per-path blob OIDs below are hashed from
# the bytes that actually land (or would land), which is what a dirty starter/
# needs.
toolkit_commit=$(git -C "$repo_root" rev-parse HEAD 2>/dev/null) || {
  echo "error: source checkout has no commit to record as an install baseline" >&2
  exit 4
}
starter_tree=$(git -C "$repo_root" rev-parse HEAD:starter 2>/dev/null) || {
  echo "error: source HEAD carries no starter/ tree to record as an install baseline" >&2
  exit 4
}
# The commit OID's width is the source repo's object format. A SHA-1 baseline
# cannot be compared with hashes from a SHA-256 checkout, so the manifest entry
# pattern is pinned to this width and the other width is refused explicitly.
oid_width=${#toolkit_commit}
case $oid_width in
  40) other_oid_width=64 ;;
  64) other_oid_width=40 ;;
  *)
    echo "error: source checkout reports an unrecognized object id width: $oid_width" >&2
    exit 4
    ;;
esac

manifest_rel="docs/ai/install-manifest.txt"
manifest="$target/$manifest_rel"
manifest_marker="# ai-toolkit overlay install manifest v3"
manifest_marker_v2="# ai-toolkit overlay install manifest v2"
manifest_marker_v1="# ai-toolkit overlay install manifest v1"
# The generator's markers, current and through v0.2.0, verbatim. A
# copilot-instructions.md carrying one is generated output whose correct refresh is
# rerunning the generator, not merging.
generated_marker='<!-- AUTO-GENERATED from docs/ai/PROJECT-CONTEXT.md — do not edit; run path/to/ai-toolkit/tools/generate-context.sh -->'
legacy_generated_marker='<!-- AUTO-GENERATED from docs/ai/PROJECT-CONTEXT.md — do not edit; run tools/generate-context.sh -->'
generator="$repo_root/tools/generate-context.sh"

# The generator's own rule, is_generated in tools/generate-context.sh: a marker on a
# line of its own, ignoring a CR before the LF. A looser match here sends someone
# to a generator that then refuses the file.
is_generated_adapter() {
  local line
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    if [ "$line" = "$generated_marker" ] || [ "$line" = "$legacy_generated_marker" ]; then
      return 0
    fi
  done <"$1"
  return 1
}

# Writing through a symlinked destination directory lands overlay files outside
# the target repo entirely. A case-variant one (the kit's docs/ resolving to an
# existing Docs/ on a case-insensitive filesystem) lands them where Git tracks a
# spelling the manifest never records, so every later --upgrade is refused at
# the cleanliness preflight as "not tracked". The spelling comes from listing
# the parent, because a glob returns names as stored: pwd -P can echo the typed
# spelling back (Bash's builtin always does, MSYS2's getcwd can too).
assert_unsymlinked_parents() {
  local rel=$1 probe entry real
  probe=$(dirname "$target/$rel")
  while [ "$probe" != "$target" ]; do
    if [ -L "$probe" ]; then
      echo "error: symlinked destination directory for $rel: $probe" >&2
      exit 5
    fi
    if [ -d "$probe" ]; then
      real=""
      for entry in "${probe%/*}"/* "${probe%/*}"/.*; do
        if [ "${entry##*/}" = "${probe##*/}" ]; then
          real=${entry##*/}
          break
        fi
        # A symlink that resolves to the directory is not its name.
        if [ ! -L "$entry" ] && [ "$entry" -ef "$probe" ]; then real=${entry##*/}; fi
      done
      if [ -z "$real" ]; then
        echo "error: cannot list ${probe%/*} to verify the spelling of ${probe##*/} for $rel" >&2
        exit 5
      fi
      if [ "$real" != "${probe##*/}" ]; then
        echo "error: case-variant destination directory for $rel: the kit's \"${probe##*/}\" exists on disk as \"$real\"" >&2
        echo "       Git would track the on-disk spelling, which no later --upgrade can match." >&2
        exit 5
      fi
    fi
    probe=$(dirname "$probe")
  done
}

# Ancestors of every output path must be real directories or absent. A
# symlinked or case-variant ancestor exits 5 (above); an existing non-directory
# ancestor makes the leaf a structural collision.
ancestors_are_dirs() { # on failure, sets blocking_rel to that ancestor
  local rel=$1 probe
  assert_unsymlinked_parents "$rel"
  probe=$(dirname "$target/$rel")
  while [ "$probe" != "$target" ]; do
    if [ -e "$probe" ] && [ ! -d "$probe" ]; then
      blocking_rel=${probe#"$target"/}
      return 1
    fi
    probe=$(dirname "$probe")
  done
  return 0
}

assert_regular_source() {
  local tracked=$1 probe
  case "$tracked" in
    *$'\t'* | *$'\n'* | *$'\r'*)
      echo "error: tracked overlay path cannot be represented in the install manifest: $tracked" >&2
      exit 7
      ;;
    *.kit-new)
      echo "error: tracked overlay path collides with the sidecar namespace: $tracked" >&2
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

assert_not_git_admin() {
  local rel=$1 label=$2 code=$3 probe="$target/$1"
  # Inode comparison also catches filesystem aliases of a separate Git directory.
  while :; do
    if [ "$probe" -ef "$target_git_dir" ] || [ "$probe" -ef "$target_common_dir" ]; then
      echo "error: $label path is inside a Git administrative directory: $rel" >&2
      exit "$code"
    fi
    [ "$probe" != "$target" ] || break
    probe=${probe%/*}
    [ -n "$probe" ] || probe=/
  done
}

# Every path this tool acts on must be a unique canonical repo-relative path
# BEFORE any dirname, hash, Git pathspec, or filesystem operation sees it. A
# traversal component or Git administrative path in a hand-edited manifest
# would otherwise steer the upgrade outside the paths it is allowed to govern.
# The .git match is case-blind because the common target filesystems are.
assert_canonical_rel() {
  local rel=$1 label=$2 code=$3 rest part folded ok=yes
  folded=$(printf '%s' "$rel" | LC_ALL=C tr '[:upper:]' '[:lower:]')
  case $rel in
    '' | /* | *$'\t'* | *$'\n'* | *$'\r'*) ok=no ;;
  esac
  case $folded in
    *.kit-new) ok=no ;;
    "$manifest_rel" | "$manifest_rel".*) ok=no ;;
  esac
  if [ "$ok" = yes ]; then
    rest="$rel/"
    while [ -n "$rest" ]; do
      part=${rest%%/*}
      rest=${rest#*/}
      case $part in
        '' | . | .. | [.][Gg][Ii][Tt]) ok=no ;;
      esac
      [ "$ok" = yes ] || break
    done
  fi
  if [ "$ok" != yes ]; then
    echo "error: $label path is not an acceptable repo-relative path: $rel" >&2
    exit "$code"
  fi
  assert_not_git_admin "$rel" "$label" "$code"
}

# Raw bytes: proves a file is the exact one this run staged or claimed.
hash_landed() {
  git -C "$repo_root" hash-object --no-filters -- "$1"
}

# What the manifest records and classification compares: the content with CR
# before LF removed. Git for Windows checks the same commit out as CRLF, and
# that is no adopter edit. Writes still publish the exact source bytes.
normalize_crlf() {
  # Byte values preserve NULs and distinguish an actual LF from EOF.
  LC_ALL=C od -An -v -tu1 | LC_ALL=C awk '
    BEGIN { previous = -1 }
    { for (i = 1; i <= NF; i++) {
        if (previous >= 0 && !(previous == 13 && $i == 10)) printf "%c", previous
        previous = $i + 0
    } }
    END { if (previous >= 0) printf "%c", previous }
  '
}

hash_baseline() {
  normalize_crlf <"$1" | git -C "$repo_root" hash-object --no-filters --stdin
}

mode_of() {
  if [ -x "$1" ]; then echo 100755; else echo 100644; fi
}

# Optional locks off for dry-run reads: a plan must not leave so much as a
# refreshed index behind.
git_target() {
  if [ "$dry_run" = yes ]; then
    GIT_OPTIONAL_LOCKS=0 git -C "$target" "$@"
  else
    git -C "$target" "$@"
  fi
}

# Prints "<ignore file>:<line>" when `git add` would skip this path, else nothing.
# A tracked path reports nothing. -v also reports the `!` rule that un-ignores a
# path, so that answer has to be filtered out.
ignored_by() {
  local rule_file rule_line rule
  {
    IFS= read -r -d '' rule_file && IFS= read -r -d '' rule_line && IFS= read -r -d '' rule
  } < <(printf '%s\0' "$1" | git_target check-ignore -z -v --stdin 2>/dev/null) || return 0
  case $rule in
    '!'*) return 0 ;;
  esac
  printf '%s:%s' "$rule_file" "$rule_line"
}

is_template() {
  case $1 in
    docs/ai/PROJECT-CONTEXT.md | docs/ai/ai-kit.yaml | .github/copilot-instructions.md) return 0 ;;
  esac
  return 1
}

# shortcut: a path ending in a space would need it escaped; upgrade if the kit ships one.
exclude_patterns() {
  printf '%s\n' "$@" | sed 's/[][*?\\]/\\&/g; s|^|/|'
}

exclude_block_patterns() {
  awk -v b="$exclude_begin" -v e="$exclude_end" '
    $0 == b { inside = 1; next }
    $0 == e { inside = 0 }
    inside
  ' "$1"
}

# A common exclude file governs every linked worktree. This inventory cannot
# authorize removing patterns another worktree may still need.
check_shared_exclusions() {
  local worktrees prior proposed pattern
  [ -f "$exclude_file" ] && grep -qxF "$exclude_begin" "$exclude_file" || return 0
  worktrees=$(git_target worktree list --porcelain) || {
    echo "error: cannot inspect worktrees before replacing shared local exclusions" >&2
    exit 6
  }
  [ "$(printf '%s\n' "$worktrees" | grep -c '^worktree ')" -gt 1 ] || return 0
  prior=$(exclude_block_patterns "$exclude_file")
  proposed=$(exclude_patterns "$@" "$manifest_rel")
  proposed="$proposed"$'\n'"/docs/ai/state/"$'\n'"*.kit-new"
  while IFS= read -r pattern; do
    [ -n "$pattern" ] || continue
    if ! grep -qxF -- "$pattern" <<<"$proposed"; then
      echo "error: refusing to remove a local exclusion shared with other worktrees: $pattern" >&2
      echo "       Review the shared block in $exclude_file across all worktrees first." >&2
      exit 6
    fi
  done <<<"$prior"
}

# Replaces the marked block with one anchored, escaped pattern per path, keeping
# every other line. One pattern per FILE, never a directory: the overlay shares
# docs/, tools/, and .claude/ with the adopter's own files, and a directory
# pattern would hide those too. *.kit-new is the kit's reserved sidecar suffix.
write_exclude_block() {
  local tmp
  check_shared_exclusions "$@"
  mkdir -p "$(dirname "$exclude_file")"
  tmp=$(mktemp "$exclude_file.XXXXXX")
  {
    if [ -f "$exclude_file" ]; then
      awk -v b="$exclude_begin" -v e="$exclude_end" '
        $0 == b { skip = 1; next }
        skip && $0 == e { skip = 0; next }
        !skip
      ' "$exclude_file"
    fi
    echo "$exclude_begin"
    {
      exclude_patterns "$@" "$manifest_rel"
      # Rollback may restore a removed file: keep its old exclusion until the
      # new manifest commits the removal, then prune the block after publication.
      if [ "$mode" = upgrade ] && [ "$manifest_published" = no ]; then
        exclude_block_patterns "$exclude_file"
      fi
      echo "/docs/ai/state/"
      echo "*.kit-new"
    } | LC_ALL=C sort -u
    echo "$exclude_end"
  } >"$tmp"
  mv -f "$tmp" "$exclude_file"
}

# .gitignore negations outrank info/exclude. Check Git's effective answer rather
# than claiming privacy just because the block was written.
verify_local_exclusions() {
  local rel exposed=""
  for rel in "$@" "$manifest_rel"; do
    if [ -z "$(ignored_by "$rel")" ]; then
      exposed="$exposed  $rel (not ignored)"$'\n'
    fi
  done
  if [ -n "$exposed" ]; then
    echo "warning: local-install paths remain visible to Git:" >&2
    printf '%s' "$exposed" >&2
    echo "       Check for .gitignore negations or tracked paths before staging anything." >&2
    return 1
  fi
}

# --- Manifest inspection (shared) -------------------------------------------
# The manifest is the baseline an in-place upgrade needs; nothing else can tell
# untouched kit content from an adopter edit. It lives outside docs/ai/state/ on
# purpose: that directory is ignored by the recommended gitignore-additions.txt,
# which would hide the manifest from git status and ordinary git add, and an
# ignored receipt does not survive a clone. See docs/DECISIONS.md.
assert_not_git_admin "$manifest_rel" "manifest" 6
# The manifest cannot be skipped like a colliding overlay path, and the lock's
# mkdir -p would otherwise die on a non-directory parent with a raw error.
if ! ancestors_are_dirs "$manifest_rel"; then
  echo "error: $blocking_rel is not a directory, so $manifest_rel cannot live under it" >&2
  echo "       Move it aside; the install baseline is always recorded at that path." >&2
  exit 6
fi
if [ -L "$manifest" ] || { [ -e "$manifest" ] && [ ! -f "$manifest" ]; }; then
  echo "error: $manifest_rel exists and was not written by this installer" >&2
  echo "       Move it aside; the install baseline must not be written over it." >&2
  exit 6
fi
manifest_first=""
if [ -f "$manifest" ]; then
  # Bash cannot preserve NUL bytes for the line-oriented parser to reject them.
  if ! nul_count=$(LC_ALL=C tr -cd '\000' <"$manifest" | wc -c) || [ "$nul_count" -ne 0 ]; then
    echo "error: $manifest_rel contains NUL bytes or could not be read; refusing to act on it" >&2
    exit 6
  fi
  manifest_first=$(head -n 1 "$manifest")
  manifest_first=${manifest_first%$'\r'}
fi
if [ -f "$manifest" ] && [ "$manifest_first" != "$manifest_marker" ] &&
  [ "$manifest_first" != "$manifest_marker_v2" ]; then
  if [ "$manifest_first" = "$manifest_marker_v1" ]; then
    echo "error: $manifest_rel uses manifest format v1, which predates upgrade support" >&2
    echo "       and cannot prove which skipped paths were adopter-owned. Move it aside" >&2
    echo "       and reinstall to record a v3 baseline; files already present are then" >&2
    echo "       recorded as yours, so kit changes to them arrive as .kit-new sidecars." >&2
  else
    echo "error: $manifest_rel exists and was not written by this installer" >&2
    echo "       Move it aside; the install baseline must not be written over it." >&2
  fi
  exit 6
fi

if [ "$mode" = install ] && [ -f "$manifest" ]; then
  # Upgrade subsumes every re-run use case, and a plain re-run would resurrect
  # paths the adopter deliberately deleted (it copies whatever is absent).
  echo "error: $manifest_rel already records an install; run --upgrade instead:" >&2
  echo "       tools/install-overlay.sh --upgrade $target" >&2
  exit 6
fi
if [ "$mode" = upgrade ] && [ ! -f "$manifest" ]; then
  echo "error: $manifest_rel not found; only installer-recorded installs can be upgraded." >&2
  echo "       Archive-extracted installs have no baseline and stay manual (see starter/SETUP.md)." >&2
  exit 6
fi

# --- Lock (real runs only) ---------------------------------------------------
# Real runs take the manifest lock before READING the manifest so two installer
# processes cannot interleave. Dry-run takes no lock: it must leave nothing.
manifest_lock="$manifest.lock"
manifest_lock_held=no
exclude_lock="$exclude_file.ai-toolkit-lock"
exclude_lock_held=no
if [ "$dry_run" = no ]; then
  mkdir -p "$(dirname "$manifest")"
  if ! mkdir "$manifest_lock" 2>/dev/null; then
    echo "error: another install or foreign path holds $manifest_rel.lock" >&2
    echo "       If no install is running, a killed run left it: remove it and re-run." >&2
    exit 6
  fi
  manifest_lock_held=yes
fi

# Transaction state, shared by the EXIT trap. Stage publications beside their
# destinations, then claim/publish with hard links. Unlike a check followed by
# cp or mv, link never replaces a path that appeared concurrently.
manifest_tmp=""
manifest_published=no
manifest_claim=""
manifest_claimed=no
copy_tmp=""
created_rels=()
created_modes=()
created_oids=()
created_stages=()
claim_rels=()
claim_paths=()
claim_oids=()
claim_modes=()
plan_stage=()
plan_side_stage=()
# shellcheck disable=SC2329  # invoked by the EXIT trap below
cleanup_transaction() {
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
            link "$rollback_claim" "$dest"; then
            rm -f -- "$rollback_claim" || true
            echo "warning: leaving changed file from failed run without a baseline: $rel" >&2
          else
            echo "warning: preserving changed file from failed run at $rollback_claim" >&2
          fi
        else
          echo "warning: leaving changed file from failed run without a baseline: $rel" >&2
          [ -z "$rollback_claim" ] || rm -f -- "$rollback_claim" || true
        fi
      elif [ -e "$dest" ] || [ -L "$dest" ]; then
        echo "warning: leaving changed file from failed run without a baseline: $rel" >&2
      fi
    fi
    rm -f -- "$stage" || true
  done
  # Staged-but-unpublished temp files are this run's own mktemp paths; an abort
  # during the claim loop must not leave them littering the adopter's tree.
  for ((i = 0; i < ${#plan_stage[@]}; i++)); do
    [ -z "${plan_stage[$i]}" ] || rm -f -- "${plan_stage[$i]}" || true
  done
  for ((i = 0; i < ${#plan_side_stage[@]}; i++)); do
    [ -z "${plan_side_stage[$i]}" ] || rm -f -- "${plan_side_stage[$i]}" || true
  done
  # Restore claimed originals only after the files this run created are gone,
  # and only through a no-clobber link: a path that reappeared concurrently is
  # adopter content this trap must not replace.
  for ((i = 0; i < ${#claim_rels[@]}; i++)); do
    rel=${claim_rels[$i]}
    dest="$target/$rel"
    if [ "$status" -ne 0 ] && [ "$manifest_published" != yes ]; then
      if [ ! -e "$dest" ] && [ ! -L "$dest" ] &&
        [ -f "${claim_paths[$i]}" ] && [ ! -L "${claim_paths[$i]}" ] &&
        link "${claim_paths[$i]}" "$dest"; then
        rm -f -- "${claim_paths[$i]}" || true
      else
        echo "warning: preserving the pre-upgrade $rel at ${claim_paths[$i]}" >&2
      fi
    fi
  done
  if [ "$manifest_claimed" = yes ]; then
    if [ "$manifest_published" = yes ]; then
      rm -f -- "$manifest_claim" || true
    elif [ ! -e "$manifest" ] && [ ! -L "$manifest" ] &&
      [ -f "$manifest_claim" ] && [ ! -L "$manifest_claim" ] &&
      link "$manifest_claim" "$manifest"; then
      rm -f -- "$manifest_claim" || true
    else
      echo "warning: preserving the prior manifest at $manifest_claim" >&2
      manifest_claim=""
    fi
  fi
  [ -z "$copy_tmp" ] || rm -f -- "$copy_tmp"
  [ -z "$manifest_tmp" ] || rm -f -- "$manifest_tmp"
  [ -z "$manifest_claim" ] || [ "$manifest_claimed" = yes ] || rm -f -- "$manifest_claim"
  if [ "$manifest_lock_held" = yes ]; then
    rmdir "$manifest_lock" 2>/dev/null || true
  fi
  if [ "$exclude_lock_held" = yes ]; then
    rmdir "$exclude_lock" 2>/dev/null || true
  fi
  exit "$status"
}
if [ "$dry_run" = no ]; then
  trap cleanup_transaction EXIT
fi

# Per-worktree manifest locks cannot serialize writes to common info/exclude.
# Hold this lock through checks, publication and rollback, not just the rename.
if [ "$dry_run" = no ] && [ "$local_mode" = yes ]; then
  mkdir -p "$(dirname "$exclude_file")"
  if ! mkdir "$exclude_lock" 2>/dev/null; then
    echo "error: another local install or foreign path holds the shared exclude lock: $exclude_lock" >&2
    echo "       If no local install is running, remove the stale lock and rerun." >&2
    exit 6
  fi
  exclude_lock_held=yes
fi

# --- Manifest parsing (upgrade) ----------------------------------------------
manifest_original_oid=""
m_own=()
m_mode=()
m_oid=()
m_scheme=()
m_commit=()
m_tree=()
m_path=()
if [ "$mode" = upgrade ]; then
  scheme_re=' (raw|crlf)'
  if [ "$manifest_first" = "$manifest_marker_v2" ]; then scheme_re=''; fi
  manifest_entry_re="^(managed|unmanaged) (100644|100755) blob [0-9a-f]{$oid_width} [0-9a-f]{$oid_width} [0-9a-f]{$oid_width}${scheme_re}"$'\t''.+$'
  manifest_entry_re_other="^(managed|unmanaged) (100644|100755) blob [0-9a-f]{$other_oid_width} [0-9a-f]{$other_oid_width} [0-9a-f]{$other_oid_width}${scheme_re}"$'\t''.+$'
  manifest_original_oid=$(hash_landed "$manifest")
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
    if [[ $line == \#* ]] || [[ $entry_path == *$'\t'* || $entry_path == *$'\r'* ]]; then
      echo "error: $manifest_rel has a malformed entry; refusing to act on it" >&2
      echo "         $line" >&2
      echo "       Restore it from version control or move it aside, then re-run." >&2
      exit 6
    fi
    if [[ ! $line =~ $manifest_entry_re ]]; then
      if [[ $line =~ $manifest_entry_re_other ]]; then
        echo "error: $manifest_rel records object ids in a different Git object format" >&2
        echo "       than this checkout uses; refusing to compare across formats." >&2
        exit 6
      fi
      echo "error: $manifest_rel has a malformed entry; refusing to act on it" >&2
      echo "         $line" >&2
      echo "       Restore it from version control or move it aside, then re-run." >&2
      exit 6
    fi
    assert_canonical_rel "$entry_path" "manifest" 6
    meta=${line%%$'\t'*}
    read -r entry_own entry_mode _entry_kind entry_oid entry_commit entry_tree entry_scheme <<<"$meta"
    m_own+=("$entry_own")
    m_mode+=("$entry_mode")
    m_oid+=("$entry_oid")
    m_scheme+=("${entry_scheme:-raw}")
    m_commit+=("$entry_commit")
    m_tree+=("$entry_tree")
    m_path+=("$entry_path")
    seen_manifest_entry=yes
  done <"$manifest"
  if [ "${#m_path[@]}" -gt 0 ]; then
    dup=$(printf '%s\n' "${m_path[@]}" | LC_ALL=C sort | uniq -d | head -n 1)
    if [ -n "$dup" ]; then
      echo "error: $manifest_rel lists the same path twice; refusing to act on it: $dup" >&2
      exit 6
    fi
  fi
fi

# --- Source enumeration and validation ----------------------------------------
# Validate the complete source before the first target mutation; otherwise a
# later invalid path leaves earlier changes behind without manifest entries.
# The kit's membership is the Git INDEX under starter/ (staged adds and
# deletions count; untracked files never ship), but bytes and modes come from
# the working tree, because that is what the copy publishes.
# One git subprocess per path here (and per target file later) is deliberate:
# at overlay scale that is a few seconds, and batching would complicate the
# exact code whose clarity the safety argument rests on.
s_rels=()
s_oids=()  # raw, to verify the staged copy
s_bases=() # line-ending-blind, to classify and record
s_modes=()
source_complete=no
# Bash 3.2 ignores process-substitution failures. An empty terminal record is
# emitted only on Git success, so partial output cannot authorize removals.
while IFS= read -r -d '' source_entry; do
  if [ -z "$source_entry" ]; then
    source_complete=yes
    continue
  fi
  source_meta=${source_entry%%$'\t'*}
  tracked=${source_entry#*$'\t'}
  read -r _source_mode _source_oid source_stage <<<"$source_meta"
  if [ "$source_stage" != 0 ]; then
    echo "error: source overlay has an unmerged index entry: $tracked" >&2
    exit 7
  fi
  assert_regular_source "$tracked"
  rel=${tracked#starter/}
  assert_canonical_rel "$rel" "source" 7
  s_rels+=("$rel")
  s_oids+=("$(hash_landed "$repo_root/$tracked")")
  s_bases+=("$(hash_baseline "$repo_root/$tracked")")
  s_modes+=("$(mode_of "$repo_root/$tracked")")
done < <(git -C "$repo_root" ls-files -z --stage -- starter/ && printf '\0')
if [ "$source_complete" != yes ]; then
  echo "error: could not enumerate the source overlay; refusing to plan from an incomplete inventory" >&2
  exit 7
fi

source_dirty=no
# No optional locks: status would otherwise refresh the toolkit's own index, a
# write outside the target that a dry run promises not to make.
source_status=$(GIT_OPTIONAL_LOCKS=0 git -C "$repo_root" status --porcelain -- starter/) || {
  echo "error: could not inspect source overlay status; refusing to continue" >&2
  exit 7
}
if [ -n "$source_status" ]; then
  source_dirty=yes
fi

find_manifest_index() { # sets fm_index
  local p=$1 i
  fm_index=-1
  for ((i = 0; i < ${#m_path[@]}; i++)); do
    if [ "${m_path[$i]}" = "$p" ]; then
      fm_index=$i
      return
    fi
  done
}

find_source_index() { # sets fs_index
  local p=$1 i
  fs_index=-1
  for ((i = 0; i < ${#s_rels[@]}; i++)); do
    if [ "${s_rels[$i]}" = "$p" ]; then
      fs_index=$i
      return
    fi
  done
}

# =============================================================================
# INSTALL MODE
# =============================================================================
if [ "$mode" = install ]; then
  manifest_tmp=$(mktemp "$manifest.XXXXXX")
  chmod 644 "$manifest_tmp"

  # Copy tracked files only. `cp -R starter/.` also ships whatever untracked
  # build junk happens to be sitting there -- tools/__pycache__/*.pyc,
  # .DS_Store -- into the adopter's project, where it lands in their first commit.
  copied=0
  hook_skipped=no
  skipped_count=0
  skipped_list=""
  entries=""
  for ((i = 0; i < ${#s_rels[@]}; i++)); do
    rel=${s_rels[$i]}
    tracked="starter/$rel"
    dest="$target/$rel"
    # Parents first, even under an existing destination: a skip below a
    # symlinked or case-variant parent would only refuse later, when --upgrade
    # offers it a sidecar. A parent that is not a directory is adopter content
    # too, and mkdir -p would die on it: same skip, report, and tombstone, as
    # upgrade's COLLISION.
    if ! ancestors_are_dirs "$rel"; then
      skipped_list="$skipped_list  $rel (its parent $blocking_rel is not a directory)
"
      skipped_count=$((skipped_count + 1))
      entries="${entries}unmanaged ${s_modes[$i]} blob ${s_bases[$i]} $toolkit_commit $starter_tree crlf	$rel
"
      continue
    fi
    if [ -e "$dest" ] || [ -L "$dest" ]; then
      skipped_list="$skipped_list  $rel
"
      skipped_count=$((skipped_count + 1))
      # A skipped destination holds adopter content. It gets an UNMANAGED
      # ownership tombstone, never a managed baseline: recording kit ownership
      # for a file the kit did not write is a licence for a later upgrade to
      # clobber it. The tuple is only the kit version offered here, so upgrade
      # can tell a later upstream change from adopter bytes.
      entries="${entries}unmanaged ${s_modes[$i]} blob ${s_bases[$i]} $toolkit_commit $starter_tree crlf	$rel
"
      continue
    fi
    if [ "$local_mode" = yes ] && [ "$rel" = .githooks/pre-commit ]; then
      # Skipped, not deferred: in a repo whose core.hooksPath is already
      # .githooks it would run on the next commit. The unmanaged tombstone keeps
      # every later --upgrade from adding it back.
      hook_skipped=yes
      entries="${entries}unmanaged ${s_modes[$i]} blob ${s_bases[$i]} $toolkit_commit $starter_tree crlf	$rel
"
      continue
    fi
    # `blob` below is a literal, so regular-file-ness has to be a checked
    # invariant rather than an assumption: cp -p follows a symlink, which would
    # both copy content from wherever it points and record a mode the kit never
    # intended.
    assert_regular_source "$tracked"
    mkdir -p "$(dirname "$dest")"
    copy_tmp=$(mktemp "$dest.XXXXXX")
    cp -p "$repo_root/$tracked" "$copy_tmp" # -p keeps the hook executable
    landed_mode=$(mode_of "$copy_tmp")
    landed_oid=$(hash_landed "$copy_tmp")
    landed_base=$(hash_baseline "$copy_tmp")
    if ! link "$copy_tmp" "$dest"; then
      rm -f -- "$copy_tmp"
      copy_tmp=""
      if [ -e "$dest" ] || [ -L "$dest" ]; then
        skipped_list="$skipped_list  $rel
"
        skipped_count=$((skipped_count + 1))
        entries="${entries}unmanaged ${s_modes[$i]} blob ${s_bases[$i]} $toolkit_commit $starter_tree crlf	$rel
"
        continue
      fi
      echo "error: could not publish overlay file: $rel" >&2
      exit 8
    fi
    created_rels+=("$rel")
    created_modes+=("$landed_mode")
    created_oids+=("$landed_oid")
    created_stages+=("$copy_tmp")
    copy_tmp=""
    copied=$((copied + 1))
    # The hard link publishes the exact staged inode that was hashed, so the
    # managed baseline describes what actually landed.
    entries="${entries}managed $landed_mode blob $landed_base $toolkit_commit $starter_tree crlf	$rel
"
  done

  echo "Copied $copied overlay file(s) into $target"

  # Collisions were previously silent. The likeliest one is an existing
  # .github/copilot-instructions.md, which leaves a Copilot team with the /ai-*
  # skills and no instructions index behind them -- and no way to know.
  if [ "$skipped_count" -gt 0 ]; then
    echo "Left $skipped_count existing file(s) untouched; the overlay version was NOT installed:"
    printf '%s' "$skipped_list"
    echo "Compare each against $repo_root/starter/ and merge by hand if you want the kit's version."
  fi

  # mktemp, not "$manifest.tmp": a fixed temp path is an adopter path like any
  # other, and redirecting into it would truncate their file or follow their
  # symlink out of the repo -- the exact overwrite this installer refuses to do.
  # Sort on the path field: sorting whole lines would order by ownership first.
  # The single tab is the only field separator, so no tracked overlay path may
  # contain a tab or a newline.
  {
    echo "$manifest_marker"
    echo "# AUTO-GENERATED by tools/install-overlay.sh -- do not edit by hand."
    echo "# Commit this file. It is the only baseline an upgrade can trust, and it"
    echo "# cannot be reconstructed from the installed files alone."
    echo "# <ownership> <mode> <type> <blob-oid> <toolkit-commit> <starter-tree-oid> <raw|crlf><TAB><path>"
    echo "# managed = published by this tool; eligible for --upgrade while unchanged."
    echo "# unmanaged = adopter-owned pathname; never overwritten. Its tuple is only"
    echo "#             the kit version last offered at that path."
    printf '%s' "$entries" | LC_ALL=C sort -t$'\t' -k2,2
  } >"$manifest_tmp"
  # Before the manifest: a failed run rolls the files back, and a stale block
  # naming absent paths hides nothing.
  if [ "$local_mode" = yes ]; then
    write_exclude_block ${created_rels[@]+"${created_rels[@]}"}
  fi
  if ! link "$manifest_tmp" "$manifest"; then
    echo "error: $manifest_rel appeared during install; refusing to overwrite it" >&2
    exit 6
  fi
  manifest_published=yes
  echo "Recorded the install baseline in $manifest_rel"
  if [ "$local_mode" = yes ]; then
    if ! verify_local_exclusions ${created_rels[@]+"${created_rels[@]}"}; then
      echo "exit 9: install applied; the paths above need your ignore rules adjusted" >&2
      exit 9
    fi
    echo "Kept every installed path out of Git with a marked block in $exclude_file"
    if [ "$hook_skipped" = yes ]; then
      echo "Skipped the commit guard (.githooks/pre-commit). To run it, copy"
      echo "  $repo_root/starter/.githooks/pre-commit"
      hooks_dir=$(git -C "$target" rev-parse --git-path hooks)
      case $hooks_dir in /*) ;; *) hooks_dir="$target/$hooks_dir" ;; esac
      echo "into $hooks_dir or call it from your own hook."
    fi
    echo "Optional: append $target/gitignore-additions.txt to $exclude_file, below the block."
    exit 0
  fi

  # `git add -A` drops an ignored path without a word, `git status` stays clean,
  # and the next upgrade refuses over it.
  ignored_list=""
  for rel in ${created_rels[@]+"${created_rels[@]}"} "$manifest_rel"; do
    rule=$(ignored_by "$rel")
    [ -z "$rule" ] || ignored_list="$ignored_list  $rel (ignored by $rule)
"
  done
  if [ -n "$ignored_list" ]; then
    echo "warning: Git ignores these installed paths, so git add -A skips them and teammates never get them:"
    printf '%s' "$ignored_list"
    echo "         Stage each one with git add -f -- <path>. Forcing a whole directory also stages"
    echo "         anything else ignored in it, such as personal settings."
  fi

  echo
  # This step used to print unconditionally, telling teams already on husky or
  # pre-commit to overwrite the hook path their whole toolchain depends on.
  existing_hooks=$(git -C "$target" config --get core.hooksPath || true)
  # core.hooksPath also overrides .git/hooks, where the pre-commit framework and
  # hand-written hooks live, and `config --get` cannot see those. Once it is set,
  # --git-path answers with that directory instead, which may be the kit's own.
  installed_hooks=""
  if [ -z "$existing_hooks" ]; then
    # No `case` in here: macOS bash 3.2 cannot parse its `)` inside $( ).
    installed_hooks=$(
      cd "$target"
      for hook in "$(git rev-parse --git-path hooks)"/*; do
        if [ "${hook%.sample}" = "$hook" ] && { [ -e "$hook" ] || [ -L "$hook" ]; }; then
          printf ' %s' "${hook##*/}"
        fi
      done
    )
  fi
  if [ -n "$existing_hooks" ] && [ "$existing_hooks" != ".githooks" ]; then
    echo "warning: $target already sets core.hooksPath=$existing_hooks"
    echo "         Pointing it at .githooks would disable that toolchain. Either call"
    echo "         .githooks/pre-commit from your existing hook, or skip the commit guard."
  elif [ -n "$installed_hooks" ]; then
    echo "warning: $target already has Git hooks:$installed_hooks"
    echo "         Setting core.hooksPath to .githooks would silently turn them off. Either call"
    echo "         .githooks/pre-commit from your existing hook (SETUP.md Step 3 shows how),"
    echo "         or skip the commit guard."
  else
    echo "Next: cd $target && git config core.hooksPath .githooks"
  fi
  echo "Then: cd $target && cat gitignore-additions.txt >> .gitignore"
  exit 0
fi

# =============================================================================
# UPGRADE MODE
# =============================================================================

# --- Cleanliness preflight -----------------------------------------------------
# Refusing dirty managed paths is what keeps an upgrade reviewable: afterwards,
# git status shows exactly what the kit changed and nothing else. The check is
# scoped to managed paths and the manifest -- unrelated work in progress and
# dirty unmanaged (adopter-owned) paths do not block.
# Neither "commit" nor "restore" works on an ignored path, so name the way out.
untracked_reason() { # $1 path; $2 the reason when no ignore rule explains it
  local rule
  rule=$(ignored_by "$1")
  if [ -n "$rule" ]; then
    echo "ignored by $rule; add it with git add -f"
  else
    echo "$2"
  fi
}
# A local install tracks nothing, so only the tracked-file checks are skipped:
# git status still refuses a kit file the adopter chose to commit and then edited.
# Classification and the claim checks, not this preflight, are what protect an
# edit, so a local upgrade loses reviewability through Git, not safety.
dirty_list=""
[ "$local_mode" = yes ] ||
  git_target ls-files --error-unmatch -- ":(literal)$manifest_rel" >/dev/null 2>&1 ||
  dirty_list="$dirty_list  $manifest_rel ($(untracked_reason "$manifest_rel" "not tracked; commit the install first"))
"
for ((i = 0; i < ${#m_path[@]}; i++)); do
  [ "${m_own[$i]}" = managed ] || continue
  rel=${m_path[$i]}
  # Diagnose old case-mismatched installs before Git's literal pathspecs.
  assert_unsymlinked_parents "$rel"
  dest="$target/$rel"
  if [ "$local_mode" = no ] && { [ -e "$dest" ] || [ -L "$dest" ]; }; then
    git_target ls-files --error-unmatch -- ":(literal)$rel" >/dev/null 2>&1 ||
      dirty_list="$dirty_list  $rel ($(untracked_reason "$rel" "present but not tracked"))
"
  fi
done
status_args=(":(literal)$manifest_rel")
for ((i = 0; i < ${#m_path[@]}; i++)); do
  [ "${m_own[$i]}" = managed ] || continue
  status_args+=(":(literal)${m_path[$i]}")
done
target_status_complete=no
while IFS= read -r -d '' rec; do
  if [ -z "$rec" ]; then
    target_status_complete=yes
    continue
  fi
  case $rec in
    [MADRCUT?\ ][MADRCUT?\ ]\ *) rec=${rec#???} ;;
  esac
  dirty_list="$dirty_list  $rec (uncommitted changes)
"
done < <(git_target status --porcelain -z --untracked-files=all -- "${status_args[@]}" && printf '\0')
if [ "$target_status_complete" != yes ]; then
  echo "error: could not inspect managed paths; refusing to plan without their Git status" >&2
  exit 6
fi
if [ -n "$dirty_list" ]; then
  echo "error: managed paths have uncommitted changes in $target:" >&2
  printf '%s' "$dirty_list" >&2
  echo "       Commit or restore them so the upgrade's own changes stay reviewable, then re-run." >&2
  exit 6
fi

# --- Classification -------------------------------------------------------------
# Union of manifest paths and kit source paths, path-sorted so both the plan
# output and the rewritten manifest are deterministic.
union=""
if [ "${#m_path[@]}" -gt 0 ]; then
  union=$(printf '%s\n' "${m_path[@]}")
fi
if [ "${#s_rels[@]}" -gt 0 ]; then
  union="$union
$(printf '%s\n' "${s_rels[@]}")"
fi
union=$(printf '%s\n' "$union" | sed '/^$/d' | LC_ALL=C sort -u)

plan_path=()
plan_status=()
plan_action=()   # none | replace | delete | add
plan_sidecar=()  # '' | offer | occupied
plan_new_oid=()
plan_new_mode=()
plan_cur_oid=()
plan_cur_mode=()
plan_entry=()
plan_prior_entry=()
plan_note=()
human_action=no

current_state() { # sets cur_type cur_oid cur_base cur_mode for target-relative $1
  local dest="$target/$1"
  cur_oid=""
  cur_base=""
  cur_mode=""
  if [ -L "$dest" ]; then
    cur_type=other
  elif [ ! -e "$dest" ]; then
    cur_type=absent
  elif [ -f "$dest" ]; then
    cur_type='file'
    cur_mode=$(mode_of "$dest")
    cur_oid=$(hash_landed "$dest") # raw: the claim must still be this exact file
    cur_base=$(hash_baseline "$dest")
  else
    cur_type=other
  fi
}

while IFS= read -r p; do
  [ -n "$p" ] || continue
  find_manifest_index "$p"
  find_source_index "$p"
  mi=$fm_index
  si=$fs_index
  new_present=no
  new_oid=""
  new_raw=""
  new_mode=""
  if [ "$si" -ge 0 ]; then
    new_present=yes
    new_oid=${s_bases[$si]}
    new_raw=${s_oids[$si]}
    new_mode=${s_modes[$si]}
  fi
  own=none
  b_mode=""
  b_oid=""
  b_scheme=raw
  b_commit=""
  b_tree=""
  if [ "$mi" -ge 0 ]; then
    own=${m_own[$mi]}
    b_mode=${m_mode[$mi]}
    b_oid=${m_oid[$mi]}
    b_scheme=${m_scheme[$mi]}
    b_commit=${m_commit[$mi]}
    b_tree=${m_tree[$mi]}
  fi
  current_state "$p"
  # Only raw entries convert. A normalized-hash match proves the baseline was
  # that normalized stream, which must itself be normalized once, not reused.
  if [ "$b_scheme" = raw ]; then
    if [ "$cur_type" = file ] && [ "$cur_oid" = "$b_oid" ]; then
      b_oid=$cur_base
      b_scheme=crlf
    elif [ "$new_present" = yes ] && [ "$new_raw" = "$b_oid" ]; then
      b_oid=$new_oid
      b_scheme=crlf
    else
      legacy_bytes=""
      if [ "$cur_type" = file ] && [ "$cur_base" = "$b_oid" ]; then
        legacy_bytes="$target/$p"
      elif [ "$new_present" = yes ] && [ "$new_oid" = "$b_oid" ]; then
        legacy_bytes="$repo_root/starter/$p"
      fi
      if [ -n "$legacy_bytes" ]; then
        b_oid=$(normalize_crlf <"$legacy_bytes" | normalize_crlf |
          git -C "$repo_root" hash-object --no-filters --stdin)
        b_scheme=crlf
      fi
    fi
  fi

  compare_cur=$cur_oid
  compare_new=$new_raw
  if [ "$b_scheme" = crlf ]; then
    compare_cur=$cur_base
    compare_new=$new_oid
  fi
  cur_matches_baseline=no
  if [ "$cur_type" = file ] && [ "$compare_cur" = "$b_oid" ] && [ "$cur_mode" = "$b_mode" ]; then
    cur_matches_baseline=yes
  fi
  cur_matches_new=no
  if [ "$cur_type" = file ] && [ "$new_present" = yes ] &&
    [ "$cur_base" = "$new_oid" ] && [ "$cur_mode" = "$new_mode" ]; then
    cur_matches_new=yes
  fi
  new_matches_baseline=no
  if [ "$new_present" = yes ] && [ "$compare_new" = "$b_oid" ] && [ "$new_mode" = "$b_mode" ]; then
    new_matches_baseline=yes
  fi

  status=""
  action=none
  sidecar=""
  entry=""
  note=""
  prior_entry=""
  if [ "$mi" -ge 0 ]; then
    prior_entry="$own $b_mode blob $b_oid $b_commit $b_tree $b_scheme"$'\t'"$p"
  fi
  new_managed_entry="managed $new_mode blob $new_oid $toolkit_commit $starter_tree crlf"$'\t'"$p"
  new_unmanaged_entry="unmanaged $new_mode blob $new_oid $toolkit_commit $starter_tree crlf"$'\t'"$p"

  case $own in
    managed)
      if [ "$cur_type" = absent ]; then
        # Deletion stays deleted: restoring a path the adopter removed is the
        # same class of loss as clobbering an edit. While the kit still ships
        # the path the managed baseline is kept (a manual restore re-enters
        # management); once the kit drops it, an unmanaged tombstone keeps the
        # pathname decision durable.
        status=DELETED
        if [ "$new_present" = yes ]; then
          entry="$prior_entry"
        else
          entry="unmanaged $b_mode blob $b_oid $b_commit $b_tree $b_scheme"$'\t'"$p"
        fi
      elif [ "$cur_matches_baseline" = yes ]; then
        if [ "$new_present" = no ]; then
          status=REMOVED
          action=delete
        elif [ "$new_matches_baseline" = yes ]; then
          status="" # untouched and unchanged: silent
          entry="$prior_entry"
        else
          status=UPDATED
          action=replace
          entry="$new_managed_entry"
        fi
      else
        # Present but not the baseline: adopter-modified (an edited file, a
        # directory, a symlink -- any non-matching leaf).
        if [ "$new_present" = no ]; then
          status=ORPHANED
          entry="unmanaged $b_mode blob $b_oid $b_commit $b_tree $b_scheme"$'\t'"$p"
        elif [ "$cur_matches_new" = yes ]; then
          # The adopter already holds exactly the new kit tuple (a merged
          # sidecar, say). Advancing the baseline is safe: the pathname was
          # already managed and current equals new bit for bit.
          status=ALIGNED
          entry="$new_managed_entry"
        elif [ "$new_matches_baseline" = yes ]; then
          status=LOCAL # their edit stands; the kit offers nothing newer
          entry="$prior_entry"
        else
          # Record the offer: a customized file never equals the kit's bytes, so
          # the older tuple would re-offer the same sidecar on every later run.
          # A replace still needs current to equal this tuple, which no edit does.
          status=CONFLICT
          sidecar=offer
          entry="$new_managed_entry"
        fi
      fi
      ;;
    unmanaged)
      # An unmanaged entry can never authorize a write, chmod, or delete. Its
      # tuple is only the kit version last offered at this pathname.
      if [ "$new_present" = no ] || [ "$new_matches_baseline" = yes ]; then
        entry="$prior_entry" # nothing newer to offer: silent
      elif [ "$cur_type" = absent ]; then
        status=DELETED
        entry="$new_unmanaged_entry"
      elif [ "$cur_matches_new" = yes ]; then
        status=LOCAL
        entry="$new_unmanaged_entry"
      else
        # Record the offer just made (as the none branch does): keeping the
        # older tuple would re-offer the same sidecar on every later run.
        status=COLLISION
        sidecar=offer
        entry="$new_unmanaged_entry"
      fi
      ;;
    none)
      # Never observed before, and in the union, so the kit ships it now.
      if [ "$cur_type" = absent ]; then
        if ancestors_are_dirs "$p"; then
          status=ADDED
          action=add
          entry="$new_managed_entry"
        else
          status=COLLISION
          note="a parent of $p is not a directory"
          entry="$new_unmanaged_entry"
          # A blocker this run REMOVES (a kit file-to-directory restructure) is
          # no adopter claim on $p, and a tombstone would block it for good:
          # record nothing so the next run installs it. Plan order is
          # path-sorted, so the blocker, a prefix of $p, is already classified.
          for ((j = 0; j < ${#plan_path[@]}; j++)); do
            if [ "${plan_path[$j]}" = "$blocking_rel" ] && [ "${plan_action[$j]}" = delete ]; then
              note="its parent $blocking_rel is removed in this run; rerun --upgrade to install it"
              entry=""
            fi
          done
        fi
      else
        status=COLLISION
        entry="$new_unmanaged_entry"
        if [ "$cur_matches_new" = no ]; then
          sidecar=offer
        fi
      fi
      ;;
  esac

  # Templates are files the adopter is EXPECTED to diverge from. Same action,
  # honest status: reporting them as conflicts on every run is the noise that
  # gets real conflicts skimmed past.
  if is_template "$p"; then
    case $status in
      CONFLICT | COLLISION) status=TEMPLATE ;;
    esac
    if [ "$status" = TEMPLATE ] && [ "$p" = ".github/copilot-instructions.md" ] &&
      [ "$cur_type" = file ] && is_generated_adapter "$target/$p" 2>/dev/null; then
      # Generated output: the correct refresh is rerunning the generator, and a
      # sidecar would only invite merging into a file the generator overwrites.
      sidecar=""
      note="generated file; rerun $generator from the project root instead of merging"
    fi
  fi

  # Sidecar viability is checked at plan time so dry-run reports it; the apply
  # re-validates with a no-clobber link. A sidecar name that aliases a kit or
  # manifest path is occupied by definition.
  if [ "$sidecar" = offer ]; then
    side_rel="$p.kit-new"
    find_manifest_index "$side_rel"
    find_source_index "$side_rel"
    if [ "$fm_index" -ge 0 ] || [ "$fs_index" -ge 0 ]; then
      sidecar=occupied
    else
      case $side_rel in
        "$manifest_rel" | "$manifest_rel".*) sidecar=occupied ;;
      esac
      if [ "$sidecar" = offer ]; then
        if ! ancestors_are_dirs "$side_rel" ||
          [ -e "$target/$side_rel" ] || [ -L "$target/$side_rel" ]; then
          sidecar=occupied
        fi
      fi
    fi
  fi

  case $status in
    CONFLICT | TEMPLATE | COLLISION | ORPHANED) human_action=yes ;;
  esac
  if [ "$sidecar" = occupied ]; then
    human_action=yes
    if [ "$own" != none ]; then
      entry="$prior_entry" # undelivered: keep the older tuple so a retry offers it
    fi
  elif [ -z "$sidecar" ] && [ -z "$note" ] &&
    { [ -e "$target/$p.kit-new" ] || [ -L "$target/$p.kit-new" ]; }; then
    # An offer is recorded once, but exit 0 with a sidecar on disk is the green
    # scripted upgrade that exit 9 exists to prevent.
    human_action=yes
    note="$p.kit-new is still on disk; merge what you want from it, then delete it"
  fi
  if [ "$status" = ADDED ] && [ -z "$note" ] && [ "$local_mode" = no ]; then
    # Left alone, this path is the next upgrade's exit 6.
    rule=$(ignored_by "$p")
    if [ -n "$rule" ]; then
      human_action=yes
      note="ignored by $rule, so git add -A skips it; stage it with git add -f"
    fi
  fi

  plan_path+=("$p")
  plan_status+=("$status")
  plan_action+=("$action")
  plan_sidecar+=("$sidecar")
  plan_new_oid+=("$new_raw")
  plan_new_mode+=("$new_mode")
  plan_cur_oid+=("$cur_oid")
  plan_cur_mode+=("$cur_mode")
  plan_entry+=("$entry")
  plan_prior_entry+=("$prior_entry")
  plan_note+=("$note")
done <<<"$union"

if [ "$local_mode" = yes ]; then
  local_rels=()
  prior_patterns=$(exclude_block_patterns "$exclude_file")
  for ((i = 0; i < ${#plan_entry[@]}; i++)); do
    rel=${plan_path[$i]}
    case ${plan_entry[$i]} in
      managed\ *) local_rels+=("$rel") ;;
      unmanaged\ *)
        # Orphaned edits stay private on every later run; collisions that were
        # never installed must keep their adopter's original visibility.
        if { [ -e "$target/$rel" ] || [ -L "$target/$rel" ]; } &&
          grep -qxF -- "$(exclude_patterns "$rel")" <<<"$prior_patterns"; then
          local_rels+=("$rel")
        fi
        ;;
    esac
  done
  check_shared_exclusions ${local_rels[@]+"${local_rels[@]}"}
fi

# --- Plan output ---------------------------------------------------------------
if [ "$source_dirty" = yes ]; then
  echo "note: source starter/ has uncommitted changes; upgrading to its working-tree bytes"
fi
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  [ -n "${plan_status[$i]}" ] || continue
  printf '%s\t%s\n' "${plan_status[$i]}" "${plan_path[$i]}"
done
# Notes are plan-time facts, so a dry run must show them too.
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  [ -n "${plan_note[$i]}" ] || continue
  echo "note: ${plan_path[$i]}: ${plan_note[$i]}"
done

# Exit 9 is a success that still needs a person; say so, because a wrapper
# running under set -e or check=True sees only a nonzero status.
if [ "$dry_run" = yes ]; then
  echo "Dry run: no changes made."
  if [ "$human_action" = yes ]; then
    echo "exit 9: applying this plan would leave the paths above needing your decision" >&2
    exit 9
  fi
  exit 0
fi

# --- Apply: stage --------------------------------------------------------------
# Stage every replacement and sidecar beside its destination, then verify the
# staged inode still equals the planned tuple: a source that changed after
# planning must abort rather than publish unplanned bytes.
plan_stage=()
plan_side_stage=()
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  plan_stage+=("")
  plan_side_stage+=("")
done
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  rel=${plan_path[$i]}
  dest="$target/$rel"
  src="$repo_root/starter/$rel"
  case ${plan_action[$i]} in
    replace | add)
      assert_unsymlinked_parents "$rel"
      assert_regular_source "starter/$rel"
      if [ "${plan_action[$i]}" = add ]; then
        mkdir -p "$(dirname "$dest")"
      fi
      copy_tmp=$(mktemp "$dest.XXXXXX")
      cp -p "$src" "$copy_tmp"
      if [ "$(mode_of "$copy_tmp")" != "${plan_new_mode[$i]}" ] ||
        [ "$(hash_landed "$copy_tmp")" != "${plan_new_oid[$i]}" ]; then
        echo "error: source changed during upgrade: starter/$rel" >&2
        exit 8
      fi
      plan_stage[i]=$copy_tmp
      copy_tmp=""
      ;;
  esac
  if [ "${plan_sidecar[$i]}" = offer ]; then
    side="$target/$rel.kit-new"
    assert_regular_source "starter/$rel"
    copy_tmp=$(mktemp "$side.XXXXXX")
    cp -p "$src" "$copy_tmp"
    if [ "$(mode_of "$copy_tmp")" != "${plan_new_mode[$i]}" ] ||
      [ "$(hash_landed "$copy_tmp")" != "${plan_new_oid[$i]}" ]; then
      echo "error: source changed during upgrade: starter/$rel" >&2
      exit 8
    fi
    plan_side_stage[i]=$copy_tmp
    copy_tmp=""
  fi
done

# --- Apply: claim and publish ----------------------------------------------------
# For each destructive action, atomically move the current file to a claim and
# re-check the claimed identity against the planned tuple. Only a claim that
# still IS what the plan authorized may be replaced or deleted; anything else
# is restored (no-clobber) or preserved at a reported recovery path. Never
# truncate, chmod, copy through, rm, or mv -f a destination in place.
updated=0
removed=0
added=0
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  rel=${plan_path[$i]}
  dest="$target/$rel"
  case ${plan_action[$i]} in
    replace | delete)
      claim=$(mktemp "$dest.claim.XXXXXX")
      if ! mv "$dest" "$claim" 2>/dev/null; then
        rm -f -- "$claim"
        echo "error: $rel vanished during upgrade; aborting" >&2
        exit 8
      fi
      # Register the claim before verifying it: an interrupt during the check
      # (a git subprocess) must still let the EXIT trap put the file back.
      # ponytail: an interrupt inside mv itself can still strand a claim; the
      # path was clean and committed (preflight), so git restore recovers it.
      claim_rels+=("$rel")
      claim_paths+=("$claim")
      claim_oids+=("${plan_cur_oid[$i]}")
      claim_modes+=("${plan_cur_mode[$i]}")
      if [ -L "$claim" ] || [ ! -f "$claim" ] ||
        [ "$(mode_of "$claim")" != "${plan_cur_mode[$i]}" ] ||
        [ "$(hash_landed "$claim")" != "${plan_cur_oid[$i]}" ]; then
        # The EXIT trap restores it no-clobber, or reports where it is kept.
        echo "error: $rel changed during upgrade; aborting" >&2
        exit 8
      fi
      if [ "${plan_action[$i]}" = replace ]; then
        if ! link "${plan_stage[$i]}" "$dest"; then
          echo "error: $rel reappeared during upgrade; aborting" >&2
          exit 8
        fi
        created_rels+=("$rel")
        created_modes+=("${plan_new_mode[$i]}")
        created_oids+=("${plan_new_oid[$i]}")
        created_stages+=("${plan_stage[$i]}")
        updated=$((updated + 1))
      else
        removed=$((removed + 1))
      fi
      ;;
    add)
      if ! link "${plan_stage[$i]}" "$dest"; then
        echo "error: $rel appeared during upgrade; aborting" >&2
        exit 8
      fi
      created_rels+=("$rel")
      created_modes+=("${plan_new_mode[$i]}")
      created_oids+=("${plan_new_oid[$i]}")
      created_stages+=("${plan_stage[$i]}")
      added=$((added + 1))
      ;;
  esac
done

# --- Apply: sidecars -------------------------------------------------------------
# A sidecar is a courtesy copy of the kit's version. It must never displace a
# second adopter path to explain the first, so publication is a no-clobber
# link and any failure downgrades to "occupied", never to an overwrite.
sidecars_written=""
sidecars_occupied=""
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  rel=${plan_path[$i]}
  case ${plan_sidecar[$i]} in
    offer)
      side="$target/$rel.kit-new"
      if [ -e "$side" ] || [ -L "$side" ] || ! link "${plan_side_stage[$i]}" "$side"; then
        sidecars_occupied="$sidecars_occupied  $rel.kit-new
"
        human_action=yes
        if [ -n "${plan_prior_entry[$i]}" ]; then
          plan_entry[i]=${plan_prior_entry[$i]}
        fi
      else
        created_rels+=("$rel.kit-new")
        created_modes+=("${plan_new_mode[$i]}")
        created_oids+=("${plan_new_oid[$i]}")
        created_stages+=("${plan_side_stage[$i]}")
        sidecars_written="$sidecars_written  $rel.kit-new
"
      fi
      ;;
    occupied)
      sidecars_occupied="$sidecars_occupied  $rel.kit-new
"
      ;;
  esac
done

# --- Apply: manifest last ---------------------------------------------------------
entries=""
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  [ -n "${plan_entry[$i]}" ] || continue
  entries="$entries${plan_entry[$i]}
"
done
manifest_tmp=$(mktemp "$manifest.XXXXXX")
chmod 644 "$manifest_tmp"
{
  echo "$manifest_marker"
  echo "# AUTO-GENERATED by tools/install-overlay.sh -- do not edit by hand."
  echo "# Commit this file. It is the only baseline an upgrade can trust, and it"
  echo "# cannot be reconstructed from the installed files alone."
  echo "# <ownership> <mode> <type> <blob-oid> <toolkit-commit> <starter-tree-oid> <raw|crlf><TAB><path>"
  echo "# managed = published by this tool; eligible for --upgrade while unchanged."
  echo "# unmanaged = adopter-owned pathname; never overwritten. Its tuple is only"
  echo "#             the kit version last offered at that path."
  printf '%s' "$entries" | LC_ALL=C sort -t$'\t' -k2,2
} >"$manifest_tmp"
if [ "$local_mode" = yes ]; then
  write_exclude_block ${local_rels[@]+"${local_rels[@]}"}
fi
manifest_claim=$(mktemp "$manifest.previous.XXXXXX")
if ! mv "$manifest" "$manifest_claim"; then
  echo "error: $manifest_rel changed during upgrade; refusing to overwrite it" >&2
  exit 6
fi
manifest_claimed=yes
current_manifest_oid=""
if [ -f "$manifest_claim" ] && [ ! -L "$manifest_claim" ]; then
  current_manifest_oid=$(hash_landed "$manifest_claim")
fi
if [ "$current_manifest_oid" != "$manifest_original_oid" ]; then
  echo "error: $manifest_rel changed during upgrade; refusing to overwrite it" >&2
  exit 6
fi
if ! link "$manifest_tmp" "$manifest"; then
  echo "error: $manifest_rel appeared during upgrade; refusing to overwrite it" >&2
  exit 6
fi
manifest_published=yes

# --- Post-publish: release claims and stages ---------------------------------------
# Claims are removed only after manifest publication and a final identity
# check: a claim that changed through an already-open descriptor is adopter
# data now, so it is preserved and reported, never unlinked.
recovery_list=""
for ((i = 0; i < ${#claim_rels[@]}; i++)); do
  claim=${claim_paths[$i]}
  if [ -f "$claim" ] && [ ! -L "$claim" ] &&
    [ "$(mode_of "$claim")" = "${claim_modes[$i]}" ] &&
    [ "$(hash_landed "$claim")" = "${claim_oids[$i]}" ]; then
    rm -f -- "$claim"
  else
    echo "warning: pre-upgrade ${claim_rels[$i]} changed after it was claimed; preserved at $claim" >&2
    recovery_list="$recovery_list  $claim
"
    human_action=yes
  fi
done
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  [ -z "${plan_stage[$i]}" ] || rm -f -- "${plan_stage[$i]}"
  [ -z "${plan_side_stage[$i]}" ] || rm -f -- "${plan_side_stage[$i]}"
done

if [ "$local_mode" = yes ]; then
  write_exclude_block ${local_rels[@]+"${local_rels[@]}"}
fi

# --- Summary ------------------------------------------------------------------------
if [ "$local_mode" = yes ] &&
  ! verify_local_exclusions ${local_rels[@]+"${local_rels[@]}"} ${created_rels[@]+"${created_rels[@]}"}; then
  human_action=yes
fi
echo "Upgrade complete: $updated updated, $added added, $removed removed."
if [ "$(hash_landed "$manifest")" != "$manifest_original_oid" ]; then
  if [ "$local_mode" = yes ]; then
    echo "Rewrote the baseline in $manifest_rel."
  else
    echo "Rewrote the baseline in $manifest_rel; commit it with the changes above."
  fi
fi
added_list=""
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  if [ "${plan_status[$i]}" = ADDED ] && [ "${plan_action[$i]}" = add ]; then
    added_list="$added_list  ${plan_path[$i]}
"
  fi
done
if [ -n "$added_list" ] && [ "$local_mode" = yes ]; then
  echo "Added files (local install):"
  printf '%s' "$added_list"
elif [ -n "$added_list" ]; then
  echo "Added files (untracked until you add them):"
  printf '%s' "$added_list"
fi
if [ -n "$sidecars_written" ]; then
  echo "Sidecars written (the kit's version, for you to merge and delete):"
  printf '%s' "$sidecars_written"
fi
if [ -n "$sidecars_occupied" ]; then
  echo "Sidecars NOT written (path occupied); compare against $repo_root/starter/ by hand:"
  printf '%s' "$sidecars_occupied"
fi
if [ -n "$recovery_list" ]; then
  echo "Recovery paths preserved (inspect and remove by hand):"
  printf '%s' "$recovery_list"
fi
# Only docs/ai/PROJECT-CONTEXT.md is inlined into generated adapters, so only
# a change to it stales them.
for ((i = 0; i < ${#plan_path[@]}; i++)); do
  if [ "${plan_path[$i]}" = "docs/ai/PROJECT-CONTEXT.md" ]; then
    if [ "${plan_status[$i]}" = UPDATED ]; then
      echo "note: docs/ai/PROJECT-CONTEXT.md changed; rerun $generator from the project root now if you use generated adapters"
    elif [ "${plan_sidecar[$i]}" = offer ] && [ -n "$sidecars_written" ]; then
      case "$sidecars_written" in
        *"docs/ai/PROJECT-CONTEXT.md.kit-new"*)
          echo "note: rerun $generator from the project root after you merge docs/ai/PROJECT-CONTEXT.md.kit-new"
          ;;
      esac
    fi
  fi
done

if [ "$human_action" = yes ]; then
  echo "exit 9: upgrade applied; the paths reported above still need your decision" >&2
  exit 9
fi
exit 0
