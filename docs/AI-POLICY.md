# AI Policy Reference

This kit is NOT policy. Consult your organization's current AI policy before using AI on company or client work.

## Where the policy goes

Each project names the AI policy that applies to it in `docs/ai/PROJECT-CONTEXT.md`, section 7 (Data sensitivity): a link, or an explicit statement that no organization policy applies. Every workflow reads that file, so the reference sits where both people and assistants already look. The installed `docs/ai/safety-rules.md` points there.

The kit never ships a policy, because:

1. Organizational AI policies change frequently.
2. The policy that applies to your engagement may differ from the corporate default.
3. Shipping a stale policy link is more dangerous than shipping no link — it creates false confidence.

## Who owns it

The adopting project's lead names the policy in section 7 and keeps the link current. The kit maintainer owns the kit and its safety guidance, not any project's policy.

## If section 7 names no policy

If section 7 neither links a policy nor says none applies, **stop and check** before proceeding with AI-assisted work on company or client projects. The absence of a link means you do not have a verified policy reference for this project. Do not proceed on regulated, client, or sensitive-data work without one.

A missing policy link does not block report approval the way unanswered data sensitivity does (an unreviewed section 7 shows a notice and does not block while `sensitive_paths` lists at least one glob; with an empty list it blocks): the kit cannot check whether a link is current, and a gate would invite pasting any link to get past it.

## What to link

Typical content includes:
- A link to the current AI acceptable-use policy (internal wiki, document store, etc.)
- The approved-tools list, or a link to it
- Any project- or contract-specific restrictions (e.g., "no cloud AI on this engagement")
- The escalation contact for AI policy questions

## Related

- [SAFETY.md](SAFETY.md) — practical safety guidelines for developers using this kit
