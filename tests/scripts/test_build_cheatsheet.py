import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "build-cheatsheet.sh"
OUT = REPO_ROOT / "starter" / "docs" / "ai" / "task-packs" / "PACKS.md"


def test_cheatsheet_has_both_tiers_and_all_packs():
    subprocess.run(["bash", str(SCRIPT)], cwd=REPO_ROOT, check=True)
    text = OUT.read_text()
    assert "## Core" in text
    assert "## Advanced" in text
    for pack in [
        "explain-code",
        "debug",
        "security-check",
        "architecture-review",
        "frontend-design",
        "platform-audit",
        "close-merged-work",
    ]:
        assert pack in text, f"{pack} missing from cheatsheet"
    assert "<!-- pack: build -->" in text
