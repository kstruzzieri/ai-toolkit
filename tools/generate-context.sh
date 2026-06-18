#!/usr/bin/env bash
# generate-context.sh — generate tool adapters from the neutral contract.
# Contract: docs/ai/PROJECT-CONTEXT.md (+ task-packs, review, safety-rules, ai-kit.yaml).
# Adapters: CLAUDE.md, AGENTS.md, GEMINI.md, .github/copilot-instructions.md.
set -euo pipefail

STANDARDS="docs/ai/PROJECT-CONTEXT.md"
if [ ! -f "$STANDARDS" ]; then
  echo "Error: $STANDARDS not found. Create your project context first." >&2
  exit 1
fi

emit_review_cycle_block() {
  local pass2_cold="$1"
  # shellcheck disable=SC2016  # backticks are literal markdown code spans
  printf '%s\n' \
    '' \
    '<!-- BEGIN GENERATED REVIEW CYCLE -->' \
    '## Review' \
    '' \
    'When asked to review changes, follow `docs/ai/review/core-review.md` (lean 2-pass):' \
    'Pass 1 = broad structured review -> findings; Pass 2 = adversarial self-check.' \
    "$pass2_cold" \
    'Tag findings per `docs/ai/review/review-rubric.md` (severity + why + fix).' \
    '' \
    'Always verify the diff with `git diff` before reviewing.' \
    '<!-- END GENERATED REVIEW CYCLE -->'
}

emit_adapter() {
  local outfile="$1" title="$2" pass2_cold="$3"
  mkdir -p "$(dirname "$outfile")"
  {
    echo "# $title"
    echo ""
    echo "<!-- AUTO-GENERATED from $STANDARDS — do not edit; run tools/generate-context.sh -->"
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
    emit_review_cycle_block "$pass2_cold"
  } > "$outfile"
  echo "  Generated $outfile"
}

echo "Generating adapters from $STANDARDS..."
emit_adapter "CLAUDE.md" "CLAUDE.md" 'Pass 2 must use a fresh context (no carryover from pass 1).'
emit_adapter "AGENTS.md" "AGENTS.md" 'Pass 2 must use a fresh agent context (no carryover from pass 1).'
# shellcheck disable=SC2016
emit_adapter "GEMINI.md" "GEMINI.md" 'Pass 2 must use a fresh session — start a new `gemini` invocation in a clean terminal.'
# shellcheck disable=SC2016
emit_adapter ".github/copilot-instructions.md" "Copilot Instructions" 'Pass 2 must use a fresh session — open a new Copilot chat (or a new `copilot` invocation) before pass 2.'
echo "Done."
