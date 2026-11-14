"""Black-box test: the shipped pre-commit hook blocks staged secrets, passes clean commits.

Drives a throwaway git repo with core.hooksPath pointed at the kit's .githooks.
"""
import codecs
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_SRC = REPO_ROOT / "starter" / ".githooks" / "pre-commit"
# Built from fragments, as SETUP.md's smoke test does, so this file holds no whole key.
FAKE_KEY_LINE = "API_KEY=" + "sk-fake" + "0" * 22 + "\n"
# Git, and the hook it runs, must not see the developer's config (commit.gpgsign or
# color.ui=always fail tests that should pass), Git variables inherited from a hook that
# runs the suite, or the hook's own switches.
GIT_ENV = {
    **{
        k: v
        for k, v in os.environ.items()
        if not k.startswith("GIT_") and k not in ("SKIP_SECRET_SCAN", "SECRET_SCAN_STRICT")
    },
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "XDG_CONFIG_HOME": os.devnull,
}


def _git(cwd, *args, env=None):
    return subprocess.run(
        ["git", *args], cwd=cwd, env={**GIT_ENV, **(env or {})}, capture_output=True, text=True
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


def _bash(repo):
    # On Windows a bare "bash" can resolve to System32's WSL launcher, which is searched
    # before PATH. Use the Bash next to the shell Git for Windows runs hooks with.
    if os.name == "nt":
        return str(Path(_git(repo, "var", "GIT_SHELL_PATH").stdout.strip()).with_name("bash.exe"))
    return "bash"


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
    env = {"SKIP_SECRET_SCAN": "1"}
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
        [_bash(repo), "-c", match.group(1)], cwd=repo, capture_output=True, text=True, check=True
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


def _commit_cfg(repo, name="settings.cfg", extra=""):
    # 30 lines, so appending one keeps Git's rename and copy similarity high.
    (repo / name).write_text("".join(f"option_{i} = {i}\n" for i in range(30)) + extra)
    _git(repo, "add", name)
    res = _git(repo, "commit", "-m", "seed", env={"SKIP_SECRET_SCAN": "1"})
    assert res.returncode == 0, res.stderr


def _staged_statuses(repo, *args):
    out = _git(repo, "diff", "--cached", "--name-status", *args).stdout
    return [line.split("\t")[0][0] for line in out.splitlines()]


@pytest.mark.parametrize("attributes", ["", "*.cfg -diff\n"], ids=["text", "marked-binary"])
def test_blocks_secret_added_in_a_rename(tmp_path, attributes):
    # Regression (#19): a file moved and edited in one commit is staged as R,
    # which the old ACM filter skipped, so the added secret was committed.
    repo = _init_repo(tmp_path)
    (repo / ".gitattributes").write_text(attributes)
    _commit_cfg(repo)
    _git(repo, "mv", "settings.cfg", "app.cfg")
    with (repo / "app.cfg").open("a") as f:
        f.write(FAKE_KEY_LINE)
    _git(repo, "add", "app.cfg")
    assert _staged_statuses(repo, "-M") == ["R"], "premise: Git must stage a rename"
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a secret added during a rename should be blocked"
    assert "BLOCKED: possible secret in app.cfg" in res.stderr


@pytest.mark.parametrize("attributes", ["", "*.cfg -diff\n"], ids=["text", "marked-binary"])
@pytest.mark.parametrize("renames", ["true", "false"])
def test_allows_pure_rename_of_file_with_existing_secret(tmp_path, renames, attributes):
    # Only the lines a commit adds are scanned. Diffing the new path alone loses
    # the rename pairing and reads the whole moved file as added; so does a
    # diff.renames=false setting, which the guard must not depend on.
    repo = _init_repo(tmp_path)
    _git(repo, "config", "diff.renames", renames)
    (repo / ".gitattributes").write_text(attributes)
    _commit_cfg(repo, extra=FAKE_KEY_LINE)
    _git(repo, "mv", "settings.cfg", "app.cfg")
    res = _git(repo, "commit", "-m", "move")
    assert res.returncode == 0, f"a pure rename adds no lines: {res.stderr}"


def test_blocks_secret_added_in_a_copy(tmp_path):
    # diff.renames=copies makes Git stage a copy of a changed file as C.
    repo = _init_repo(tmp_path)
    _git(repo, "config", "diff.renames", "copies")
    _commit_cfg(repo)
    shutil.copy(repo / "settings.cfg", repo / "app.cfg")
    with (repo / "app.cfg").open("a") as f:
        f.write(FAKE_KEY_LINE)
    with (repo / "settings.cfg").open("a") as f:
        f.write("option_30 = 30\n")
    _git(repo, "add", "settings.cfg", "app.cfg")
    assert sorted(_staged_statuses(repo)) == ["C", "M"], "premise: Git must stage a copy"
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a secret added in a copy should be blocked"
    assert "BLOCKED: possible secret in app.cfg" in res.stderr


def test_blocks_secret_in_file_replacing_a_symlink(tmp_path):
    # A symlink replaced by a regular file is staged as T (type change), which
    # the old ACM filter also skipped.
    repo = _init_repo(tmp_path)
    # Git for Windows runs with core.symlinks false, and Git then keeps a symlink's mode
    # for the regular file that replaces it, so nothing is staged as a type change.
    _git(repo, "config", "core.symlinks", "true")
    (repo / "target.cfg").write_text("x = 1\n")
    try:
        os.symlink("target.cfg", repo / "app.cfg")
    except OSError as e:
        pytest.skip(f"Windows creates symlinks only with Developer Mode or admin rights: {e}")
    _git(repo, "add", "target.cfg", "app.cfg")
    assert _git(repo, "commit", "-m", "link").returncode == 0
    (repo / "app.cfg").unlink()
    (repo / "app.cfg").write_text(FAKE_KEY_LINE)
    _git(repo, "add", "app.cfg")
    assert _staged_statuses(repo) == ["T"], "premise: Git must stage a type change"
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a secret in a file replacing a symlink should be blocked"
    assert "BLOCKED: possible secret in app.cfg" in res.stderr


@pytest.mark.parametrize(
    ("first_line", "message"),
    [
        ("AWS_KEY=" + "AKIA" + "QRSTUVWXYZABCDEF\n", "BLOCKED: possible secret in"),
        (
            'password = "' + "hunter2" * 3 + '"\n',
            "BLOCKED: possible secret (keyword=value) in",
        ),
    ],
    ids=["structural", "keyword"],
)
def test_blocks_secret_near_top_of_large_file(tmp_path, first_line, message):
    # Regression (#22): grep -q stops reading at its first match. When the additions
    # outran the pipe buffer, the writer died of SIGPIPE, pipefail turned that into a
    # failed check, and the file passed. About 1 MB of filler follows the secret.
    repo = _init_repo(tmp_path)
    filler = "".join(f"setting_{i:05d} = an ordinary configuration value\n" for i in range(20_000))
    (repo / "big.cfg").write_text(first_line + filler)
    _git(repo, "add", "big.cfg")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a secret at the top of a large file should be blocked"
    assert f"{message} big.cfg" in res.stderr


@pytest.mark.parametrize(
    ("key", "value", "attributes"),
    [
        ("diff.external", "true", ""),
        ("diff.hide.command", "true", "*.cfg diff=hide\n"),
        ("diff.hide.textconv", "true", "*.cfg diff=hide\n"),
        ("color.ui", "always", ""),
    ],
    ids=["external-diff", "diff-driver", "textconv", "color"],
)
def test_scans_staged_bytes_whatever_the_diff_config(tmp_path, key, value, attributes):
    # The scan reads git diff output. An external diff, a textconv filter or colour
    # codes would replace the staged bytes and hide every added line.
    repo = _init_repo(tmp_path)
    _git(repo, "config", key, value)
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text(attributes)
    (repo / "app.cfg").write_text(FAKE_KEY_LINE)
    _git(repo, "add", "app.cfg")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, f"{key}={value} must not hide a staged secret"
    assert "BLOCKED: possible secret in app.cfg" in res.stderr


@pytest.mark.parametrize(
    ("name", "attributes", "config"),
    [
        ("a.cfg", "", {}),
        ("b.cfg", "*.cfg -diff\n", {}),
        ("c.env", "*.env binary\n", {}),
        ("e.cfg", "*.cfg diff=opaque\n", {"diff.opaque.binary": "true"}),
    ],
    ids=["plain", "minus-diff", "binary-macro", "binary-driver"],
)
def test_blocks_secret_in_text_that_git_calls_binary(tmp_path, name, attributes, config):
    # Regression (#26): one .gitattributes line, or a diff driver set to binary, makes
    # Git report a text file as binary, and the guard skipped every such file.
    repo = _init_repo(tmp_path)
    for key, value in config.items():
        _git(repo, "config", key, value)
    (repo / ".gitattributes").write_text(attributes)
    (repo / name).write_text(FAKE_KEY_LINE)
    _git(repo, "add", name)
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, f"{attributes or 'no attribute'} must not hide a staged secret"
    assert f"BLOCKED: possible secret in {name}" in res.stderr


@pytest.mark.parametrize(
    "attributes",
    ["", "*.txt binary\n", "*.txt diff\n"],
    ids=["unmarked", "marked-binary", "forced-text"],
)
@pytest.mark.parametrize(
    ("padding", "blocked"),
    [("", False), ("x" * 8100 + "\n", True)],
    ids=["nul-in-first-8000-bytes", "nul-after-8000-bytes"],
)
def test_scans_text_unless_it_has_an_early_nul_byte_and_no_byte_order_mark(
    tmp_path, attributes, padding, blocked
):
    # Git calls content binary only when a NUL byte falls in its first 8000 bytes, and
    # the guard follows that rule whatever the attributes say. An early NUL is a known
    # limit (#26): that file is not scanned, unless it starts with a UTF-16 byte-order
    # mark (#35). A later NUL must not hide the file either, from Git or from grep,
    # which reads a NUL in its input as binary and prints nothing.
    repo = _init_repo(tmp_path)
    (repo / ".gitattributes").write_text(attributes)
    (repo / "notes.txt").write_text(FAKE_KEY_LINE + padding + "\0\n")
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "x")
    assert (res.returncode != 0) is blocked, res.stderr
    assert ("BLOCKED: possible secret in notes.txt" in res.stderr) is blocked


UTF16 = {"le": (codecs.BOM_UTF16_LE, "utf-16-le"), "be": (codecs.BOM_UTF16_BE, "utf-16-be")}
# The hard case: with the NUL bytes gone, the mark and every character outside ASCII are
# left as bytes that are not valid UTF-8, and macOS grep then matches nothing on that line.
UTF8_LOCALE = {"LC_ALL": "en_US.UTF-8"}


def _utf16(text, order, mark=True):
    # CRLF line endings, as Windows PowerShell 5.1 writes with > and Out-File.
    bom, codec = UTF16[order]
    return (bom if mark else b"") + text.replace("\n", "\r\n").encode(codec)


@pytest.mark.parametrize("order", ["le", "be"])
@pytest.mark.parametrize(
    "before",
    # 日 has no NUL byte in UTF-16; these lengths straddle the 8000-byte NUL sample.
    ["", "name = demo\n", "Schlüssel für 日本: ", "日" * 3998, "日" * 3999],
    ids=[
        "on-the-first-line",
        "on-a-later-line",
        "after-non-ascii-text",
        "first-nul-inside-sample",
        "first-nul-outside-sample",
    ],
)
def test_blocks_secret_in_utf16_text_with_a_byte_order_mark(tmp_path, order, before):
    # Regression (#35): UTF-16 has a NUL beside every ASCII character, so the guard read
    # it as binary and skipped it. Windows PowerShell 5.1 writes UTF-16 LE with a
    # byte-order mark by default, so a key redirected into a file was committed unseen.
    repo = _init_repo(tmp_path)
    (repo / "notes.txt").write_bytes(_utf16(before + FAKE_KEY_LINE, order))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "x", env=UTF8_LOCALE)
    assert res.returncode != 0, "a secret in UTF-16 text with a mark should be blocked"
    assert "BLOCKED: possible secret in notes.txt" in res.stderr
    assert "BLOCKED: possible secret (keyword=value) in notes.txt" in res.stderr


@pytest.mark.parametrize("order", ["le", "be"])
def test_strict_mode_reads_tokens_in_utf16_text(tmp_path, order):
    # The token check reads the tokens grep prints, and macOS grep prints none from a
    # line that holds the mark's bytes.
    repo = _init_repo(tmp_path)
    (repo / "app.cfg").write_bytes(_utf16("blob = " + "Ab1Cd2Ef3Gh4" * 2 + "\n", order))
    _git(repo, "add", "app.cfg")
    res = _git(repo, "commit", "-m", "x", env={**UTF8_LOCALE, "SECRET_SCAN_STRICT": "1"})
    assert res.returncode != 0, "strict mode should block a token in UTF-16 text"
    assert "BLOCKED (strict): high-entropy token in app.cfg" in res.stderr


@pytest.mark.parametrize("order", ["le", "be"])
def test_allows_edit_of_utf16_file_with_existing_secret(tmp_path, order):
    # Only the lines a commit adds are scanned, in UTF-16 as in any other text. The
    # seed commit is also the bypass: it holds a key and passes on SKIP_SECRET_SCAN=1.
    repo = _init_repo(tmp_path)
    held = "".join(f"option_{i} = {i}\n" for i in range(30)) + FAKE_KEY_LINE
    (repo / "notes.txt").write_bytes(_utf16(held, order))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "seed", env={**UTF8_LOCALE, "SKIP_SECRET_SCAN": "1"})
    assert res.returncode == 0, f"the documented bypass should work: {res.stderr}"
    (repo / "notes.txt").write_bytes(_utf16(held + "option_30 = 30\n", order))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "edit", env=UTF8_LOCALE)
    assert res.returncode == 0, f"the edit adds no key: {res.stderr}"
    assert not res.stderr, f"a clean scan should be quiet: {res.stderr}"


@pytest.mark.parametrize("order", ["le", "be"])
def test_skips_utf16_text_without_a_byte_order_mark(tmp_path, order):
    # Known limit: without the mark nothing cheap tells UTF-16 from binary, so it is
    # skipped as binary is, and SETUP.md says so.
    repo = _init_repo(tmp_path)
    (repo / "notes.txt").write_bytes(_utf16(FAKE_KEY_LINE, order, mark=False))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "x", env=UTF8_LOCALE)
    assert res.returncode == 0, f"UTF-16 without a mark is not scanned: {res.stderr}"
    assert not res.stderr, f"a skipped file should be quiet: {res.stderr}"


def test_blocks_secret_after_a_byte_that_is_not_valid_utf8(tmp_path):
    # Regression (#39): in a UTF-8 locale macOS grep stops reading a line at a byte that is
    # not valid UTF-8, so a key after an accented letter in Latin-1 text was committed
    # unseen. The same commit was blocked on Linux, and on macOS in the C locale.
    repo = _init_repo(tmp_path)
    (repo / "notes.txt").write_bytes(("clé: " + FAKE_KEY_LINE).encode("latin-1"))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "x", env=UTF8_LOCALE)
    assert res.returncode != 0, "a secret after a byte that is not valid UTF-8 should be blocked"
    assert "BLOCKED: possible secret in notes.txt" in res.stderr
    assert "BLOCKED: possible secret (keyword=value) in notes.txt" in res.stderr


def test_blocks_secret_on_a_line_that_starts_with_a_byte_that_is_not_valid_utf8(tmp_path):
    # Regression (#39): the diff puts "+" in front of an added line, and in a UTF-8 locale
    # macOS grep cannot match that "+" when the byte after it is not valid UTF-8. The filter
    # that picks the added lines dropped the line before anything looked for a key. An
    # accented capital in Latin-1 text, or a bullet in Windows-1252, starts a line this way.
    repo = _init_repo(tmp_path)
    (repo / "notes.txt").write_bytes(("École: " + FAKE_KEY_LINE).encode("latin-1"))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "x", env=UTF8_LOCALE)
    assert res.returncode != 0, "a secret on a line that starts with such a byte should be blocked"
    assert "BLOCKED: possible secret in notes.txt" in res.stderr
    assert "BLOCKED: possible secret (keyword=value) in notes.txt" in res.stderr


def test_strict_mode_reads_tokens_after_a_byte_that_is_not_valid_utf8(tmp_path):
    # The token check reads the tokens grep prints, and macOS grep prints none from such
    # a byte to the end of its line.
    repo = _init_repo(tmp_path)
    (repo / "app.cfg").write_bytes(("clé = " + "Ab1Cd2Ef3Gh4" * 2 + "\n").encode("latin-1"))
    _git(repo, "add", "app.cfg")
    res = _git(repo, "commit", "-m", "x", env={**UTF8_LOCALE, "SECRET_SCAN_STRICT": "1"})
    assert res.returncode != 0, "strict mode should block a token after such a byte"
    assert "BLOCKED (strict): high-entropy token in app.cfg" in res.stderr


def test_allows_edit_of_latin1_file_with_existing_secret(tmp_path):
    # Only the lines a commit adds are scanned, and a line that is not valid UTF-8 and
    # holds no key passes without a word from grep, tr or Bash.
    repo = _init_repo(tmp_path)
    held = "".join(f"réglage_{i} = {i}\n" for i in range(30)) + "clé: " + FAKE_KEY_LINE
    (repo / "notes.txt").write_bytes(held.encode("latin-1"))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "seed", env={**UTF8_LOCALE, "SKIP_SECRET_SCAN": "1"})
    assert res.returncode == 0, f"the documented bypass should work: {res.stderr}"
    (repo / "notes.txt").write_bytes((held + "réglage_30 = 30\n").encode("latin-1"))
    _git(repo, "add", "notes.txt")
    res = _git(repo, "commit", "-m", "edit", env=UTF8_LOCALE)
    assert res.returncode == 0, f"the edit adds no key: {res.stderr}"
    assert not res.stderr, f"a clean scan should be quiet: {res.stderr}"


@pytest.mark.parametrize("held", ["", "name = demo\n"], ids=["in-a-new-file", "added-to-a-file"])
def test_blocks_secret_on_a_line_that_starts_with_two_plus_signs(tmp_path, held):
    # Regression (#42): the diff puts "+" in front of an added line, so text that starts
    # with "++" read as the diff's own "+++ b/<path>" header and was dropped with it. Bash
    # writes "++ " in front of each command it traces inside a command substitution, so a
    # saved trace log holds a key on exactly such a line.
    repo = _init_repo(tmp_path)
    if held:
        (repo / "trace.log").write_text(held)
        _git(repo, "add", "trace.log")
        assert _git(repo, "commit", "-m", "seed").returncode == 0
    (repo / "trace.log").write_text(held + "++ " + FAKE_KEY_LINE)
    _git(repo, "add", "trace.log")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a secret on a line that starts with ++ should be blocked"
    assert "BLOCKED: possible secret in trace.log" in res.stderr
    assert "BLOCKED: possible secret (keyword=value) in trace.log" in res.stderr


def test_strict_mode_reads_tokens_on_a_line_that_starts_with_two_plus_signs(tmp_path):
    repo = _init_repo(tmp_path)
    (repo / "trace.log").write_text("++ blob=" + "Ab1Cd2Ef3Gh4" * 2 + "\n")
    _git(repo, "add", "trace.log")
    res = _git(repo, "commit", "-m", "x", env={"SECRET_SCAN_STRICT": "1"})
    assert res.returncode != 0, "strict mode should block a token on a line that starts with ++"
    assert "BLOCKED (strict): high-entropy token in trace.log" in res.stderr


@pytest.mark.parametrize("order", ["le", "be"])
def test_blocks_secret_on_a_utf16_line_that_starts_with_two_plus_signs(tmp_path, order):
    # On a later line of a UTF-16 file the "+" the diff adds is followed by a NUL, so the
    # line never read as the header while the NUL bytes were deleted after the lines were
    # picked. It must hold whichever comes first (#41 proposes deleting them before).
    repo = _init_repo(tmp_path)
    (repo / "trace.log").write_bytes(_utf16("name = demo\n++ " + FAKE_KEY_LINE, order))
    _git(repo, "add", "trace.log")
    res = _git(repo, "commit", "-m", "x", env=UTF8_LOCALE)
    assert res.returncode != 0, "a secret on a UTF-16 line that starts with ++ should be blocked"
    assert "BLOCKED: possible secret in trace.log" in res.stderr


# A path that matches a structural pattern, built from fragments like FAKE_KEY_LINE.
KEY_LIKE_NAME = "AKIA" + "QRSTUVWXYZABCDEF" + ".txt"


def test_allows_clean_file_whose_path_looks_like_a_key(tmp_path):
    # Only added text is scanned. The diff's header holds the path, and a path is not
    # added text: the header must stay out of the scan however the added lines are picked.
    repo = _init_repo(tmp_path)
    (repo / KEY_LIKE_NAME).write_text("x = 1\n")
    _git(repo, "add", KEY_LIKE_NAME)
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode == 0, f"a file is not blocked for its path: {res.stderr}"


def test_allows_clean_file_replacing_a_symlink_at_a_path_that_looks_like_a_key(tmp_path):
    # Git prints a type change as a deletion and a creation, so this one scan reads two
    # headers, and both hold the path. Dropping the first "+" line of the diff would
    # leave the second in the scan.
    repo = _init_repo(tmp_path)
    _git(repo, "config", "core.symlinks", "true")  # see the other type-change test
    (repo / "target.cfg").write_text("x = 1\n")
    try:
        os.symlink("target.cfg", repo / KEY_LIKE_NAME)
    except OSError as e:
        pytest.skip(f"Windows creates symlinks only with Developer Mode or admin rights: {e}")
    _git(repo, "add", "target.cfg", KEY_LIKE_NAME)
    assert _git(repo, "commit", "-m", "link").returncode == 0
    (repo / KEY_LIKE_NAME).unlink()
    (repo / KEY_LIKE_NAME).write_text("x = 1\n")
    _git(repo, "add", KEY_LIKE_NAME)
    assert _staged_statuses(repo) == ["T"], "premise: Git must stage a type change"
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode == 0, f"a file is not blocked for its path: {res.stderr}"


def test_blocks_commit_when_the_staged_diff_cannot_be_read(tmp_path):
    # The scan reads git diff output, and a diff that fails prints none, so every staged
    # file would pass unread. Git older than 2.22 fails this way, on the option that marks
    # the added lines; a damaged index stands in for it here. The hook is run directly:
    # git commit would stop at the index before it ran the hook.
    repo = _init_repo(tmp_path)
    (repo / "app.cfg").write_text(FAKE_KEY_LINE)
    _git(repo, "add", "app.cfg")
    (tmp_path / "index").write_bytes(b"not an index")
    res = subprocess.run(
        [_bash(repo), ".githooks/pre-commit"],
        cwd=repo,
        env={**GIT_ENV, "GIT_INDEX_FILE": str(tmp_path / "index")},
        capture_output=True,
        text=True,
    )
    assert res.returncode == 1, f"a scan that cannot read the diff must not pass: {res.stderr}"
    assert "Commit blocked" in res.stderr
    assert "SKIP_SECRET_SCAN=1" in res.stderr


def test_blocks_secret_replacing_binary_content(tmp_path):
    # Git calls a change binary when either side is. The new text is scanned, and the
    # old side's NUL bytes, now in the diff, must not make grep read it as binary.
    repo = _init_repo(tmp_path)
    (repo / "app.cfg").write_text("legacy\0\n")
    _git(repo, "add", "app.cfg")
    assert _git(repo, "commit", "-m", "seed").returncode == 0
    (repo / "app.cfg").write_text(FAKE_KEY_LINE)
    _git(repo, "add", "app.cfg")
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode != 0, "a secret replacing binary content should be blocked"
    assert "BLOCKED: possible secret in app.cfg" in res.stderr


@pytest.mark.parametrize("attributes", ["", "*.dat diff\n"], ids=["unmarked", "forced-text"])
def test_allows_large_binary_with_key_like_bytes(tmp_path, attributes):
    # A real binary is not scanned, so key-like bytes after its first NUL are no false
    # positive. The guard reads only its first 8000 bytes: the rest of a 1 MB blob must
    # not fail the read, and bytes that are not valid UTF-8 must not stop the check.
    repo = _init_repo(tmp_path)
    (repo / ".gitattributes").write_text(attributes)
    (repo / "blob.dat").write_bytes(b"\0\n" + FAKE_KEY_LINE.encode() + bytes(range(256)) * 4096)
    _git(repo, "add", "blob.dat")
    res = _git(repo, "commit", "-m", "x", env={"LC_ALL": "en_US.UTF-8"})
    assert res.returncode == 0, f"a binary file should pass: {res.stderr}"
    assert not res.stderr, f"a binary scan should be quiet: {res.stderr}"


def test_strict_mode_blocks_high_entropy_token(tmp_path):
    # Off by default; SECRET_SCAN_STRICT=1 adds a mixed-case-and-digit token check.
    repo = _init_repo(tmp_path)
    (repo / "app.cfg").write_text("blob = " + "Ab1Cd2Ef3Gh4" * 2 + "\n")
    _git(repo, "add", "app.cfg")
    res = _git(repo, "commit", "-m", "x", env={"SECRET_SCAN_STRICT": "1"})
    assert res.returncode != 0, "strict mode should block a high-entropy token"
    assert "BLOCKED (strict): high-entropy token in app.cfg" in res.stderr
    res = _git(repo, "commit", "-m", "x")
    assert res.returncode == 0, f"the token check is off by default: {res.stderr}"
