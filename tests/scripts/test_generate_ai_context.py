import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "generate-context.sh"
ADAPTERS = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".github/copilot-instructions.md"]
BEGIN = "<!-- BEGIN GENERATED REVIEW CYCLE -->"
END = "<!-- END GENERATED REVIEW CYCLE -->"


def _seed_and_run(tmp_path):
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "# Project Context\n\nExample project.\n"
    )
    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr
    return tmp_path


def test_all_adapters_generated(tmp_path):
    root = _seed_and_run(tmp_path)
    for a in ADAPTERS:
        assert (root / a).exists(), f"{a} not generated"


def test_each_adapter_points_at_contract(tmp_path):
    root = _seed_and_run(tmp_path)
    for a in ADAPTERS:
        text = (root / a).read_text()
        assert "Example project." in text                       # contract body included
        assert "docs/ai/review/core-review.md" in text
        assert "docs/ai/task-packs" in text
        assert "docs/ai/safety-rules.md" in text                 # safety contract pointer
        assert "docs/ai/ai-kit.yaml" in text                     # manifest pointer
        assert "PACKS.md" in text                                # cheatsheet pointer
        assert text.count(BEGIN) == 1   # exactly one begin block
        assert text.count(END) == 1     # exactly one end block


def test_errors_without_contract(tmp_path):
    # The generator must fail closed when the contract is absent (no adapters emitted).
    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True
    )
    assert res.returncode != 0, "must exit non-zero when PROJECT-CONTEXT.md is missing"
    assert "PROJECT-CONTEXT.md" in res.stderr
    for a in ADAPTERS:
        assert not (tmp_path / a).exists(), f"{a} should not be generated on error"


def test_no_legacy_or_claude_specific_content(tmp_path):
    root = _seed_and_run(tmp_path)
    banned = ["/start-feature", "/next-phase", "pass-N", "docs/ai/state",
              "DEVELOPER-WORKFLOW", "run the full review cycle", "passes 1 through 4"]
    for a in ADAPTERS:
        text = (root / a).read_text()
        for b in banned:
            assert b not in text, f"{b!r} leaked into {a}"


def test_idempotent_byte_identical(tmp_path):
    root = _seed_and_run(tmp_path)
    first = {a: (root / a).read_bytes() for a in ADAPTERS}
    subprocess.run(["bash", str(SCRIPT)], cwd=root, check=True)
    for a in ADAPTERS:
        assert (root / a).read_bytes() == first[a], f"{a} not idempotent"


def test_review_block_is_same_session_not_cold(tmp_path):
    root = _seed_and_run(tmp_path)
    for a in ADAPTERS:
        text = (root / a).read_text()
        assert "fresh context" not in text, f"cold-context leaked into {a}"
        assert "no carryover" not in text, f"cold-context leaked into {a}"
        assert "same session" in text, f"{a} missing same-session review language"
