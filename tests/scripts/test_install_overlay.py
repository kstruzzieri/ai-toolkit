import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "install-overlay.sh"


def test_installs_overlay_into_git_repo(tmp_path):
    target = tmp_path / "proj"
    target.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(["bash", str(SCRIPT), str(target)], check=True)
    assert (target / ".github" / "copilot-instructions.md").exists()
    assert (target / "docs" / "ai" / "PROJECT-CONTEXT.md").exists()
    assert (target / ".githooks" / "pre-commit").exists()


def test_rejects_non_git_dir(tmp_path):
    res = subprocess.run(
        ["bash", str(SCRIPT), str(tmp_path)], capture_output=True, text=True
    )
    assert res.returncode == 3, "must refuse a non-git target"
