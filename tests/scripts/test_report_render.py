import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOSTILE = "</script><img src=x onerror=window.__pwned=1>"


def _load_module():
    path = REPO_ROOT / "starter" / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


def _rec(rr, tmp_path, stated="REQUEST_CHANGES"):
    rec = rr.Record()
    rec.meta = {"workflow": "ai-review", "pack": "p", "target": "branch feat/x",
                "assistant": "Claude Code / claude-opus-5",
                "generated": "2026-07-26T14:32:00Z", "ai_stated_verdict": stated}
    rec.findings = [rr.Finding(fid="F1", severity="High", path="src/a.py", line=2,
                               why="something is wrong", fix="fix it",
                               evidence="source-cited", excerpt="x = 1")]
    rec.verification = [("human", "Read every finding.")]
    rec.escalation_asserted = ["Authorization cannot be checked from a diff."]
    rec.next_moves = ["/ai-debug src/a.py:2"]
    rr.classify(rec.findings, [], root=tmp_path)
    return rec


def _hero(html):
    """The verdict actually displayed, not merely present somewhere in the page."""
    match = re.search(r'<h2 class="hero-verdict">([^<]+)</h2>', html)
    return match.group(1).strip() if match else None


def test_output_contains_no_script_and_no_event_handlers(tmp_path):
    rr = _load_module()
    html = rr.render(_rec(rr, tmp_path))
    assert "<script" not in html.lower()
    assert "onerror" not in html.lower()
    assert "javascript:" not in html.lower()


@pytest.mark.parametrize("field", ["workflow", "pack", "target", "assistant", "generated"])
def test_hostile_text_in_any_header_field_is_inert(field, tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.meta[field] = HOSTILE
    html = rr.render(rec)
    assert "<img" not in html.lower()
    assert "&lt;/script&gt;&lt;img" in html


@pytest.mark.parametrize("attr", ["fid", "why", "fix", "excerpt", "path"])
def test_hostile_text_in_any_finding_field_is_inert(attr, tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    setattr(rec.findings[0], attr, HOSTILE)
    html = rr.render(rec)
    assert "<img" not in html.lower()


def test_hostile_text_in_list_sections_is_inert(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.context_loaded = [HOSTILE]
    rec.context_missing = [HOSTILE]
    rec.verification = [(HOSTILE, HOSTILE)]
    rec.escalation_asserted = [HOSTILE]
    rec.next_moves = [HOSTILE]
    html = rr.render(rec)
    assert "<img" not in html.lower()


def test_the_hero_shows_the_derived_verdict_not_the_stated_one(tmp_path):
    rr = _load_module()
    assert _hero(rr.render(_rec(rr, tmp_path, stated="APPROVE"))) == "REQUEST_CHANGES"


def test_a_lenient_stated_verdict_renders_a_disagreement_banner(tmp_path):
    rr = _load_module()
    assert '<div class="verdict-disagreement' in rr.render(_rec(rr, tmp_path, stated="APPROVE"))


def test_agreement_renders_no_banner(tmp_path):
    rr = _load_module()
    assert '<div class="verdict-disagreement' not in rr.render(_rec(rr, tmp_path))


def test_missing_context_renders_needs_human_review(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path, stated="APPROVE")
    rec.findings = []
    rec.no_findings_declared = True
    rec.context_missing = ["the test suite"]
    assert _hero(rr.render(rec)) == "NEEDS_HUMAN_REVIEW"


def test_a_withheld_finding_shows_no_excerpt(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.findings[0].sensitive = True
    rec.findings[0].excerpt = None
    rec.findings[0].evidence = rr.WITHHELD
    html = rr.render(rec)
    assert "x = 1" not in html
    assert "withheld" in html.lower()


def test_unverified_evidence_is_labelled_ai_asserted_in_words(tmp_path):
    rr = _load_module()
    assert "AI-asserted" in rr.render(_rec(rr, tmp_path))


def test_the_evidence_ledger_reports_counts_by_state(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.findings.append(rr.Finding(fid="F2", severity="Low", path="b.py", line=1,
                                   why="w", fix="f", evidence="unresolved"))
    rr.classify(rec.findings, [], root=tmp_path)
    html = rr.render(rec)
    assert "1 source-cited" in html
    assert "1 unresolved" in html


def test_the_renderer_claims_no_trigger_derivation(tmp_path):
    rr = _load_module()
    html = rr.render(_rec(rr, tmp_path))
    assert "derives no escalation triggers" in html
    assert "not met" not in html.lower()


def test_uses_native_controls(tmp_path):
    rr = _load_module()
    html = rr.render(_rec(rr, tmp_path))
    assert "<details" in html
    assert 'type="checkbox"' in html


def test_render_refuses_findings_that_never_went_through_classify():
    """If classify() is skipped, a finding could reach render() with sensitive still
    unknown; render() must not silently treat that as 'not sensitive'."""
    rr = _load_module()
    rec = rr.Record(meta={"workflow": "w", "pack": "p", "target": "t", "assistant": "a",
                          "generated": "g", "ai_stated_verdict": "REQUEST_CHANGES"},
                    findings=[rr.Finding(fid="F1", severity="High", path="src/a.py",
                                         line=1, why="w", fix="f")])
    with pytest.raises(RuntimeError, match="classify"):
        rr.render(rec)
