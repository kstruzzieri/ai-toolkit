"""ai-plan-feature records: the Unknowns grammar and the gate derived from it.

A plan reports steps, not severity findings, so its gate comes from its Unknowns: each is
marked blocking or non-blocking, and any blocking one derives NEEDS_HUMAN_REVIEW and is
named on stderr and on the page. The section is required for ai-plan-feature, rejected
under any other workflow, and an empty one must say `unknowns: none`.
"""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "starter" / "tools" / "render_report.py"
PLAN_PACK = REPO_ROOT / "starter" / "docs" / "ai" / "task-packs" / "advanced" / "plan-feature.md"


def _load_module():
    spec = importlib.util.spec_from_file_location("render_report", TOOL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


PLAN = """# Report: Plan for CSV export of the orders list

workflow: ai-plan-feature
pack: docs/ai/task-packs/advanced/plan-feature.md
target: CSV export of the orders list, entry point src/orders/views.py
assistant: Claude Code / claude-opus-5
generated: 2026-11-30T15:10:00Z
ai_stated_verdict: APPROVE

## Context

loaded: docs/ai/PROJECT-CONTEXT.md

## Findings

findings: none

## Unknowns

- non-blocking: The column order; the feature description names the columns
  but not their order, and any order meets it.
- non-blocking: Whether the file name carries a date.

## Verification

- human: Count the callers of OrderQuery.filter and compare with the Blast radius.

## Escalation

- asserted: Step 2 changes OrderQuery.filter, which three other views call.

## Next
"""

BLOCKING = PLAN.replace("- non-blocking: Whether the file name",
                        "- blocking: Whether archived orders are in scope; a different "
                        "answer adds a step.\n- non-blocking: Whether the file name", 1)


def _unknowns(text, body):
    start = text.index("## Unknowns\n") + len("## Unknowns\n")
    return text[:start] + body + text[text.index("\n## Verification"):]


# --- pack and guide -----------------------------------------------------------


def test_plan_save_permission_triggers_writing_and_validation():
    text = " ".join(PLAN_PACK.read_text(encoding="utf-8").split())
    assert "Saving a report record is allowed" in text
    assert "write the .txt file and validate it before the final reply" in text.replace("`", "")
    assert "keep the record in chat" in text


def test_the_format_guide_extends_save_permission_to_plan_records():
    guide = (REPO_ROOT / "starter/docs/ai/report-format.md").read_text(encoding="utf-8")
    opening = " ".join(guide.split("## Grammar", 1)[0].split())
    assert "For `ai-debug` and `ai-plan-feature`, explicit permission" in opening


def _plan_sections():
    """The pack, the guide's "Plan records" section, and the pack's copy in PACKS.md."""
    guide = (REPO_ROOT / "starter/docs/ai/report-format.md").read_text(encoding="utf-8")
    cheatsheet = (PLAN_PACK.parent.parent / "PACKS.md").read_text(encoding="utf-8")
    sections = [PLAN_PACK.read_text(encoding="utf-8"),
                guide.split("## Plan records", 1)[1].split("\n## ", 1)[0],
                cheatsheet.split("# Pack: Plan Feature", 1)[1]]
    return [" ".join(s.split()) for s in sections]


def test_an_unfilled_template_is_not_missing_context_where_a_plan_run_reads():
    """A live Copilot run read only "Plan records", wrote `missing:` for the unfilled
    PROJECT-CONTEXT.md sections, and floored a plan that had nothing blocking. The general
    rule elsewhere in the guide did not reach it, so the plan sections state it too."""
    rule = ("An unfilled template section is not by itself missing context: note it on "
            "that file's `loaded:` line.")
    for section in _plan_sections():
        assert rule in section
        assert "derives `NEEDS_HUMAN_REVIEW`" in section


def test_plan_final_reply_contract_is_visible_in_the_pack_and_guide():
    for section in _plan_sections():
        assert "include the complete report record in the final reply" in section
        assert "quote the renderer's derived verdict and exit status in the final reply" in section


def test_a_feature_that_names_no_consumer_still_gets_a_plan():
    """The pack sent every entry point without a named consumer to `Deferred:`, including
    the one the person asked for, and told the reader to clarify a vague description first.
    A live VS Code run stopped to ask for the consumer and ended with no plan or record."""
    packs = [s for s in _plan_sections() if "You are creating an implementation plan" in s]
    assert len(packs) == 2  # the pack and its copy in PACKS.md
    for section in packs:
        for phrase in [
            "An entry point the feature description asks for stays a step when no consumer is "
            "named: list the missing consumer as an Unknown.",
            "Any other entry point without a named consumer is not a step",
            "A test is not a consumer.",
            "rather than assuming or stopping to ask",
            "Every run ends with a plan.",
            "Confirm every requirement in the description is addressed by at least one step.",
            "Finish every plan with its **report record**",
        ]:
            assert phrase in section, phrase
        assert "clarify it before running this pack" not in section
        assert "or named on the `Deferred:` line" not in section


# --- parse --------------------------------------------------------------------


def test_a_plan_record_parses_with_its_unknowns_in_order():
    rr = _load_module()
    rec = rr.parse_record(BLOCKING)
    assert [mark for mark, _ in rec.unknowns] == ["non-blocking", "blocking", "non-blocking"]
    # A two-space continuation joins the line above, as everywhere else in a record.
    assert rec.unknowns[0][1].endswith("names the columns but not their order, and any "
                                       "order meets it.")


def test_unknowns_none_declares_no_unknowns():
    rr = _load_module()
    rec = rr.parse_record(_unknowns(PLAN, "unknowns: none\n"))
    assert rec.unknowns == []
    assert rr.derive_verdict(rec) == "APPROVE"


def test_the_unknowns_section_is_required_for_ai_plan_feature():
    rr = _load_module()
    text = PLAN[:PLAN.index("## Unknowns")] + PLAN[PLAN.index("## Verification"):]
    with pytest.raises(rr.RecordError, match="requires a '## Unknowns' section"):
        rr.parse_record(text)


@pytest.mark.parametrize("workflow", ["ai-review", "ai-explain", "ai-debug"])
def test_the_unknowns_section_is_rejected_under_any_other_workflow(workflow):
    rr = _load_module()
    text = PLAN.replace("workflow: ai-plan-feature", f"workflow: {workflow}")
    if workflow == "ai-debug":
        # A debug record must hold its own chain, so only the Unknowns are wrong here.
        text = text.replace("## Unknowns", "## Debug chain\n\n### H1\nstatus: OPEN\n"
                            "claim: c\nbasis: b\n\n## Unknowns")
    with pytest.raises(rr.RecordError, match="only valid with workflow: ai-plan-feature"):
        rr.parse_record(text)


def test_an_empty_unknowns_section_is_an_error_not_an_approval():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="unknowns: none"):
        rr.parse_record(_unknowns(PLAN, "\n"))


def test_unknowns_none_beside_an_unknown_is_an_error():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="unknowns: none"):
        rr.parse_record(_unknowns(PLAN, "unknowns: none\n- blocking: x\n"))


@pytest.mark.parametrize("line", [
    "- Blocking: x",
    "- BLOCKING: x",
    "- non_blocking: x",
    "- nonblocking: x",
    "- non blocking: x",
    "- Non-blocking: x",
    "- blocker: x",
    "- open: x",
    "- x",
    "blocking: x",
    "unknowns: None",
])
def test_a_near_miss_mark_is_an_error_that_names_the_spelling(line):
    """Read as anything, a misspelled `blocking` would be the one mark that must not drop."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match=r"'- blocking: <unknown>'"):
        rr.parse_record(_unknowns(PLAN, line + "\n"))


@pytest.mark.parametrize("mark", ["blocking", "non-blocking"])
def test_an_unknown_needs_its_text(mark):
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="empty"):
        rr.parse_record(_unknowns(PLAN, f"- {mark}:\n"))


def test_a_block_heading_in_unknowns_is_an_error():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="Findings or Debug chain"):
        rr.parse_record(_unknowns(PLAN, "### U1\n- blocking: x\n"))


@pytest.mark.parametrize("variant", ["/ai-plan-feature", "$ai-plan-feature",
                                     "AI-Plan-Feature", "ai_plan_feature"])
def test_a_variant_plan_workflow_name_is_rejected(variant):
    """Read as a review record, it would approve on findings: none with no Unknowns."""
    rr = _load_module()
    text = PLAN.replace("workflow: ai-plan-feature", f"workflow: {variant}")
    text = text[:text.index("## Unknowns")] + text[text.index("## Verification"):]
    with pytest.raises(rr.RecordError, match="workflow: ai-plan-feature"):
        rr.parse_record(text)


# --- derive -------------------------------------------------------------------


def test_only_non_blocking_unknowns_derive_approve():
    rr = _load_module()
    rec = rr.parse_record(PLAN)
    assert rr.plan_gate_gaps(rec) == []
    assert rr.derive_verdict(rec) == "APPROVE"
    assert rr.verdict_disagreement(rec) is None


def test_one_blocking_unknown_needs_human_review_and_is_named():
    rr = _load_module()
    rec = rr.parse_record(BLOCKING)
    assert rr.plan_gate_gaps(rec) == [
        "blocking unknown: Whether archived orders are in scope; a different answer adds a "
        "step."]
    assert rr.derive_verdict(rec) == "NEEDS_HUMAN_REVIEW"


def test_findings_and_missing_context_still_gate_a_plan_record():
    rr = _load_module()
    high = PLAN.replace("findings: none", "### F1\nseverity: High\nlocation: src/orders.py:9\n"
                        "why_it_matters: w\nsuggested_fix: f")
    assert rr.derive_verdict(rr.parse_record(high)) == "REQUEST_CHANGES"
    missing = PLAN.replace("loaded: docs/ai/PROJECT-CONTEXT.md", "missing: data sensitivity")
    assert rr.derive_verdict(rr.parse_record(missing)) == "NEEDS_HUMAN_REVIEW"


def test_a_plan_record_gets_no_reviewer_independence_notice():
    """A plan reviews no change, so there is no author whose work it could be grading."""
    rr = _load_module()
    assert not rr.independence_unestablished(rr.parse_record(PLAN))


# --- render -------------------------------------------------------------------


def _html(rr, text, tmp_path):
    rec = rr.parse_record(text)
    rr.classify(rec.findings, [], root=tmp_path)
    return rr.render(rec)


def test_every_unknown_renders_with_its_mark(tmp_path):
    rr = _load_module()
    html = _html(rr, PLAN, tmp_path)
    section = html[html.index("<h3>Unknowns</h3>"):].split("</section>")[0]
    assert section.count(">non-blocking</span>") == 2
    assert "Whether the file name carries a date." in section
    assert "Gate met" in section


def test_the_page_names_the_blocking_unknown(tmp_path):
    rr = _load_module()
    html = _html(rr, BLOCKING, tmp_path)
    assert re.search(r'<h2 class="hero-verdict">NEEDS_HUMAN_REVIEW</h2>', html)
    section = html[html.index("<h3>Unknowns</h3>"):].split("</section>")[0]
    assert ("Gate not met: blocking unknown: Whether archived orders are in scope; a "
            "different answer adds a step.</p>") in section
    banner = html.split('<div class="verdict-disagreement lenient">', 1)[1].split("</div>", 1)[0]
    assert "blocking unknown: Whether archived orders are in scope" in banner
    assert "findings and context" not in banner


def test_banner_preserves_other_reasons_for_the_verdict():
    rr = _load_module()
    missing = BLOCKING.replace("loaded: docs/ai/PROJECT-CONTEXT.md", "missing: order policy")
    reason = rr.verdict_disagreement(rr.parse_record(missing))["reason"]
    assert "blocking unknown:" in reason
    assert "missing context" in reason
    high = BLOCKING.replace("findings: none", "### F1\nseverity: High\nlocation: src/orders.py\n"
                            "why_it_matters: w\nsuggested_fix: f")
    assert "blocking unknown:" not in rr.verdict_disagreement(rr.parse_record(high))["reason"]


def test_unknown_text_is_escaped(tmp_path):
    rr = _load_module()
    hostile = "</script><img src=x onerror=alert(1)>"
    html = _html(rr, PLAN.replace("Whether the file name carries a date.", hostile), tmp_path)
    assert hostile not in html
    assert rr.e(hostile) in html


# --- cli ----------------------------------------------------------------------


def _checkout(tmp_path):
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text("sensitive_paths: []\n")
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\nNo regulated data.\n")


@pytest.mark.parametrize(("body", "bad_line", "diagnostic"), [
    ("- non-blocking: Column order.\n  - blocking: Archived orders.", 2, "indent"),
    ("- non-blocking: Column order.\n  ordinary continuation\n    - Blocking: Scope.", 3, "indent"),
    ("- non-blocking: Column order.\n  unknowns: none", 2, "indent"),
    ("unknowns: none\nunknowns: none", 2, "duplicate"),
])
def test_validate_rejects_ambiguous_unknowns(tmp_path, body, bad_line, diagnostic):
    _checkout(tmp_path)
    record = tmp_path / "r.txt"
    text = _unknowns(PLAN, body + "\n")
    record.write_text(text, encoding="utf-8")
    line = text.splitlines().index("## Unknowns") + 1 + bad_line
    result = subprocess.run([sys.executable, str(TOOL), str(record), "--root", str(tmp_path),
                             "--validate"], capture_output=True, text=True)
    assert result.returncode == 2
    assert f"line {line}:" in result.stderr
    assert diagnostic in result.stderr.lower()
    assert "APPROVE" not in result.stdout


@pytest.mark.parametrize(("text", "status"), [(PLAN, 0), (BLOCKING, 1)],
                         ids=["no-blocking", "blocking"])
def test_validate_exits_on_the_plan_gate_and_names_the_unknown(tmp_path, text, status):
    _checkout(tmp_path)
    record = tmp_path / "r.txt"
    record.write_text(text, encoding="utf-8")
    res = subprocess.run([sys.executable, str(TOOL), str(record), "--root", str(tmp_path),
                          "--validate"], capture_output=True, text=True)
    assert res.returncode == status, res.stdout + res.stderr
    assert "reviewer independence" not in res.stderr.lower()
    if status:
        assert ("plan gate not met - blocking unknown: Whether archived orders are in scope"
                in res.stderr)
    else:
        assert "plan gate" not in res.stderr
