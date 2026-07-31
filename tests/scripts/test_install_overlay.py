import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "install-overlay.sh"
MANIFEST_REL = "docs/ai/install-manifest.txt"


def _init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    return path


def _git(*args, cwd=REPO_ROOT):
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def _read_manifest(target):
    """Parse the install manifest into {path: (mode, type, oid, commit, tree)}."""
    entries = {}
    for line in (target / MANIFEST_REL).read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        meta, tab, path = line.partition("\t")
        assert tab, f"entry must separate the path with a tab: {line!r}"
        mode, kind, oid, commit, tree = meta.split(" ")
        entries[path] = (mode, kind, oid, commit, tree)
    return entries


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
    # The manifest is written by the installer, not copied from starter/.
    assert landed == _tracked_starter_paths() | {MANIFEST_REL}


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


def test_records_a_manifest_covering_every_installed_path(tmp_path):
    # Without a per-path baseline an upgrade cannot tell untouched kit content
    # from an adopter edit, so it can only skip-and-report. See docs/DECISIONS.md.
    target = _init_repo(tmp_path / "proj")
    _install(target)

    entries = _read_manifest(target)
    assert set(entries) == _tracked_starter_paths()
    assert list(entries) == sorted(entries), "entries must be path-sorted for reviewable diffs"


def test_manifest_records_the_source_commit_and_starter_tree(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)

    commit = _git("rev-parse", "HEAD")
    tree = _git("rev-parse", "HEAD:starter")
    for _mode, _kind, _oid, entry_commit, entry_tree in _read_manifest(target).values():
        assert entry_commit == commit
        assert entry_tree == tree


def test_manifest_records_the_bytes_and_mode_that_landed(tmp_path):
    # The blob OID is hashed from the installed file, not read from the index:
    # a dirty starter/ checkout installs bytes the committed tree does not describe.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    entries = _read_manifest(target)

    for rel in ("docs/ai/PROJECT-CONTEXT.md", ".githooks/pre-commit"):
        _mode, kind, oid, _commit, _tree = entries[rel]
        assert kind == "blob"
        assert oid == _git("hash-object", "--no-filters", str(target / rel), cwd=target)

    assert entries[".githooks/pre-commit"][0] == "100755", "the hook is executable"
    assert entries["docs/ai/PROJECT-CONTEXT.md"][0] == "100644"


def test_manifest_hashes_landed_bytes_without_git_filters(tmp_path):
    source = _init_repo(tmp_path / "toolkit")
    (source / "tools").mkdir()
    shutil.copy2(SCRIPT, source / "tools" / SCRIPT.name)
    (source / "starter").mkdir()
    (source / "starter" / "SETUP.md").write_text("setup\n")
    (source / "starter" / "filtered.txt").write_text("lower\n")
    (source / ".gitattributes").write_text("*.txt filter=uppercase\n")
    subprocess.run(
        ["git", "config", "filter.uppercase.clean", "tr '[:lower:]' '[:upper:]'"],
        cwd=source,
        check=True,
    )
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@e",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@e",
    }
    subprocess.run(["git", "add", ".gitattributes", "starter"], cwd=source, check=True)
    subprocess.run(["git", "commit", "-qm", "kit"], cwd=source, check=True, env=env)
    target = _init_repo(tmp_path / "proj")

    subprocess.run(["bash", str(source / "tools" / SCRIPT.name), str(target)], check=True)

    landed = target / "filtered.txt"
    raw_oid = _git("hash-object", "--no-filters", str(landed), cwd=source)
    filtered_oid = _git("hash-object", str(landed), cwd=source)
    assert raw_oid != filtered_oid, "precondition: the clean filter must change the hash"
    assert _read_manifest(target)["filtered.txt"][2] == raw_oid


def test_manifest_omits_paths_the_installer_left_alone(tmp_path):
    # A skipped path holds adopter content. Recording a kit baseline for it would
    # tell a later upgrade the adopter's own file was untouched kit content.
    target = _init_repo(tmp_path / "proj")
    (target / ".github").mkdir()
    (target / ".github" / "copilot-instructions.md").write_text("MINE\n")

    _install(target)

    assert ".github/copilot-instructions.md" not in _read_manifest(target)


def test_reinstall_keeps_the_baseline_for_previously_installed_paths(tmp_path):
    # A re-run copies only absent paths. Writing a manifest from that run alone
    # would drop the baseline for everything installed the first time.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    first = _read_manifest(target)
    restored = "docs/ai/safety-rules.md"
    (target / restored).unlink()

    res = _install(target)

    assert "Copied 1 overlay file(s)" in res.stdout
    second = _read_manifest(target)
    assert set(second) == set(first)
    assert second[restored] == first[restored]


def test_refuses_to_overwrite_a_foreign_file_at_the_manifest_path(tmp_path):
    target = _init_repo(tmp_path / "proj")
    (target / "docs" / "ai").mkdir(parents=True)
    mine = target / MANIFEST_REL
    mine.write_text("MINE\n")

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 6
    assert MANIFEST_REL in res.stderr
    assert mine.read_text() == "MINE\n"
    assert not (target / ".githooks").exists(), "must refuse before copying anything"


def test_does_not_overwrite_a_manifest_created_or_changed_during_install(tmp_path):
    source = _init_repo(tmp_path / "toolkit")
    (source / "tools").mkdir()
    shutil.copy2(SCRIPT, source / "tools" / SCRIPT.name)
    (source / "starter").mkdir()
    (source / "starter" / "SETUP.md").write_text("setup\n")
    for index in range(5):
        (source / "starter" / f"file-{index}.txt").write_text(f"{index}\n")
    real_cp = shutil.which("cp")
    assert real_cp
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "cp"
    wrapper.write_text(f'#!/usr/bin/env bash\nsleep 0.05\nexec "{real_cp}" "$@"\n')
    wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@e",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@e",
    }
    subprocess.run(["git", "add", "starter"], cwd=source, check=True)
    subprocess.run(["git", "commit", "-qm", "kit"], cwd=source, check=True, env=env)
    target = _init_repo(tmp_path / "proj")
    (target / "docs" / "ai").mkdir(parents=True)
    manifest = target / MANIFEST_REL

    proc = subprocess.Popen(
        ["bash", str(source / "tools" / SCRIPT.name), str(target)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    deadline = time.monotonic() + 5
    while not (target / "SETUP.md").exists() and proc.poll() is None:
        assert time.monotonic() < deadline, "installer did not reach the copy loop"
        time.sleep(0.01)
    if manifest.exists():
        manifest.write_text("MINE\n")
    else:
        with manifest.open("x") as file:
            file.write("MINE\n")
    stdout, stderr = proc.communicate(timeout=5)

    assert proc.returncode != 0, (stdout, stderr)
    assert manifest.read_text() == "MINE\n"


def test_does_not_overwrite_a_destination_created_during_copy(tmp_path):
    target = _init_repo(tmp_path / "proj")
    real_cp = shutil.which("cp")
    assert real_cp
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "cp"
    wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'[[ "$2" == */starter/SETUP.md ]] && printf "MINE\\n" > "$RACE_DEST"\n'
        f'exec "{real_cp}" "$@"\n'
    )
    wrapper.chmod(0o755)
    mine = target / "SETUP.md"
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_DEST": str(mine),
    }

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)],
        capture_output=True,
        text=True,
        env=env,
    )

    assert res.returncode == 0, res.stderr
    assert mine.read_text() == "MINE\n"
    assert "SETUP.md" not in _read_manifest(target)


def test_failed_copy_leaves_no_partial_destination(tmp_path):
    target = _init_repo(tmp_path / "proj")
    real_cp = shutil.which("cp")
    assert real_cp
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "cp"
    wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'if [[ "$2" == */starter/SETUP.md ]]; then\n'
        f'  printf "PARTIAL\\n" > "${{!#}}"\n'
        f'  exit 42\n'
        f'fi\n'
        f'exec "{real_cp}" "$@"\n'
    )
    wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
    }

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)],
        capture_output=True,
        text=True,
        env=env,
    )

    assert res.returncode != 0
    assert all(not (target / rel).exists() for rel in _tracked_starter_paths())


def test_does_not_overwrite_a_manifest_changed_during_reinstall(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    restored = target / ".githooks" / "pre-commit"
    restored.rename(target / "pre-commit.bak")
    real_mv = shutil.which("mv")
    assert real_mv
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "mv"
    wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'if [[ "$1" == "$RACE_MANIFEST" || "${{!#}}" == "$RACE_MANIFEST" ]]; then\n'
        f'  printf "MINE\\n" > "$RACE_MANIFEST"\n'
        f'fi\n'
        f'exec "{real_mv}" "$@"\n'
    )
    wrapper.chmod(0o755)
    manifest = target / MANIFEST_REL
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_MANIFEST": str(manifest),
    }

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)],
        capture_output=True,
        text=True,
        env=env,
    )

    assert res.returncode != 0, (res.stdout, res.stderr)
    assert manifest.read_text() == "MINE\n"
    assert not restored.exists(), "failed transaction must roll back its restored file"


def test_failed_manifest_publication_rolls_back_copied_files(tmp_path):
    target = _init_repo(tmp_path / "proj")
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "sort"
    wrapper.write_text("#!/usr/bin/env bash\nexit 42\n")
    wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
    }

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)],
        capture_output=True,
        text=True,
        env=env,
    )

    assert res.returncode != 0
    assert all(not (target / rel).exists() for rel in _tracked_starter_paths())
    _install(target)
    assert set(_read_manifest(target)) == _tracked_starter_paths()


def test_rollback_uses_the_landed_identity_when_the_source_changes(tmp_path):
    source = _init_repo(tmp_path / "toolkit")
    (source / "tools").mkdir()
    shutil.copy2(SCRIPT, source / "tools" / SCRIPT.name)
    (source / "starter").mkdir()
    source_file = source / "starter" / "SETUP.md"
    source_file.write_text("ORIGINAL\n")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@e",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@e",
    }
    subprocess.run(["git", "add", "starter"], cwd=source, check=True)
    subprocess.run(["git", "commit", "-qm", "kit"], cwd=source, check=True, env=env)
    target = _init_repo(tmp_path / "proj")
    real_cp = shutil.which("cp")
    assert real_cp
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    cp_wrapper = wrapper_dir / "cp"
    cp_wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'"{real_cp}" "$@"\n'
        f'printf "CHANGED\\n" > "$RACE_SOURCE"\n'
    )
    cp_wrapper.chmod(0o755)
    sort_wrapper = wrapper_dir / "sort"
    sort_wrapper.write_text("#!/usr/bin/env bash\nexit 42\n")
    sort_wrapper.chmod(0o755)
    env.update(
        {
            "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
            "RACE_SOURCE": str(source_file),
        }
    )

    res = subprocess.run(
        ["bash", str(source / "tools" / SCRIPT.name), str(target)],
        capture_output=True,
        text=True,
        env=env,
    )

    assert res.returncode != 0
    assert source_file.read_text() == "CHANGED\n"
    assert not (target / "SETUP.md").exists()


def test_rollback_preserves_a_destination_changed_after_verification(tmp_path):
    target = _init_repo(tmp_path / "proj")
    real_git = shutil.which("git")
    assert real_git
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    git_wrapper = wrapper_dir / "git"
    git_wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'"{real_git}" "$@"\n'
        f'status=$?\n'
        f'last="${{!#}}"\n'
        f'if [[ "$*" == *"hash-object --no-filters"* ]] &&\n'
        f'   {{ [[ "$last" == "$RACE_DEST" ]] || '
        f'[[ "$last" == "$RACE_DEST.rollback."* ]]; }}; then\n'
        f'  printf "MINE\\n" > "$RACE_DEST"\n'
        f'fi\n'
        f'exit "$status"\n'
    )
    git_wrapper.chmod(0o755)
    sort_wrapper = wrapper_dir / "sort"
    sort_wrapper.write_text("#!/usr/bin/env bash\nexit 42\n")
    sort_wrapper.chmod(0o755)
    mine = target / "SETUP.md"
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_DEST": str(mine),
    }

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)],
        capture_output=True,
        text=True,
        env=env,
    )

    assert res.returncode != 0
    assert mine.read_text() == "MINE\n"


def test_leaves_an_adopter_file_at_the_temp_manifest_path_alone(tmp_path):
    # A fixed "$manifest.tmp" is an adopter path like any other. Redirecting into
    # it truncates their file, and the follow-up mv then deletes the path.
    target = _init_repo(tmp_path / "proj")
    (target / "docs" / "ai").mkdir(parents=True)
    theirs = target / (MANIFEST_REL + ".tmp")
    theirs.write_text("MINE\n")

    _install(target)

    assert theirs.read_text() == "MINE\n"
    assert _read_manifest(target), "the install still records a baseline"


def test_does_not_follow_a_symlink_at_the_temp_manifest_path(tmp_path):
    # Redirecting through a symlink writes wherever it points -- outside the repo.
    target = _init_repo(tmp_path / "proj")
    (target / "docs" / "ai").mkdir(parents=True)
    canary = tmp_path / "canary.txt"
    canary.write_text("UNTOUCHED\n")
    Path(str(target / MANIFEST_REL) + ".tmp").symlink_to(canary)

    _install(target)

    assert canary.read_text() == "UNTOUCHED\n"


def test_refuses_to_rewrite_a_manifest_with_a_malformed_entry(tmp_path):
    # Fails closed, and before copying: an upgrade that misreads a corrupted
    # entry as unchanged overwrites adopter work.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    manifest.write_text(manifest.read_text() + "not an entry\n")
    (target / ".githooks" / "pre-commit").unlink()

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 6
    assert "malformed entry" in res.stderr
    assert manifest.read_text().endswith("not an entry\n"), "must not rewrite it"
    assert not (target / ".githooks" / "pre-commit").exists(), "must refuse before copying"


def test_reinstall_preserves_an_unterminated_final_manifest_entry(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    before = _read_manifest(target)
    data = manifest.read_bytes()
    assert data.endswith(b"\n")
    manifest.write_bytes(data[:-1])

    _install(target)

    assert _read_manifest(target) == before


def test_reinstall_accepts_a_manifest_checked_out_with_crlf(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    before = _read_manifest(target)
    manifest.write_bytes(manifest.read_bytes().replace(b"\n", b"\r\n"))

    _install(target)

    assert _read_manifest(target) == before


def test_accepts_sha256_length_object_ids(tmp_path):
    # Entry validation must not hard-code 40 hex: a sha256 repository records 64.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    widened = []
    for line in manifest.read_text().splitlines():
        if line.startswith("#"):
            widened.append(line)
            continue
        meta, tab, path = line.partition("\t")
        mode, kind, *oids = meta.split(" ")
        widened.append(" ".join([mode, kind, *(o + o[:24] for o in oids)]) + tab + path)
    manifest.write_text("\n".join(widened) + "\n")
    (target / ".githooks" / "pre-commit").unlink()

    res = _install(target)

    assert "Copied 1 overlay file(s)" in res.stdout
    assert len(_read_manifest(target)) == len(_tracked_starter_paths())


@pytest.mark.parametrize(
    ("mode", "oid_widths"),
    [
        ("100600", (40, 40, 40)),
        ("100644", (41, 40, 40)),
        ("100644", (40, 64, 64)),
    ],
)
def test_refuses_invalid_manifest_metadata(tmp_path, mode, oid_widths):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    entry_index = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    _meta, _tab, path = lines[entry_index].partition("\t")
    oids = " ".join("a" * width for width in oid_widths)
    lines[entry_index] = f"{mode} blob {oids}\t{path}"
    manifest.write_text("\n".join(lines) + "\n")

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 6
    assert "malformed entry" in res.stderr


@pytest.mark.parametrize(
    "bad_path", ["path\textra", "path\rtrash", "path\n# hidden", "path\n"]
)
def test_refuses_unrepresentable_manifest_paths(tmp_path, bad_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    entry_index = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    meta, _tab, _path = lines[entry_index].partition("\t")
    lines[entry_index] = f"{meta}\t{bad_path}"
    manifest.write_text("\n".join(lines) + "\n")

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 6
    assert "malformed entry" in res.stderr


def test_refuses_a_symlinked_manifest_parent_before_copying(tmp_path):
    # Every docs/ai path can already exist, so the copy loop's own guard never
    # reaches one -- and it would fire mid-install if it did.
    target = _init_repo(tmp_path / "proj")
    outside = tmp_path / "outside"
    outside.mkdir()
    (target / "docs").mkdir()
    (target / "docs" / "ai").symlink_to(outside, target_is_directory=True)

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 5
    assert not (target / ".githooks").exists(), "must refuse before copying"
    assert not any(outside.iterdir())


def test_refuses_a_symlinked_source_overlay_path(tmp_path):
    # cp -p follows a symlink, so it would copy content from wherever the link
    # points and record it as a regular blob the kit never shipped.
    source = _init_repo(tmp_path / "toolkit")
    (source / "tools").mkdir()
    shutil.copy2(SCRIPT, source / "tools" / SCRIPT.name)
    (source / "starter").mkdir()
    (source / "starter" / "SETUP.md").write_text("setup\n")
    secret = tmp_path / "outside-the-kit.txt"
    secret.write_text("HOST CONTENT\n")
    (source / "starter" / "leaked.txt").symlink_to(secret)
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@e"}
    subprocess.run(["git", "add", "starter"], cwd=source, check=True)
    subprocess.run(["git", "commit", "-qm", "kit"], cwd=source, check=True, env=env)
    target = _init_repo(tmp_path / "proj")

    res = subprocess.run(
        ["bash", str(source / "tools" / SCRIPT.name), str(target)],
        capture_output=True, text=True,
    )

    assert res.returncode == 7
    assert "not a regular file" in res.stderr
    assert not (target / "SETUP.md").exists(), "must validate every source path before copying"
    assert not (target / "leaked.txt").exists()


def test_refuses_a_symlinked_source_overlay_parent(tmp_path):
    source = _init_repo(tmp_path / "toolkit")
    (source / "tools").mkdir()
    shutil.copy2(SCRIPT, source / "tools" / SCRIPT.name)
    (source / "starter").mkdir()
    (source / "starter" / "SETUP.md").write_text("setup\n")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@e",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@e",
    }
    subprocess.run(["git", "add", "starter"], cwd=source, check=True)
    subprocess.run(["git", "commit", "-qm", "kit"], cwd=source, check=True, env=env)
    outside = tmp_path / "outside-starter"
    (source / "starter").rename(outside)
    (source / "starter").symlink_to(outside, target_is_directory=True)
    target = _init_repo(tmp_path / "proj")

    res = subprocess.run(
        ["bash", str(source / "tools" / SCRIPT.name), str(target)],
        capture_output=True,
        text=True,
    )

    assert res.returncode == 7
    assert "symlinked source directory" in res.stderr
    assert not (target / "SETUP.md").exists()


def test_refuses_source_paths_the_manifest_cannot_encode(tmp_path):
    source = _init_repo(tmp_path / "toolkit")
    (source / "tools").mkdir()
    shutil.copy2(SCRIPT, source / "tools" / SCRIPT.name)
    (source / "starter").mkdir()
    (source / "starter" / "SETUP.md").write_text("setup\n")
    (source / "starter" / "line\nbreak.txt").write_text("content\n")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@e",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@e",
    }
    subprocess.run(["git", "add", "starter"], cwd=source, check=True)
    subprocess.run(["git", "commit", "-qm", "kit"], cwd=source, check=True, env=env)
    target = _init_repo(tmp_path / "proj")

    res = subprocess.run(
        ["bash", str(source / "tools" / SCRIPT.name), str(target)],
        capture_output=True,
        text=True,
    )

    assert res.returncode == 7
    assert "cannot be represented in the install manifest" in res.stderr
    assert not (target / "SETUP.md").exists()


def test_manifest_path_survives_the_recommended_gitignore_additions(tmp_path):
    # docs/ai/state/ is ignored by design. A manifest under it would be invisible
    # to git status and ordinary git add, so the baseline would never be committed.
    target = _init_repo(tmp_path / "proj")
    additions = (REPO_ROOT / "starter" / "gitignore-additions.txt").read_text()
    (target / ".gitignore").write_text(additions)

    res = subprocess.run(
        ["git", "check-ignore", "--no-index", MANIFEST_REL],
        cwd=target, capture_output=True, text=True,
    )

    assert res.returncode == 1, f"{MANIFEST_REL} must remain trackable"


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
