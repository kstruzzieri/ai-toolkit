"""ai-debug records: the debug chain grammar and the gate derived from it.

A debug run reports root cause, fix and regression test, not severity findings, so its
gate is derived from the chain: exactly one ROOT CAUSE, a fix, and a regression test seen
failing without the fix and passing with it. Ruled-out hypotheses are kept and labelled.
"""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "starter" / "tools" / "render_report.py"


@pytest.mark.parametrize("path", ["task-packs/core/debug.md", "report-format.md"])
def test_debug_save_permission_triggers_writing_and_validation(path):
    guide = (REPO_ROOT / "starter/docs/ai" / path).read_text(encoding="utf-8")
    text = " ".join(guide.split())
    assert "Saving a report record is allowed" in text
    assert "write the .txt file and validate it before the final reply" in text.replace("`", "")
    assert "keep the record in chat" in text


def _load_module():
    spec = importlib.util.spec_from_file_location("render_report", TOOL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


DEBUG = """# Report: discount skipped at the threshold

workflow: ai-debug
pack: docs/ai/task-packs/core/debug.md
target: test_discount_at_boundary fails on main
assistant: Claude Code / claude-opus-5
generated: 2026-11-19T14:32:00Z
ai_stated_verdict: APPROVE

## Context

loaded: docs/ai/PROJECT-CONTEXT.md

## Findings

findings: none

## Debug chain

### H1
status: RULED OUT
claim: The price cache returns a stale entry.
basis: Cleared the cache; the failure reproduced unchanged.

### H2
status: ROOT CAUSE
claim: The boundary check uses > where the spec says >=.
location: src/cart.py:42
basis: The stack trace ends at line 42; a quantity of 10 is the first that fails.

### fix
location: src/cart.py:42
change: Compare with >= so a quantity of exactly 10 gets the discount.

### regression_test
location: tests/test_cart.py:88
command: pytest tests/test_cart.py::test_discount_at_boundary
fails_without_fix: command-observed
passes_with_fix: command-observed

## Verification

- command: pytest -q

## Escalation

## Next
"""


def _without_block(text, bid):
    start = text.index(f"### {bid}\n")
    end = text.index("\n\n#", start) + 2
    return text[:start] + text[end:]


# --- parse --------------------------------------------------------------------


def test_a_debug_record_parses_with_its_chain_in_order():
    rr = _load_module()
    rec = rr.parse_record(DEBUG)
    assert list(rec.chain) == ["H1", "H2", "fix", "regression_test"]
    assert rec.chain["H1"]["status"] == "RULED OUT"
    assert rec.chain["H2"]["location"] == "src/cart.py:42"
    assert rec.chain["regression_test"]["command"].startswith("pytest ")


def test_the_debug_chain_is_required_for_ai_debug():
    rr = _load_module()
    text = DEBUG[:DEBUG.index("## Debug chain")] + DEBUG[DEBUG.index("## Verification"):]
    with pytest.raises(rr.RecordError, match="Debug chain"):
        rr.parse_record(text)


def test_the_debug_chain_is_rejected_under_any_other_workflow():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="ai-debug"):
        rr.parse_record(DEBUG.replace("workflow: ai-debug", "workflow: ai-review"))


def test_a_chain_without_a_hypothesis_is_an_error():
    rr = _load_module()
    text = _without_block(_without_block(DEBUG, "H1"), "H2")
    with pytest.raises(rr.RecordError, match="hypothesis"):
        rr.parse_record(text)


@pytest.mark.parametrize(("old", "new", "message"), [
    ("status: RULED OUT", "status: ruled out", "status"),
    ("status: RULED OUT", "status: DISMISSED", "status"),
    ("basis: Cleared the cache", "because: Cleared the cache", "unknown key"),
    ("change: Compare", "diff: Compare", "unknown key"),
    ("fails_without_fix: command-observed", "fails_without_fix: yes", "fails_without_fix"),
    ("passes_with_fix: command-observed", "passes_with_fix: current-checkout-excerpt-matched",
     "passes_with_fix"),
    ("location: tests/test_cart.py:88", "location: /abs/tests/test_cart.py", "repo-relative"),
    ("location: src/cart.py:42\nchange", "location: ../src/cart.py\nchange", "escapes"),
])
def test_chain_values_fail_closed(old, new, message):
    rr = _load_module()
    assert old in DEBUG
    with pytest.raises(rr.RecordError, match=message):
        rr.parse_record(DEBUG.replace(old, new, 1))


@pytest.mark.parametrize("key", ["claim", "basis"])
def test_a_hypothesis_needs_its_claim_and_basis(key):
    rr = _load_module()
    line = next(x for x in DEBUG.splitlines() if x.startswith(f"{key}: The price")
                or x.startswith(f"{key}: Cleared"))
    with pytest.raises(rr.RecordError, match=key):
        rr.parse_record(DEBUG.replace(line + "\n", "", 1))


def test_a_root_cause_needs_a_location():
    rr = _load_module()
    text = DEBUG.replace("location: src/cart.py:42\nbasis", "basis", 1)
    with pytest.raises(rr.RecordError, match="location"):
        rr.parse_record(text)


@pytest.mark.parametrize("key", ["location", "command", "fails_without_fix",
                                 "passes_with_fix"])
def test_a_regression_test_block_needs_every_key(key):
    rr = _load_module()
    block = DEBUG[DEBUG.index("### regression_test"):DEBUG.index("## Verification")]
    line = next(x for x in block.splitlines() if x.startswith(f"{key}:"))
    with pytest.raises(rr.RecordError, match=key):
        rr.parse_record(DEBUG.replace(block, block.replace(line + "\n", ""), 1))


@pytest.mark.parametrize(("old", "new"), [
    ("### fix\n", "### Fix\n"),
    ("### regression_test\n", "### regression-test\n"),
])
def test_a_misspelled_reserved_id_names_the_spelling(old, new):
    rr = _load_module()
    with pytest.raises(rr.RecordError, match=r"reserved.*'### (fix|regression_test)'"):
        rr.parse_record(DEBUG.replace(old, new, 1))


@pytest.mark.parametrize("variant", ["/ai-debug", "$ai-debug", "AI-Debug", "ai_debug"])
def test_a_variant_debug_workflow_name_is_rejected(variant):
    """Read as a review record, it would approve on findings: none with no chain."""
    rr = _load_module()
    text = DEBUG.replace("workflow: ai-debug", f"workflow: {variant}")
    text = text[:text.index("## Debug chain")] + text[text.index("## Verification"):]
    with pytest.raises(rr.RecordError, match="workflow: ai-debug"):
        rr.parse_record(text)


@pytest.mark.parametrize("key", ["location", "change"])
def test_a_fix_block_needs_every_key(key):
    rr = _load_module()
    block = DEBUG[DEBUG.index("### fix"):DEBUG.index("### regression_test")]
    line = next(x for x in block.splitlines() if x.startswith(f"{key}:"))
    with pytest.raises(rr.RecordError, match=key):
        rr.parse_record(DEBUG.replace(block, block.replace(line + "\n", ""), 1))


def test_a_block_heading_in_another_section_names_both_sections():
    rr = _load_module()
    text = DEBUG.replace("loaded: docs/ai/PROJECT-CONTEXT.md",
                         "loaded: docs/ai/PROJECT-CONTEXT.md\n### X", 1)
    with pytest.raises(rr.RecordError, match="Findings or Debug chain"):
        rr.parse_record(text)


def test_duplicate_chain_ids_are_an_error():
    rr = _load_module()
    text = DEBUG.replace("### H2", "### H1", 1)
    with pytest.raises(rr.RecordError, match="duplicate"):
        rr.parse_record(text)


def test_content_outside_a_chain_block_is_an_error():
    rr = _load_module()
    text = DEBUG.replace("## Debug chain\n", "## Debug chain\n\nstatus: RULED OUT\n", 1)
    with pytest.raises(rr.RecordError, match="block"):
        rr.parse_record(text)


def test_a_review_record_is_unchanged():
    rr = _load_module()
    review = (DEBUG.replace("workflow: ai-debug", "workflow: ai-review")
              .replace(DEBUG[DEBUG.index("## Debug chain"):DEBUG.index("## Verification")], ""))
    rec = rr.parse_record(review)
    assert rec.chain == {}
    assert rr.derive_verdict(rec) == "APPROVE"


# --- derive -------------------------------------------------------------------


def test_red_green_with_one_root_cause_derives_approve():
    rr = _load_module()
    rec = rr.parse_record(DEBUG)
    assert rr.debug_gate_gaps(rec) == []
    assert rr.derive_verdict(rec) == "APPROVE"
    assert rr.verdict_disagreement(rec) is None


@pytest.mark.parametrize(("edit", "gap"), [
    (lambda t: t.replace("fails_without_fix: command-observed",
                         "fails_without_fix: unresolved"), "failing without the fix"),
    (lambda t: t.replace("passes_with_fix: command-observed",
                         "passes_with_fix: unresolved"), "passing with the fix"),
    (lambda t: _without_block(t, "fix"), "fix"),
    (lambda t: _without_block(t, "regression_test"), "regression test"),
    (lambda t: t.replace("status: ROOT CAUSE", "status: OPEN"), "ROOT CAUSE"),
    (lambda t: t.replace("status: RULED OUT\nclaim: The price cache",
                         "status: ROOT CAUSE\nlocation: src/cache.py\nclaim: The price cache"),
     "ROOT CAUSE"),
])
def test_anything_short_of_the_gate_needs_human_review(edit, gap):
    rr = _load_module()
    rec = rr.parse_record(edit(DEBUG))
    gaps = rr.debug_gate_gaps(rec)
    assert any(gap in g for g in gaps), gaps
    assert rr.derive_verdict(rec) == "NEEDS_HUMAN_REVIEW"


def test_findings_and_missing_context_still_gate_a_debug_record():
    rr = _load_module()
    high = DEBUG.replace("findings: none", "### F1\nseverity: High\nlocation: src/cart.py:9\n"
                         "why_it_matters: w\nsuggested_fix: f")
    assert rr.derive_verdict(rr.parse_record(high)) == "REQUEST_CHANGES"
    missing = DEBUG.replace("loaded: docs/ai/PROJECT-CONTEXT.md", "missing: data sensitivity")
    assert rr.derive_verdict(rr.parse_record(missing)) == "NEEDS_HUMAN_REVIEW"


# --- render -------------------------------------------------------------------


def _html(rr, text, tmp_path):
    rec = rr.parse_record(text)
    rr.classify(rec.findings, [], root=tmp_path)
    return rr.render(rec)


def test_ruled_out_hypotheses_render_labelled_and_in_full(tmp_path):
    rr = _load_module()
    html = _html(rr, DEBUG, tmp_path)
    assert "RULED OUT" in html
    assert "The price cache returns a stale entry." in html
    assert "Cleared the cache; the failure reproduced unchanged." in html
    # Never collapsed: a hypothesis is not inside a <details> element.
    chain = html[html.index("Debug chain"):]
    assert "<details" not in chain.split("</section>")[0]


def test_the_page_states_why_the_gate_is_not_met(tmp_path):
    rr = _load_module()
    html = _html(rr, DEBUG.replace("passes_with_fix: command-observed",
                                   "passes_with_fix: unresolved"), tmp_path)
    assert re.search(r'<h2 class="hero-verdict">NEEDS_HUMAN_REVIEW</h2>', html)
    assert "passing with the fix" in html


def test_chain_text_is_escaped(tmp_path):
    rr = _load_module()
    hostile = "</script><img src=x onerror=alert(1)>"
    html = _html(rr, DEBUG.replace("The price cache returns a stale entry.", hostile), tmp_path)
    assert hostile not in html
    assert rr.e(hostile) in html


# --- cli ----------------------------------------------------------------------


def _checkout(tmp_path):
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text("sensitive_paths: []\n")
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\nNo regulated data.\n")


@pytest.mark.parametrize(("text", "status"), [
    (DEBUG, 0),
    (DEBUG.replace("fails_without_fix: command-observed", "fails_without_fix: unresolved"), 1),
], ids=["gate-met", "red-unobserved"])
def test_validate_exits_on_the_debug_gate_and_names_the_gap(tmp_path, text, status):
    _checkout(tmp_path)
    record = tmp_path / "r.txt"
    record.write_text(text, encoding="utf-8")
    res = subprocess.run([sys.executable, str(TOOL), str(record), "--root", str(tmp_path),
                          "--validate"], capture_output=True, text=True)
    assert res.returncode == status, res.stdout + res.stderr
    if status:
        assert "failing without the fix" in res.stderr
