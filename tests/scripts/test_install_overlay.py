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


def test_overlay_exceptions_preserve_private_file_ignores(tmp_path):
    global_ignore = tmp_path / "global-ignore"
    global_ignore.write_text(".claude/\n.agents/\n.github/\n")

    def ignored(path):
        result = subprocess.run(
            [
                "git",
                "-c",
                f"core.excludesFile={global_ignore}",
                "check-ignore",
                "--no-index",
                path,
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        assert result.returncode in (0, 1), result.stderr
        return result.returncode == 0

    for path in (
        "starter/.claude/skills/example/SKILL.md",
        "starter/.agents/skills/example/SKILL.md",
        "starter/.github/prompts/example.prompt.md",
    ):
        assert not ignored(path), f"{path} must remain trackable"

    for path in (
        "starter/.claude/local.env",
        "starter/.claude/credentials.json",
        "starter/.claude/client-secret.txt",
        "starter/.claude/access-token.txt",
        "starter/.claude/settings.local.json",
    ):
        assert ignored(path), f"{path} must remain ignored"
