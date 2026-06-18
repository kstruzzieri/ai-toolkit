# Pack: Optimize Performance

Use this pack when you have a measured performance problem and need to identify the bottleneck, propose a targeted change, and verify that the change improves the metric. Do not use this pack for speculative optimization — run this pack only when you have a measurement that shows a real problem.

The rule is: measure first, change second, measure again. An optimization that is not verified by measurement is a guess dressed as an improvement.

---

## Inputs

- **Symptom**: a description of the observed performance problem. Be specific: which operation is slow, what the measured latency or throughput is, and under what conditions the problem appears.
- **Measurement**: the output of a profiler, benchmark, or timing tool that confirms the problem. A gut feeling is not a measurement. If you do not have a measurement, produce one before running this pack.
- **Acceptable target**: the specific metric value that would constitute a fix. For example: "p99 latency under 200ms" or "batch completes in under 10 seconds for 50,000 rows." Without a target, there is no way to know when to stop.

---

## Required context

Paste the following into your AI chat before or alongside the prompt:

1. The contents of `docs/ai/PROJECT-CONTEXT.md` (sections 2, 3, 4, 5, and 6: architecture, build/run commands, test flow, conventions, and code standards). The AI must understand the runtime environment and the constraints it operates under.
2. The profiler or benchmark output in full. Do not summarize it — the AI needs the raw numbers and hotspot trace to identify the correct bottleneck.
3. The full source of the function, method, or module identified as the hotspot. Do not truncate it.
4. The test file(s) that cover the hotspot, if they exist. Changes to performance-critical code must not regress correctness. If no tests exist, note this explicitly — optimization of untested code carries higher risk.

---

## Prompt

```
You are optimizing a specific, measured performance problem. Do not suggest architectural rewrites, library replacements, or infrastructure changes unless the profiler output directly points to them as the bottleneck. Stay within the scope of the identified hotspot.

Symptom:
{{ description of the problem }}

Measurement:
{{ paste profiler or benchmark output }}

Acceptable target:
{{ the specific metric value that constitutes a fix }}

Using the project context and the hotspot source provided, produce the following:

1. Bottleneck identification: name the specific function, loop, query, or operation that is responsible for the measured cost. Quote the relevant lines. If the profiler output points to multiple candidates, rank them by measured contribution and explain your ranking.

2. Proposed change: describe the change to make. State:
   - What the change is, in one sentence.
   - Why this change addresses the identified bottleneck specifically (not performance in general).
   - What the change does not touch — name any related code that should remain unchanged.
   - Any trade-off the change introduces: increased memory use, reduced readability, new failure modes, or narrowed correctness guarantees.

3. Before/after verification method: describe exactly how to confirm the improvement. Specify:
   - The command or benchmark configuration to run.
   - The metric to record (latency, throughput, memory, CPU time).
   - The condition under which the measurement is valid (data size, concurrency level, environment).

Do not produce code in this response. Produce only the analysis and plan. If the profiler output does not clearly identify a bottleneck, say so explicitly rather than guessing.
```

---

## Expected output

A structured response with three labeled sections: Bottleneck identification, Proposed change, and Before/after verification method.

- Bottleneck identification names a specific location with quoted lines — not a general category like "database calls."
- Proposed change explains the trade-offs honestly. An optimization that has no trade-offs is suspect; real performance improvements usually exchange one resource for another.
- Before/after verification method is specific enough to reproduce. A vague instruction like "run the benchmark again" is not sufficient.

If the AI cannot identify a specific bottleneck from the profiler output, do not proceed. Produce a more detailed profiler trace before re-running this pack.

---

## Verification steps

1. Before applying any change, record the baseline measurement using the method described in the Before/after verification method section. Write it down. Do not rely on memory.
2. Apply the proposed change to a clean branch.
3. Run the full test suite using the commands in `docs/ai/ai-kit.yaml` (`test_commands`). All tests must pass. A performance improvement that breaks correctness is not an improvement.
4. Run the verification measurement described in the AI's output. Record the result alongside the baseline.
5. Compare the result against the acceptable target stated in Inputs. If the target is not met, do not merge — re-profile with the change applied and identify the next bottleneck rather than stacking further changes on top of an incomplete one.
6. If the change touches a path that matches a `docs/ai/ai-kit.yaml` `sensitive_paths` glob, run `advanced/security-check.md` on the diff before merging — performance optimizations in data-handling code (e.g., batch queries, bulk exports) can inadvertently weaken access controls.

---

## Escalation triggers

Stop and escalate to a senior developer or architect before applying the change if:

- The proposed change requires modifying a query, stored procedure, or migration that affects a production database — changes to persistent storage require a migration plan and human review regardless of their performance motivation.
- The change alters a shared utility, cache layer, or data pipeline used by more than the identified hotspot — the blast radius extends beyond the performance fix and requires a broader review.
- The before/after measurement shows that the target is met but previously passing tests have regressed — correctness is not negotiable for a performance change; revert and escalate.
- The proposed change's trade-off section names a new failure mode (e.g., data loss under partial failure, stale cache serving incorrect results) — the failure mode must be reviewed and explicitly accepted by the team before the change ships.
- The profiler output points to a third-party library as the bottleneck rather than project code — upgrading or replacing a dependency requires a separate evaluation; do not do it as a side effect of a performance fix.
