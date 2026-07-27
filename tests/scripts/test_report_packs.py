from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT = REPO_ROOT / "starter" / "docs" / "ai" / "review" / "core-review.md"
PACKS = REPO_ROOT / "starter" / "docs" / "ai" / "task-packs"


def test_the_pilot_documents_the_report_record():
    text = PILOT.read_text(encoding="utf-8")
    assert "## Report record" in text
    assert "docs/ai/report-format.md" in text


def test_the_pilot_keeps_the_record_read_only_by_default():
    assert "only when asked" in PILOT.read_text(encoding="utf-8")


def test_the_pilot_states_that_the_verdict_is_not_accepted():
    assert "recorded and compared" in PILOT.read_text(encoding="utf-8")


def test_no_other_pack_was_touched():
    """ai-debug is deliberately excluded: it emits root cause, fix, and regression
    test, not severity findings, so it has no mapping to the record schema yet."""
    others = [p for p in PACKS.rglob("*.md")
              if "## Report record" in p.read_text(encoding="utf-8")]
    assert others == [], f"pilot scope exceeded: {others}"
