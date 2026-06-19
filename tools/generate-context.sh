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
  # shellcheck disable=SC2016  # backticks are literal markdown code spans
  printf '%s\n' \
    '' \
    '<!-- BEGIN GENERATED REVIEW CYCLE -->' \
    '## Review' \
    '' \
    'When asked to review changes, follow `docs/ai/review/core-review.md` (lean 2-pass):' \
    'Pass 1 = broad structured review -> findings; Pass 2 = adversarial self-check.' \
    'Run Pass 2 immediately after Pass 1, in the same session — it challenges Pass 1'"'"'s own findings.' \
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
