import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_module():
    path = REPO_ROOT / "starter" / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


def _rec(rr, severities=(), missing=(), stated="APPROVE"):
    rec = rr.Record()
    rec.meta = {"ai_stated_verdict": stated}
    rec.context_missing = list(missing)
    rec.findings = [rr.Finding(fid=f"F{i}", severity=s, path=f"src/m{i}.py", line=1,
                               why="w", fix="f") for i, s in enumerate(severities)]
    rec.no_findings_declared = not rec.findings
    return rec


def test_counts_come_from_findings():
    rr = _load_module()
    rec = _rec(rr, ("High", "Low", "High"))
    assert rr.derive_counts(rec.findings) == {"Critical": 0, "High": 2, "Medium": 0, "Low": 1}


def test_verdict_follows_the_rubric_gate_table():
    rr = _load_module()
    assert rr.derive_verdict(_rec(rr, ())) == "APPROVE"
    assert rr.derive_verdict(_rec(rr, ("Low", "Medium"))) == "APPROVE"
    assert rr.derive_verdict(_rec(rr, ("High",))) == "REQUEST_CHANGES"
    assert rr.derive_verdict(_rec(rr, ("Critical",))) == "CRITICAL_FINDINGS_PRESENT"


def test_declared_missing_context_blocks_regardless_of_findings():
    """review-rubric.md: 'treat it as a block'. v2 derived APPROVE here."""
    rr = _load_module()
    assert rr.derive_verdict(_rec(rr, (), missing=("the test suite",))) == "NEEDS_HUMAN_REVIEW"
    assert rr.derive_verdict(
        _rec(rr, ("Low",), missing=("the test suite",))) == "NEEDS_HUMAN_REVIEW"


def test_missing_context_never_downgrades_a_severity_block():
    rr = _load_module()
    assert rr.derive_verdict(
        _rec(rr, ("Critical",), missing=("x",))) == "CRITICAL_FINDINGS_PRESENT"
    assert rr.derive_verdict(_rec(rr, ("High",), missing=("x",))) == "REQUEST_CHANGES"


def test_critical_locks_the_report():
    rr = _load_module()
    assert rr.is_locked(_rec(rr, ("Critical",)).findings) is True
    assert rr.is_locked(_rec(rr, ("High",)).findings) is False


def test_a_lenient_stated_verdict_is_flagged():
    rr = _load_module()
    dis = rr.verdict_disagreement(_rec(rr, ("High",), stated="APPROVE"))
    assert dis["direction"] == "lenient"
    assert (dis["stated"], dis["derived"]) == ("APPROVE", "REQUEST_CHANGES")


def test_a_stricter_stated_verdict_is_also_flagged():
    """v2 silently swallowed this, hiding the model's own escalation."""
    rr = _load_module()
    dis = rr.verdict_disagreement(_rec(rr, ("Low",), stated="NEEDS_HUMAN_REVIEW"))
    assert dis is not None
    assert dis["direction"] == "stricter"


def test_agreement_produces_no_flag():
    rr = _load_module()
    assert rr.verdict_disagreement(_rec(rr, ("High",), stated="REQUEST_CHANGES")) is None


def test_an_unrecognised_stated_verdict_is_flagged():
    rr = _load_module()
    dis = rr.verdict_disagreement(_rec(rr, (), stated="LGTM"))
    assert dis is not None
    assert dis["direction"] == "unrecognised"


def test_no_trigger_derivation_exists():
    """Decision 1: the renderer cannot see the changed-file set, so it makes no
    claim about which escalation triggers did or did not fire."""
    rr = _load_module()
    assert not hasattr(rr, "derive_triggers")
