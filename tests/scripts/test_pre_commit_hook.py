"""Black-box test: the shipped pre-commit hook blocks staged secrets, passes clean commits.

Drives a throwaway git repo with core.hooksPath pointed at the kit's .githooks.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_SRC = REPO_ROOT / "starter" / ".githooks" / "pre-commit"


def _git(cwd, *args, env=None):
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True
    )


def _init_repo(tmp_path):
    repo = tmp_path / "proj"
    repo.mkdir()
    hooks = repo / ".githooks"
    hooks.mkdir()
    shutil.copy(HOOK_SRC, hooks / "pre-commit")
    os.chmod(hooks / "pre-commit", 0o755)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t.t")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "core.hooksPath", ".githooks")
    return repo


def test_blocks_staged_secret(tmp_path):
    repo = _init_repo(tmp_path)
    (repo / "config.py").write_text(
        'AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"\n'
    )
    _git(repo, "add", "config.py")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "commit with a secret should be blocked"
    assert "BLOCKED" in (res.stderr + res.stdout)


def test_allows_clean_commit(tmp_path):
    repo = _init_repo(tmp_path)
    (repo / "ok.py").write_text("def add(a, b):\n    return a + b\n")
    _git(repo, "add", "ok.py")
    res = _git(repo, "commit", "-m", "ok")
    assert res.returncode == 0, f"clean commit should pass: {res.stderr}"


def test_bypass_env_var(tmp_path):
    repo = _init_repo(tmp_path)
    (repo / "config.py").write_text('GITHUB_TOKEN = "ghp_' + "a" * 36 + '"\n')
    _git(repo, "add", "config.py")
    env = {**os.environ, "SKIP_SECRET_SCAN": "1"}
    res = _git(repo, "commit", "-m", "bypass", env=env)
    assert res.returncode == 0, "documented bypass should work"


def test_skips_lockfiles(tmp_path):
    repo = _init_repo(tmp_path)
    # A lockfile hash that could resemble entropy must not block by default.
    (repo / "uv.lock").write_text("hash = " + '"' + "A1b2" * 12 + '"\n')
    _git(repo, "add", "uv.lock")
    res = _git(repo, "commit", "-m", "lock")
    assert res.returncode == 0, "lockfiles are skipped by default"


def test_allows_unstaged_secret(tmp_path):
    # The hook scans STAGED additions only; a secret left unstaged must not block.
    repo = _init_repo(tmp_path)
    (repo / "leak.py").write_text('TOKEN = "ghp_' + "a" * 36 + '"\n')  # NOT staged
    (repo / "ok.py").write_text("x = 1\n")
    _git(repo, "add", "ok.py")
    res = _git(repo, "commit", "-m", "clean only")
    assert res.returncode == 0, "unstaged secret must not block the commit"


def test_detects_uppercase_aws_secret(tmp_path):
    # Env-var style UPPERCASE keyword=value must be caught (case-insensitive pass).
    repo = _init_repo(tmp_path)
    (repo / ".env").write_text(
        "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\n"
    )
    _git(repo, "add", "-f", ".env")  # -f: starter gitignore may ignore .env
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "uppercase AWS_SECRET_ACCESS_KEY should be blocked"
    assert "BLOCKED" in (res.stderr + res.stdout)


def test_detects_pem_private_key(tmp_path):
    # A committed PEM private-key header must be blocked. Regression: the leading
    # dashes must not be parsed as grep options (use grep -- to fix).
    repo = _init_repo(tmp_path)
    (repo / "id_rsa").write_text(
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEAabcdef\n-----END RSA PRIVATE KEY-----\n"
    )
    _git(repo, "add", "id_rsa")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a PEM private key should be blocked"
    assert "BLOCKED" in (res.stderr + res.stdout)


def test_detects_quoted_secret_assignment(tmp_path):
    # Source-style quoted assignment must be caught, not only .env style.
    repo = _init_repo(tmp_path)
    (repo / "config.py").write_text('api_key = "myactualtoken1234567890abcd"\n')
    _git(repo, "add", "config.py")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "quoted keyword=value secret should be blocked"
    assert "BLOCKED" in (res.stderr + res.stdout)


def test_blocks_setup_smoke_test_value(tmp_path):
    # SETUP.md's "Verify it works" value must trip the hook. Regression: the old
    # value `sk-fake1234` was shorter than every pattern's minimum, so the smoke
    # test committed it and the cleanup line then deleted the file.
    setup = (REPO_ROOT / "starter" / "SETUP.md").read_text()
    match = re.search(r'^(.+) > /tmp/fake_secret\.txt$', setup, re.M)
    assert match, "SETUP.md smoke-test command not found"
    repo = _init_repo(tmp_path)
    value = subprocess.run(
        ["bash", "-c", match.group(1)], cwd=repo, capture_output=True, text=True, check=True
    )
    (repo / "fake_secret.txt").write_text(value.stdout)
    _git(repo, "add", "fake_secret.txt")
    res = _git(repo, "commit", "-m", "test guard")
    assert res.returncode != 0, "the SETUP smoke-test value should be blocked"
    assert "BLOCKED" in (res.stderr + res.stdout)


def test_allows_setup_guide_commit(tmp_path):
    repo = _init_repo(tmp_path)
    shutil.copy(REPO_ROOT / "starter" / "SETUP.md", repo / "SETUP.md")
    _git(repo, "add", "SETUP.md")
    res = _git(repo, "commit", "-m", "install setup guide")
    assert res.returncode == 0, f"the shipped SETUP guide should pass the guard: {res.stderr}"
