# Common AI Pitfalls

Six failure modes that catch teams off guard, each with a one-line dodge.

---

## 1. Hallucination

The model states a fact, package name, API method, or config value with high confidence
and it is simply wrong. The output looks plausible and compiles; nothing breaks until
runtime or review.

**Dodge:** treat every non-trivial factual claim as "check the source" — verify packages
on the real registry, verify API shapes against the actual docs, verify command flags
in the man page.

---

## 2. Over-trust

The developer reads the output, sees that it looks reasonable, and ships it without
running it. "The AI wrote it" is not a review.

**Dodge:** always run the code, run the tests, and read destructive commands before
executing them — no exceptions, regardless of how confident the output sounds.

---

## 3. Context rot

The AI context file was filled in at project start and never updated. Six months later
it describes a different stack, stale module names, or deleted paths. The model reasons
confidently from outdated facts.

**Dodge:** treat `docs/ai/PROJECT-CONTEXT.md` like a living document — update it when
the stack, conventions, or sensitive paths change, not just at setup.

---

## 4. Anchoring

The model's first response to a question becomes the answer even if it is wrong. Follow-up
prompts polish the original response rather than re-examining its premise. Large diffs get
reviewed with the assumption that the approach is sound.

**Dodge:** before refining, ask the model to argue against its own answer; or reset the
session and re-ask the question cold before committing to the direction.

---

## 5. Over-engineered output

Given an open-ended prompt, the model produces the largest, most complete, most generalized
solution it can imagine — adding abstractions, extension points, and config flags for
requirements that do not exist yet.

**Dodge:** constrain the prompt to the actual requirement ("solve exactly this, nothing more"),
then trim aggressively in review — anything not required by a current test or use case is a
liability until it is needed.

---

## 6. Self-graded output

The assistant produces both the findings *and* the verdict on those findings, and whatever
consumes the output takes the verdict at face value. This is over-trust (§2) moved into
the tooling: the human is no longer the one being fooled, the pipeline is.

It fails quietly, which is what makes it dangerous. A review can list three problems and
still report `APPROVE`; a report can declare a mandatory escalation trigger "not fired"
while its own contents say it must fire. Nothing errors. The output looks complete, and
the more polished the presentation, the less likely anyone re-derives the conclusion by
hand.

The same shape appears in evidence claims. "I read the file and this line is there" is a
statement about what the model did, not proof that it did it — a fabricated quote and a
real one are indistinguishable in the output unless something checks.

**Dodge:** never let the model's own summary be the thing that gates. Derive the gate from
the findings with a program, keep the model's stated verdict as a labelled comparison, and
surface any disagreement loudly. Where a claim cannot be checked, label it as
unverified rather than letting it read as confirmed. `starter/tools/render_report.py` is
this kit's worked example — see the Report Layer section in `ARCHITECTURE.md`.
