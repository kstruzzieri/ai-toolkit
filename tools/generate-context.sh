#!/usr/bin/env bash
# generate-context.sh — generate tool adapters from the neutral contract.
# Contract: docs/ai/PROJECT-CONTEXT.md (+ task-packs, review, safety-rules, ai-kit.yaml).
# Adapters: CLAUDE.md, AGENTS.md, GEMINI.md, .github/copilot-instructions.md.
set -euo pipefail

# Refuse to run at the toolkit's own root. This is never a valid generation target:
# its root pointers are hand-written and its complete adopter contract exists only
# under starter/. Adopters run this from their own project root.
if [ -f "tools/generate_invocations.py" ] && [ -d "starter/docs/ai" ]; then
  echo "Error: this is the ai-toolkit checkout itself, not an adopter project." >&2
  echo "       starter/ is the overlay; the root adapter files here are hand-written." >&2
  echo "       Run this from your own project root instead." >&2
  exit 1
fi

STANDARDS="docs/ai/PROJECT-CONTEXT.md"
if [ ! -f "$STANDARDS" ]; then
  echo "Error: $STANDARDS not found. Create your project context first." >&2
  exit 1
fi

# The generator lives in the kit checkout, not in the project it writes to.
GENERATED_MARKER="<!-- AUTO-GENERATED from $STANDARDS — do not edit; run path/to/ai-toolkit/tools/generate-context.sh -->"
# The marker through v0.2.0. Adapters that carry it are still this generator's output.
LEGACY_GENERATED_MARKER="<!-- AUTO-GENERATED from $STANDARDS — do not edit; run tools/generate-context.sh -->"
ADAPTERS=("CLAUDE.md" "AGENTS.md" "GEMINI.md" ".github/copilot-instructions.md")
TOOLKIT_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
STARTER_COPILOT="$TOOLKIT_ROOT/starter/.github/copilot-instructions.md"
# Untouched Copilot templates of released kit versions, as Git blob IDs of their LF
# form: a project keeps the one it installed until it first generates. When
# starter/.github/copilot-instructions.md changes after a release, add that release's
# blob here; the test over every release tag fails until you do.
RELEASED_COPILOT_TEMPLATES="9ccd409c76db6e621364429b9a311a409728fa4c 7ebc8610509d3869342af17edaf51d090f74d533 dbb6e7fe2f75ff57d72fa39a0eacebb708046690 37a3c1ac7223e10653918755beb1a6263fc1cf3f"

# A marker on a line of its own makes a file generated output; a CR before the LF is a
# Windows checkout, not an edit. install-overlay.sh applies the same rule, so its
# "rerun the generator" note never sends someone here to be refused.
is_generated() {
  local line
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    if [ "$line" = "$GENERATED_MARKER" ] || [ "$line" = "$LEGACY_GENERATED_MARKER" ]; then
      return 0
    fi
  done <"$1"
  return 1
}

lf_blob() {
  sed $'s/\r$//' "$1" | git -C "$TOOLKIT_ROOT" hash-object --stdin
}

is_untouched_copilot_template() {
  local blob
  blob=$(lf_blob "$1") || return 1
  case " $RELEASED_COPILOT_TEMPLATES " in *" $blob "*) return 0 ;; esac
  [ -f "$STARTER_COPILOT" ] && [ "$blob" = "$(lf_blob "$STARTER_COPILOT")" ]
}

# Preflight every output before writing any of them. Generated adapters are disposable;
# hand-written files and symlinks are not.
for adapter in "${ADAPTERS[@]}"; do
  parent=$(dirname "$adapter")
  if [ ! -L "$parent" ] &&
     { [ ! -e "$parent" ] || [ -d "$parent" ]; } &&
     [ ! -L "$adapter" ]; then
    if [ ! -e "$adapter" ]; then
      continue
    fi
    if [ "$adapter" = ".github/copilot-instructions.md" ] && [ -f "$adapter" ] &&
       is_untouched_copilot_template "$adapter"; then
      continue
    fi
    if [ -f "$adapter" ] && is_generated "$adapter"; then
      continue
    fi
  fi
  echo "Error: refusing to overwrite non-generated adapter: $adapter" >&2
  echo "       Merge or remove it deliberately, then rerun." >&2
  exit 1
done

emit_review_cycle_block() {
  # shellcheck disable=SC2016  # backticks are literal markdown code spans
  printf '%s\n' \
    '' \
    '<!-- BEGIN GENERATED REVIEW CYCLE -->' \
    '## Review' \
    '' \
    'When asked to review changes, follow `docs/ai/review/core-review.md` (lean 2-pass):' \
    'Pass 1 = broad structured review -> findings; Pass 2 = adversarial self-check.' \
    'Run Pass 2 immediately after Pass 1, in the same session — it challenges Pass 1'"'"'s own findings and tries to break the change.' \
    'Tag findings per `docs/ai/review/review-rubric.md` (severity + why + fix).' \
    '' \
    'Always verify the diff with `git diff` before reviewing.' \
    '<!-- END GENERATED REVIEW CYCLE -->'
}

emit_adapter() {
  local outfile="$1" title="$2"
  mkdir -p "$(dirname "$outfile")"
  {
    echo "# $title"
    echo ""
    echo "$GENERATED_MARKER"
    echo ""
    cat "$STANDARDS"
    # shellcheck disable=SC2016  # backticks are literal markdown code spans
    printf '%s\n' \
      '' \
      '## Working with this project' \
      '' \
      'Before any change, follow `docs/ai/safety-rules.md` and check `docs/ai/ai-kit.yaml`.' \
      'Reusable task prompts live in `docs/ai/task-packs/` (see `PACKS.md`).' \
      'Run the lean review in `docs/ai/review/core-review.md` before you commit.'
    emit_review_cycle_block
  } > "$outfile"
  echo "  Generated $outfile"
}

echo "Generating adapters from $STANDARDS..."
emit_adapter "CLAUDE.md" "CLAUDE.md"
emit_adapter "AGENTS.md" "AGENTS.md"
emit_adapter "GEMINI.md" "GEMINI.md"
emit_adapter ".github/copilot-instructions.md" "Copilot Instructions"
echo "Done."
