# Copilot Instructions

<!-- A pointer, not a generated adapter. tools/generate-context.sh is
     deliberately not run in this repo: its output inlines a whole contract and
     references docs/ai/safety-rules.md, ai-kit.yaml, task-packs/, and review/ --
     none of which exist at this repo's root. starter/ IS the overlay this kit
     ships; installing it here would duplicate 30 generated artifacts and create
     a second surface to drift. Edit this file by hand.

     Note: this is the toolkit's OWN root file. The adopter-facing template is
     starter/.github/copilot-instructions.md, which the invocation generator
     writes a marker-bounded index into. This file is never touched by it. -->

Read `docs/ai/PROJECT-CONTEXT.md` before making changes: conventions, code
standards, the green bar, data sensitivity, and known footguns.

Read `docs/DECISIONS.md` before "fixing" anything that looks like an oversight.
Several deliberate choices there are indistinguishable from bugs from the
outside, and each records the failure it prevents.

This kit is harness-agnostic. Claude Code, OpenAI Codex, and GitHub Copilot are
peers; a change made for one is made for all three.
