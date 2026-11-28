<!-- The kit's own pull request template. Adopters get an inactive example at
     starter/docs/ai/pr-template.md instead (docs/DECISIONS.md, Pull Request Shape).
     Fill every section, or replace its body with one line saying why it is left
     out. Delete these comments. -->

## In plain terms

<!-- Two to four sentences for a reader who doesn't know the code: the problem,
     what changes for the people who use the kit, and any risk or follow-up. No
     jargon, no file, function or flag names. -->

## What changed

<!-- The technical description. Link the issue: "Closes #N" or "Refs #N". -->

## Decisions

<!-- The approach chosen and why, the ones rejected and why not, and what was
     deliberately left out of scope. -->

## Needs a human call

<!-- Choices the author is not confident in, or that a review disputed, each with
     the options and what each would change. This is where reviewers are asked to
     weigh in. Delete the section if there are none. -->

## Found, not fixed

<!-- Optional. Problems noticed along the way and left alone, with where each is
     tracked. Delete the section if there are none. -->

## Adopter impact

<!-- "None" is a valid answer. Otherwise cover a fresh install and an existing one:
     - Installed paths, commands, defaults, gates and platform requirements that change.
     - What happens to untouched, customized, deleted and colliding files, and which
       installer statuses or sidecars to expect.
     - What an adopter must do: merge a sidecar, regenerate adapters, change
       configuration, upgrade by hand.
     - Whether a compatibility promise is affected; link the migration or Breaking
       changelog entry. -->

## Validation

<!-- Commands run and what they showed, CI links, and the surfaces that were not
     tested (a harness, a platform, a live run). -->

## How to test

<!-- Or one line saying why there is nothing to try by hand. -->

**Setup**

**Checks**

- [ ] <!-- One check per user-visible change: the steps. -->
  **Expect:** <!-- What you should see. -->

**Not failures**

<!-- Known behavior a tester should not report. -->

## Checklist

- [ ] The change is made for Claude Code, Codex and Copilot alike.
- [ ] The prebuilt skills were regenerated with `tools/generate_invocations.py` if
  `starter/docs/ai/invocations.yaml` changed.
- [ ] `CHANGELOG.md` is updated under `## Unreleased`.
- [ ] Any secrets in tests or fixtures are fake.
