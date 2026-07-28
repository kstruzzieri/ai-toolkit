import os
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "install-overlay.sh"


def _init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    return path


def _install(target):
    return subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True, check=True
    )


def _tracked_starter_paths():
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "starter/"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return {p[len("starter/"):] for p in out.split("\0") if p}


def test_installs_overlay_into_git_repo(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    assert (target / ".github" / "copilot-instructions.md").exists()
    assert (target / "docs" / "ai" / "PROJECT-CONTEXT.md").exists()
    assert (target / ".githooks" / "pre-commit").exists()


def test_rejects_non_git_dir(tmp_path):
    res = subprocess.run(
        ["bash", str(SCRIPT), str(tmp_path)], capture_output=True, text=True
    )
    assert res.returncode == 3, "must refuse a non-git target"


def test_rejects_source_without_git_metadata(tmp_path):
    source = tmp_path / "toolkit"
    script = source / "tools" / SCRIPT.name
    script.parent.mkdir(parents=True)
    shutil.copy2(SCRIPT, script)
    (source / "starter").mkdir()
    (source / "starter" / "sentinel.txt").write_text("archive content\n")
    target = _init_repo(tmp_path / "proj")

    res = subprocess.run(
        ["bash", str(script), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 4, "must refuse a source without Git metadata"
    assert "source must be a Git checkout" in res.stderr
    assert "Copied" not in res.stdout
    assert not (target / "sentinel.txt").exists()


def test_rejects_an_unrelated_git_source(tmp_path):
    source = _init_repo(tmp_path / "not-ai-toolkit")
    script = source / "tools" / SCRIPT.name
    script.parent.mkdir()
    shutil.copy2(SCRIPT, script)
    (source / "starter").mkdir()
    (source / "starter" / "sentinel.txt").write_text("untracked content\n")
    target = _init_repo(tmp_path / "proj")

    res = subprocess.run(
        ["bash", str(script), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 4
    assert "ai-toolkit checkout" in res.stderr
    assert "Copied" not in res.stdout
    assert not (target / "sentinel.txt").exists()


def test_rejects_a_subdirectory_of_a_repo(tmp_path):
    target = _init_repo(tmp_path / "proj")
    sub = target / "nested"
    sub.mkdir()
    res = subprocess.run(
        ["bash", str(SCRIPT), str(sub)], capture_output=True, text=True
    )
    assert res.returncode == 3, "must refuse a non-root directory inside a repo"
    assert "not the repo root" in res.stderr


def test_accepts_a_worktree_where_dot_git_is_a_file(tmp_path):
    # A linked worktree (and a submodule) stores .git as a FILE holding a
    # gitdir: pointer. The old `[ -d "$target/.git" ]` test rejected both.
    main = _init_repo(tmp_path / "main")
    (main / "seed.txt").write_text("seed\n")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@e"}
    subprocess.run(["git", "add", "seed.txt"], cwd=main, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=main, check=True, env=env)
    wt = tmp_path / "wt"
    subprocess.run(["git", "worktree", "add", "-q", str(wt)], cwd=main, check=True, env=env)

    assert (wt / ".git").is_file(), "precondition: worktree .git must be a file"
    _install(wt)                                   # check=True: must not exit 3
    assert (wt / ".githooks" / "pre-commit").exists()


def test_copies_only_tracked_files(tmp_path):
    # `cp -R starter/.` would also ship untracked build junk such as
    # starter/tools/__pycache__/*.pyc into the adopter's project.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    landed = {
        str(p.relative_to(target))
        for p in target.rglob("*")
        if p.is_file() and not str(p.relative_to(target)).startswith(".git/")
    }
    assert landed == _tracked_starter_paths()


def test_preserves_hook_executable_bit(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    assert os.access(target / ".githooks" / "pre-commit", os.X_OK)


def test_reports_collisions_instead_of_skipping_silently(tmp_path):
    # The likeliest collision is an existing .github/copilot-instructions.md,
    # which leaves a Copilot team with prompt files and no index behind them.
    target = _init_repo(tmp_path / "proj")
    (target / ".github").mkdir()
    mine = target / ".github" / "copilot-instructions.md"
    mine.write_text("MINE\n")

    res = _install(target)

    assert mine.read_text() == "MINE\n", "must never clobber an existing file"
    assert ".github/copilot-instructions.md" in res.stdout
    assert "NOT installed" in res.stdout


def test_rejects_a_symlinked_destination_parent(tmp_path):
    target = _init_repo(tmp_path / "proj")
    outside = tmp_path / "outside"
    outside.mkdir()
    (target / ".github").symlink_to(outside, target_is_directory=True)

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 5
    assert "symlinked destination directory" in res.stderr
    assert not any(outside.iterdir()), "must not copy outside the target repo"


def test_warns_instead_of_telling_you_to_clobber_an_existing_hookspath(tmp_path):
    target = _init_repo(tmp_path / "proj")
    subprocess.run(["git", "config", "core.hooksPath", ".husky"], cwd=target, check=True)

    res = _install(target)

    assert "already sets core.hooksPath=.husky" in res.stdout
    assert "git config core.hooksPath .githooks" not in res.stdout


def test_still_prints_the_hookspath_step_when_none_is_set(tmp_path):
    target = _init_repo(tmp_path / "proj")
    res = _install(target)
    assert "git config core.hooksPath .githooks" in res.stdout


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
