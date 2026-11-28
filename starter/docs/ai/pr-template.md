<!-- An example pull request template from ai-toolkit. GitHub does not read this
     path, so it changes nothing until your team adopts it: see "Optional: pull
     request template" in the kit's SETUP.md. Agents drafting a pull request
     description use the repository's own template when it has one, and this
     example otherwise (AGT-08 in docs/ai/standards.md).
     Fill every section, or replace its body with one line saying why it is left
     out. Delete these comments. -->

## In plain terms

<!-- Two to four sentences for a reader who doesn't know the code: the problem,
     what changes for the people who use the software, and any risk or follow-up.
     No jargon, no file, function or flag names. -->

## What changed

<!-- The technical description. Link the issue or ticket. -->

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

## Validation

<!-- Commands run and what they showed, CI links, and what was not tested. -->

## How to test

<!-- Or one line saying why there is nothing to try by hand. -->

**Setup**

**Checks**

- [ ] <!-- One check per user-visible change: the steps. -->
  **Expect:** <!-- What you should see. -->

**Not failures**

<!-- Known behavior a tester should not report. -->

## Checklist

- [ ] Every AI-assisted change was read by a person before commit (`docs/ai/safety-rules.md`).
- [ ] Tests cover the change, or this description says why not.
- [ ] Any secrets in tests or fixtures are fake.
