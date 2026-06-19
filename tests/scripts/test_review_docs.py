from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_REVIEW = REPO_ROOT / "starter" / "docs" / "ai" / "review" / "core-review.md"


def test_core_review_includes_code_review_escalation_triggers():
    text = CORE_REVIEW.read_text()
    assert "sensitive_paths" in text
    assert "NEEDS_HUMAN_REVIEW" in text
    assert "spans more than a few files" in text or "crosses multiple modules" in text
    assert "authentication, authorization, session handling, encryption, or data export" in text
