import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "install-overlay.sh"
MANIFEST_REL = "docs/ai/install-manifest.txt"
GENERATOR = REPO_ROOT / "tools" / "generate-context.sh"
# The marker generate-context.sh wrote through v0.2.0. Adapters already carrying it
# must stay generated output for both tools, whatever the marker says now.
LEGACY_MARKER = (
    "<!-- AUTO-GENERATED from docs/ai/PROJECT-CONTEXT.md — do not edit; "
    "run tools/generate-context.sh -->"
)


def _init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    return path


def _git(*args, cwd=REPO_ROOT):
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@e",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@e",
}


def _read_manifest(target):
    """Parse entries as (ownership, mode, type, oid, commit, tree, scheme)."""
    entries = {}
    for line in (target / MANIFEST_REL).read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        meta, tab, path = line.partition("\t")
        assert tab, f"entry must separate the path with a tab: {line!r}"
        own, mode, kind, oid, commit, tree, *scheme = meta.split(" ")
        entries[path] = (own, mode, kind, oid, commit, tree, scheme[0] if scheme else "raw")
    return entries


def _record_legacy_raw_manifest(target):
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    lines[0] = "# ai-toolkit overlay install manifest v2"
    for i, line in enumerate(lines):
        if line.startswith("#"):
            continue
        meta, _, path = line.partition("\t")
        own, mode, kind, _oid, commit, tree, *_scheme = meta.split(" ")
        raw = _git("hash-object", "--no-filters", str(target / path), cwd=target)
        lines[i] = f"{own} {mode} {kind} {raw} {commit} {tree}\t{path}"
    manifest.write_text("\n".join(lines) + "\n")
    _commit_all(target, "legacy raw baselines")


def _install(target):
    return subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True, check=True
    )


def _commit_all(repo, msg="wip"):
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", msg], cwd=repo, check=True, env=GIT_ENV)


def _write_kit_files(kit, files):
    """files maps a starter-relative path to content, or to (content, executable)."""
    for rel, spec in files.items():
        content, is_exec = spec if isinstance(spec, tuple) else (spec, False)
        path = kit / "starter" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o755 if is_exec else 0o644)


def _make_kit(path, files):
    """A synthetic toolkit checkout the upgrade tests can evolve between runs."""
    _init_repo(path)
    (path / "tools").mkdir()
    shutil.copy2(SCRIPT, path / "tools" / SCRIPT.name)
    _write_kit_files(path, {"SETUP.md": "setup\n", **files})
    _commit_all(path, "kit v1")
    return path


def _evolve_kit(kit, files=None, remove=()):
    if files:
        _write_kit_files(kit, files)
    for rel in remove:
        subprocess.run(["git", "rm", "-q", f"starter/{rel}"], cwd=kit, check=True)
    _commit_all(kit, "kit v2")


def _kit_script(kit):
    return kit / "tools" / SCRIPT.name


def _generator(kit):
    """The generator as a note must name it: in the kit checkout, not the project."""
    return f"{kit.resolve()}/tools/generate-context.sh"


def _copilot_file(marker, eol="\n", quoted=False):
    line = f"Our old adapter said {marker} at the top." if quoted else marker
    return eol.join(["# Copilot Instructions", "", line, "", "generated body", ""]).encode()


def _installed_target(tmp_path, kit, pre=None):
    """Install the kit into a fresh repo and commit, so upgrade preflight passes."""
    target = _init_repo(tmp_path / "proj")
    for rel, content in (pre or {}).items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    subprocess.run(
        ["bash", str(_kit_script(kit)), str(target)],
        capture_output=True, text=True, check=True,
    )
    _commit_all(target, "install")
    return target


def _diverged_target(tmp_path, kit, owner):
    """An install whose docs/pack.md holds MINE, recorded under the given ownership."""
    if owner == "unmanaged":
        return _installed_target(tmp_path, kit, pre={"docs/pack.md": "MINE\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("MINE\n")
    _commit_all(target, "edit")
    return target


def _upgrade(target, kit=None, dry_run=False, env=None):
    script = _kit_script(kit) if kit else SCRIPT
    cmd = ["bash", str(script), "--upgrade"]
    if dry_run:
        cmd.append("--dry-run")
    cmd.append(str(target))
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def _clone(src, dst, autocrlf):
    """Check src out as Git for Windows does by default (autocrlf) or as macOS/Linux do."""
    flag = "true" if autocrlf else "false"
    subprocess.run(
        ["git", "clone", "-q", "-c", f"core.autocrlf={flag}", str(src), str(dst)], check=True
    )
    if (dst / "tools" / SCRIPT.name).exists():
        # Bash cannot run a CRLF script, so a Windows toolkit checkout keeps it LF.
        shutil.copy2(SCRIPT, dst / "tools" / SCRIPT.name)
    return dst


def _blob_oid(data):
    return subprocess.run(
        ["git", "hash-object", "--stdin"], input=data, capture_output=True, check=True
    ).stdout.decode().strip()


def _plan(res):
    """The STATUS<TAB>path plan lines as {path: status}."""
    lines = [line for line in res.stdout.splitlines() if "\t" in line]
    return {line.split("\t", 1)[1]: line.split("\t", 1)[0] for line in lines}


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


def _github_reads_as_pr_template(rel):
    """True for a path GitHub could read as a pull request template.

    GitHub reads pull_request_template.md at the root, in .github/ or in docs/, and
    anything under a PULL_REQUEST_TEMPLATE/ directory there. Matching the name in any
    letter case, at any depth and with any extension over-approximates on purpose: a
    template the kit installs would override the adopter's own (docs/DECISIONS.md).
    """
    return any(part.split(".")[0] == "pull_request_template" for part in rel.lower().split("/"))


def _overlay_paths(target):
    return {p.relative_to(target).as_posix() for p in target.rglob("*")
            if p.relative_to(target).parts[0] != ".git"}


def _last_release_tag():
    tags = _git("tag", "--list", "v*").split()
    releases = [t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    if not releases:
        pytest.fail("this clone has no release tags; run git fetch --tags")
    return max(releases, key=lambda t: tuple(int(n) for n in t[1:].split(".")))


def test_pr_template_guard_matches_every_path_github_reads():
    for rel in ["pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md",
                "docs/Pull_Request_Template.md", ".github/PULL_REQUEST_TEMPLATE/kit.md",
                "docs/pull_request_template/a.md"]:
        assert _github_reads_as_pr_template(rel), rel
    for rel in ["docs/ai/pr-template.md", ".github/copilot-instructions.md"]:
        assert not _github_reads_as_pr_template(rel), rel


def test_install_and_upgrade_never_create_a_github_pr_template(tmp_path):
    # The adopter example is opt-in: a path GitHub reads would replace the adopter's
    # own template, or an organization default, without overwriting any file.
    fresh = _init_repo(tmp_path / "fresh")
    _install(fresh)
    assert "docs/ai/pr-template.md" in _overlay_paths(fresh)
    assert not {p for p in _overlay_paths(fresh) if _github_reads_as_pr_template(p)}

    old_kit = tmp_path / "old-kit"
    subprocess.run(["git", "clone", "-q", "--branch", _last_release_tag(), str(REPO_ROOT),
                    str(old_kit)], check=True, capture_output=True)
    upgraded = _init_repo(tmp_path / "upgraded")
    # A personal global ignore of .claude/ would leave the install uncommitted.
    (tmp_path / "no-excludes").write_text("")
    _git("config", "core.excludesFile", str(tmp_path / "no-excludes"), cwd=upgraded)
    _install_kit(old_kit, upgraded)
    _commit_all(upgraded, "install the last release")
    res = _upgrade(upgraded)
    assert res.returncode == 0, res.stderr
    assert "docs/ai/pr-template.md" in _overlay_paths(upgraded)
    assert not {p for p in _overlay_paths(upgraded) if _github_reads_as_pr_template(p)}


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
    # which leaves a Copilot team with /ai-* skills and no index behind them.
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


def _drop_hook(repo, name):
    hooks = repo / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / name).write_text("#!/bin/sh\n")


def test_warns_instead_of_turning_off_hooks_in_the_git_hooks_dir(tmp_path):
    # core.hooksPath overrides .git/hooks, and `config --get core.hooksPath`
    # cannot see the pre-commit framework or a hand-written hook there.
    target = _init_repo(tmp_path / "proj")
    _drop_hook(target, "pre-commit")

    res = _install(target)

    assert "already has Git hooks: pre-commit" in res.stdout
    assert "git config core.hooksPath .githooks" not in res.stdout


def test_sample_hooks_are_not_installed_hooks(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _drop_hook(target, "pre-commit.sample")

    res = _install(target)

    assert "already has Git hooks" not in res.stdout
    assert "git config core.hooksPath .githooks" in res.stdout


def test_finds_hooks_from_a_linked_worktree(tmp_path):
    # --git-path answers with an absolute path here, not .git/hooks.
    main = _init_repo(tmp_path / "main")
    (main / "file").write_text("x\n")
    _commit_all(main)
    worktree = tmp_path / "worktree"
    subprocess.run(["git", "worktree", "add", "-q", str(worktree)], cwd=main, check=True)
    _drop_hook(main, "pre-commit")

    res = _install(worktree)

    assert "already has Git hooks: pre-commit" in res.stdout


def test_the_kit_hook_is_not_mistaken_for_an_existing_one(tmp_path):
    # With core.hooksPath already at .githooks, --git-path answers with the
    # directory holding the hook this install just copied.
    target = _init_repo(tmp_path / "proj")
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=target, check=True)

    res = _install(target)

    assert "already has Git hooks" not in res.stdout


def test_records_a_manifest_covering_every_installed_path(tmp_path):
    # Without a per-path baseline an upgrade cannot tell untouched kit content
    # from an adopter edit, so it can only skip-and-report. See docs/DECISIONS.md.
    target = _init_repo(tmp_path / "proj")
    _install(target)

    entries = _read_manifest(target)
    assert set(entries) == _tracked_starter_paths()
    assert list(entries) == sorted(entries), "entries must be path-sorted for reviewable diffs"
    assert all(entry[0] == "managed" for entry in entries.values()), (
        "a clean install publishes every path, so every entry is a managed baseline"
    )


def test_manifest_records_the_source_commit_and_starter_tree(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)

    commit = _git("rev-parse", "HEAD")
    tree = _git("rev-parse", "HEAD:starter")
    for entry in _read_manifest(target).values():
        entry_commit, entry_tree = entry[4:6]
        assert entry_commit == commit
        assert entry_tree == tree


def test_manifest_records_the_bytes_and_mode_that_landed(tmp_path):
    # The blob OID is hashed from the installed file, not read from the index:
    # a dirty starter/ checkout installs bytes the committed tree does not describe.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    entries = _read_manifest(target)

    for rel in ("docs/ai/PROJECT-CONTEXT.md", ".githooks/pre-commit"):
        _own, _mode, kind, oid, _commit, _tree, scheme = entries[rel]
        assert kind == "blob"
        assert scheme == "crlf"
        assert oid == _git("hash-object", "--no-filters", str(target / rel), cwd=target)

    assert entries[".githooks/pre-commit"][1] == "100755", "the hook is executable"
    assert entries["docs/ai/PROJECT-CONTEXT.md"][1] == "100644"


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
    assert _read_manifest(target)["filtered.txt"][3] == raw_oid


def test_install_collision_gets_an_unmanaged_tombstone_not_a_baseline(tmp_path):
    # A skipped path holds adopter content. Recording a managed baseline for it
    # would tell a later upgrade the adopter's own file was untouched kit
    # content -- a licence to clobber it. The unmanaged entry records only
    # which kit version was offered there, so upgrade can detect a newer offer.
    target = _init_repo(tmp_path / "proj")
    (target / ".github").mkdir()
    mine = target / ".github" / "copilot-instructions.md"
    mine.write_text("MINE\n")

    _install(target)

    entry = _read_manifest(target)[".github/copilot-instructions.md"]
    assert entry[0] == "unmanaged"
    kit_copy = REPO_ROOT / "starter" / ".github" / "copilot-instructions.md"
    assert entry[3] == _git("hash-object", "--no-filters", str(kit_copy)), (
        "the tuple is the kit version offered, never the adopter's bytes"
    )
    assert entry[3] != _git("hash-object", "--no-filters", str(mine))


def test_plain_install_refuses_when_a_manifest_exists(tmp_path):
    # Upgrade subsumes every re-run use case, and a plain re-run would resurrect
    # paths the adopter deliberately deleted (it copies whatever is absent).
    target = _init_repo(tmp_path / "proj")
    _install(target)
    deleted = target / "docs" / "ai" / "safety-rules.md"
    deleted.unlink()

    res = subprocess.run(
        ["bash", str(SCRIPT), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 6
    assert "--upgrade" in res.stderr
    assert not deleted.exists(), "the refusal must not restore the deletion"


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
    assert _read_manifest(target)["SETUP.md"][0] == "unmanaged", (
        "a destination that appeared mid-copy is adopter content: ownership only"
    )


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


def test_upgrade_aborts_and_rolls_back_when_the_manifest_changes_mid_run(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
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

    res = _upgrade(target, kit, env=env)

    assert res.returncode != 0, (res.stdout, res.stderr)
    assert manifest.read_text() == "MINE\n", "the raced manifest is what survives"
    assert (target / "docs" / "pack.md").read_text() == "v1\n", (
        "a failed manifest publication must roll the published update back"
    )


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


def test_upgrade_refuses_a_manifest_with_a_malformed_entry(tmp_path):
    # Fails closed, and before touching anything: an upgrade that misreads a
    # corrupted entry as unchanged overwrites adopter work.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    manifest.write_text(manifest.read_text() + "not an entry\n")
    hook = target / ".githooks" / "pre-commit"
    before = hook.read_bytes()

    res = _upgrade(target)

    assert res.returncode == 6
    assert "malformed entry" in res.stderr
    assert manifest.read_text().endswith("not an entry\n"), "must not rewrite it"
    assert hook.read_bytes() == before, "must refuse before changing anything"


def test_upgrade_accepts_an_unterminated_final_manifest_entry(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    manifest = target / MANIFEST_REL
    before = _read_manifest(target)
    data = manifest.read_bytes()
    assert data.endswith(b"\n")
    manifest.write_bytes(data[:-1])
    _commit_all(target, "strip newline")

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _read_manifest(target) == before


def test_upgrade_accepts_a_manifest_checked_out_with_crlf(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    manifest = target / MANIFEST_REL
    before = _read_manifest(target)
    manifest.write_bytes(manifest.read_bytes().replace(b"\n", b"\r\n"))
    _commit_all(target, "crlf")

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _read_manifest(target) == before


def test_upgrade_refuses_a_manifest_in_another_object_format(tmp_path):
    # A SHA-1 checkout cannot verify SHA-256 baselines (or vice versa); guessing
    # would misclassify every path. Widened OIDs must be refused, not accepted.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    widened = []
    for line in manifest.read_text().splitlines():
        if line.startswith("#"):
            widened.append(line)
            continue
        meta, tab, path = line.partition("\t")
        own, mode, kind, oid, commit, tree, scheme = meta.split(" ")
        widened.append(
            " ".join([own, mode, kind, *(o + o[:24] for o in (oid, commit, tree)), scheme])
            + tab + path
        )
    manifest.write_text("\n".join(widened) + "\n")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "object format" in res.stderr


@pytest.mark.parametrize(
    ("own", "mode", "oid_widths"),
    [
        ("managed", "100600", (40, 40, 40)),
        ("managed", "100644", (41, 40, 40)),
        ("managed", "100644", (40, 64, 64)),
        ("owned", "100644", (40, 40, 40)),
    ],
)
def test_upgrade_refuses_invalid_manifest_metadata(tmp_path, own, mode, oid_widths):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    entry_index = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    _meta, _tab, path = lines[entry_index].partition("\t")
    oids = " ".join("a" * width for width in oid_widths)
    lines[entry_index] = f"{own} {mode} blob {oids} crlf\t{path}"
    manifest.write_text("\n".join(lines) + "\n")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "malformed entry" in res.stderr


@pytest.mark.parametrize("scheme", ["", "lf", "raw crlf"])
def test_upgrade_refuses_missing_or_unknown_baseline_schemes(tmp_path, scheme):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    manifest = target / MANIFEST_REL
    manifest.write_text(manifest.read_text().replace(" crlf\t", f" {scheme}\t"))
    _commit_all(target, "invalid baseline scheme")
    before = _tree_snapshot(target)

    res = _upgrade(target, kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert "malformed entry" in res.stderr
    assert _tree_snapshot(target) == before


@pytest.mark.parametrize(
    "bad_path", ["path\textra", "path\rtrash", "path\n# hidden", "path\n"]
)
def test_upgrade_refuses_unrepresentable_manifest_paths(tmp_path, bad_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    entry_index = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    meta, _tab, _path = lines[entry_index].partition("\t")
    lines[entry_index] = f"{meta}\t{bad_path}"
    manifest.write_text("\n".join(lines) + "\n")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "malformed entry" in res.stderr


@pytest.mark.parametrize(
    "bad_path",
    [
        "../escape.md",
        "/etc/passwd",
        ".git/hooks/pre-commit",
        "docs/.GIT/config",
        "a//b.md",
        "a/./b.md",
        "docs/ai/install-manifest.txt",
        "docs/ai/install-manifest.txt.lock",
        "docs/pack.md.kit-new",
    ],
)
def test_upgrade_refuses_traversal_and_reserved_manifest_paths(tmp_path, bad_path):
    # A hand-edited (or hostile) manifest must not be able to point the upgrade
    # at .git/, outside the repo, at the manifest itself, or into the
    # installer's own lock/temp/sidecar namespaces.
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    entry_index = next(i for i, line in enumerate(lines) if not line.startswith("#"))
    meta, _tab, _path = lines[entry_index].partition("\t")
    lines[entry_index] = f"{meta}\t{bad_path}"
    manifest.write_text("\n".join(lines) + "\n")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "not an acceptable repo-relative path" in res.stderr


def test_upgrade_refuses_a_duplicate_manifest_path(tmp_path):
    target = _init_repo(tmp_path / "proj")
    _install(target)
    manifest = target / MANIFEST_REL
    lines = manifest.read_text().splitlines()
    entry = next(line for line in lines if not line.startswith("#"))
    manifest.write_text("\n".join([*lines, entry]) + "\n")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "twice" in res.stderr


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


@pytest.mark.parametrize(
    ("mode", "disk_name", "kit_path"),
    [
        ("install", "Docs", None),  # the manifest's own parent
        ("install", "Tools", "tools/readme.md"),  # every kit leaf there exists
        ("upgrade", "Tools", "tools/check.sh"),
    ],
)
def test_refuses_a_case_variant_destination_parent(tmp_path, mode, disk_name, kit_path):
    # On a case-insensitive filesystem the kit's docs/ resolves to an existing
    # Docs/, so Git tracks Docs/... while the manifest records docs/...; the
    # case-sensitive literal pathspecs then refuse every later --upgrade as
    # "not tracked", naming the wrong cause. A path skipped there must refuse
    # too: the next upgrade would offer it a sidecar and refuse only then.
    (tmp_path / "probe").mkdir()
    if not (tmp_path / "PROBE").exists():
        pytest.skip("needs a case-insensitive filesystem")
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    if mode == "install":
        target = _init_repo(tmp_path / "proj")
    else:
        target = _installed_target(tmp_path, kit)
    (target / disk_name).mkdir()
    (target / disk_name / "readme.md").write_text("mine\n")
    if kit_path:
        _evolve_kit(kit, {kit_path: "kit\n"})
    before = _tree_snapshot(target)

    if mode == "install":
        res = subprocess.run(
            ["bash", str(_kit_script(kit)), str(target)], capture_output=True, text=True
        )
    else:
        res = _upgrade(target, kit)

    assert res.returncode == 5, (res.stdout, res.stderr)
    assert f'"{disk_name.lower()}" exists on disk as "{disk_name}"' in res.stderr
    assert _tree_snapshot(target) == before
    assert sorted(p.name for p in (target / disk_name).iterdir()) == ["readme.md"]


@pytest.mark.parametrize("dry_run", [False, True])
def test_upgrade_diagnoses_a_case_variant_parent_in_an_old_install(tmp_path, dry_run):
    (tmp_path / "probe").mkdir()
    if not (tmp_path / "PROBE").exists():
        pytest.skip("needs a case-insensitive filesystem")
    kit = _make_kit(tmp_path / "kit", {"tools/readme.md": "v1\n"})
    script = _kit_script(kit)
    current_script = script.read_bytes()
    # This committed installer predates the parent spelling check. It writes
    # into Tools/ while recording tools/ in the manifest.
    script.write_text(_git(
        "show", "395b15d1b34af4df9075310f1e2189c1776aa424:tools/install-overlay.sh"
    ))
    target = _init_repo(tmp_path / "proj")
    (target / "Tools").mkdir()
    subprocess.run(
        ["bash", str(script), str(target)], capture_output=True, text=True, check=True
    )
    _commit_all(target, "old case-variant install")
    assert _git("ls-files", "--", "Tools/readme.md", cwd=target) == "Tools/readme.md"
    assert _read_manifest(target)["tools/readme.md"][0] == "managed"
    script.write_bytes(current_script)
    before = _tree_snapshot(target)

    res = _upgrade(target, kit, dry_run=dry_run)

    assert res.returncode == 5, (res.stdout, res.stderr)
    assert '"tools" exists on disk as "Tools"' in res.stderr
    assert "not tracked" not in res.stderr
    assert _tree_snapshot(target) == before
    assert not (target / (MANIFEST_REL + ".lock")).exists()


def test_install_reports_a_parent_that_is_not_a_directory(tmp_path):
    # mkdir -p used to die here under set -e: exit 1 and a raw "File exists".
    # A path under an adopter file is a collision like any other: skipped,
    # reported with its reason, and tombstoned so no upgrade ever claims it.
    kit = _make_kit(tmp_path / "kit", {".github/x.md": "kit\n", "docs/pack.md": "v1\n"})
    target = _init_repo(tmp_path / "proj")
    (target / ".github").write_text("MINE\n")

    res = subprocess.run(
        ["bash", str(_kit_script(kit)), str(target)], capture_output=True, text=True
    )

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert ".github/x.md (its parent .github is not a directory)" in res.stdout
    assert (target / ".github").read_text() == "MINE\n"
    assert (target / "docs" / "pack.md").read_text() == "v1\n"
    assert _read_manifest(target)[".github/x.md"][0] == "unmanaged"
    _commit_all(target, "install")
    assert _upgrade(target, kit).returncode == 0

    # The manifest's own parent cannot be skipped around: refuse before the lock.
    other = _init_repo(tmp_path / "other")
    (other / "docs").write_text("MINE\n")

    res = subprocess.run(
        ["bash", str(_kit_script(kit)), str(other)], capture_output=True, text=True
    )

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert "docs is not a directory" in res.stderr
    assert sorted(p.name for p in other.iterdir()) == [".git", "docs"]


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


# Synthetic paths, not .claude/: _make_kit commits with `git add -A`, which a
# maintainer's own global ignore would turn into a kit without the file.
def _ignore_globally(target, pattern):
    """Give the target its own excludes file, in place of the machine's global one."""
    excludes = target.parent / "global-ignore"
    excludes.write_text(f"{pattern}\n")
    subprocess.run(
        ["git", "config", "core.excludesFile", str(excludes)], cwd=target, check=True
    )
    return excludes


def _install_kit(kit, target):
    return subprocess.run(
        ["bash", str(_kit_script(kit)), str(target)],
        capture_output=True, text=True, check=True,
    )


def test_install_warns_about_a_path_git_would_skip(tmp_path):
    # `git add -A` drops it with no message and teammates never get it.
    kit = _make_kit(
        tmp_path / "kit", {".overlay/skill.md": "skill\n", "docs/pack.md": "pack\n"}
    )
    target = _init_repo(tmp_path / "proj")
    excludes = _ignore_globally(target, ".overlay/")

    res = _install_kit(kit, target)

    assert f".overlay/skill.md (ignored by {excludes}:1)" in res.stdout
    assert "git add -f" in res.stdout
    assert "docs/pack.md (ignored" not in res.stdout


def test_install_warns_when_git_would_skip_the_manifest(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "pack\n"})
    target = _init_repo(tmp_path / "proj")
    (target / ".gitignore").write_text("docs/ai/\n")

    res = _install_kit(kit, target)

    assert f"{MANIFEST_REL} (ignored by .gitignore:1)" in res.stdout


def test_install_does_not_warn_about_a_path_a_negation_keeps(tmp_path):
    # check-ignore -v also reports the `!` rule that un-ignores a path.
    kit = _make_kit(tmp_path / "kit", {".overlay/skill.md": "skill\n"})
    target = _init_repo(tmp_path / "proj")
    _ignore_globally(target, ".overlay/")
    (target / ".gitignore").write_text("!.overlay/\n")

    res = _install_kit(kit, target)

    assert "ignored by" not in res.stdout


def test_install_does_not_warn_when_nothing_is_ignored(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "pack\n"})
    target = _init_repo(tmp_path / "proj")
    _ignore_globally(target, "unrelated/")

    res = _install_kit(kit, target)

    assert "ignored by" not in res.stdout


def test_upgrade_refusal_names_the_ignore_rule_and_the_way_out(tmp_path):
    # "Commit or restore" cannot work on an ignored file; the trial got past it
    # only through Git's own hint.
    kit = _make_kit(tmp_path / "kit", {".overlay/skill.md": "skill\n"})
    target = _init_repo(tmp_path / "proj")
    excludes = _ignore_globally(target, ".overlay/")
    _install_kit(kit, target)
    _commit_all(target, "install")  # skips the ignored path, as an adopter's would

    res = _upgrade(target, kit=kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert (
        f".overlay/skill.md (ignored by {excludes}:1; add it with git add -f)"
        in res.stderr
    )

    subprocess.run(["git", "add", "-f", ".overlay/skill.md"], cwd=target, check=True)
    subprocess.run(["git", "commit", "-qm", "add"], cwd=target, check=True, env=GIT_ENV)
    assert _upgrade(target, kit=kit).returncode == 0


def test_upgrade_refusal_names_the_rule_ignoring_the_manifest(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "pack\n"})
    target = _init_repo(tmp_path / "proj")
    (target / ".gitignore").write_text("docs/ai/\n")
    _install_kit(kit, target)
    _commit_all(target, "install")

    res = _upgrade(target, kit=kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert (
        f"{MANIFEST_REL} (ignored by .gitignore:1; add it with git add -f)" in res.stderr
    )


@pytest.mark.parametrize("dry_run", [False, True])
def test_upgrade_flags_a_new_path_git_would_skip(tmp_path, dry_run):
    # Left alone, this path is the next upgrade's exit 6.
    kit = _make_kit(tmp_path / "kit", {".overlay/one.md": "one\n"})
    target = _init_repo(tmp_path / "proj")
    excludes = _ignore_globally(target, ".overlay/")
    _install_kit(kit, target)
    subprocess.run(["git", "add", "-f", ".overlay"], cwd=target, check=True)
    _commit_all(target, "install")
    _evolve_kit(kit, {".overlay/two.md": "two\n"})

    res = _upgrade(target, kit=kit, dry_run=dry_run)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)[".overlay/two.md"] == "ADDED"
    assert f"note: .overlay/two.md: ignored by {excludes}:1" in res.stdout
    assert "git add -f" in res.stdout


# ---------------------------------------------------------------------------
# Upgrade: the decision table
# ---------------------------------------------------------------------------


def test_upgrade_updates_an_untouched_file(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "UPDATED"
    assert (target / "docs" / "pack.md").read_text() == "v2\n"
    entry = _read_manifest(target)["docs/pack.md"]
    assert entry[0] == "managed"
    assert entry[3] == _git(
        "hash-object", "--no-filters", str(target / "docs" / "pack.md"), cwd=target
    ), "the baseline advances to the published bytes"


def test_upgrade_is_silent_about_unchanged_files(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    before = _read_manifest(target)

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res) == {}, "an unchanged tree produces no plan lines"
    assert _read_manifest(target) == before


def test_upgrade_removes_a_file_the_kit_dropped(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/dropme.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, remove=["docs/dropme.md"])

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/dropme.md"] == "REMOVED"
    assert not (target / "docs" / "dropme.md").exists()
    assert "docs/dropme.md" not in _read_manifest(target)


def test_upgrade_conflict_preserves_the_edit_and_offers_a_sidecar(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("ADOPTER EDIT\n")
    _commit_all(target, "edit")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert "exit 9: upgrade applied" in res.stderr, (
        "a wrapper sees only the status, so the run must say 9 is not a failure"
    )
    assert _plan(res)["docs/pack.md"] == "CONFLICT"
    assert (target / "docs" / "pack.md").read_text() == "ADOPTER EDIT\n"
    assert (target / "docs" / "pack.md.kit-new").read_text() == "v2\n"
    entry = _read_manifest(target)["docs/pack.md"]
    assert entry[0] == "managed"
    assert entry[3] == _git(
        "hash-object", "--no-filters", str(target / "docs" / "pack.md.kit-new"), cwd=target
    ), "a delivered offer is recorded, or every later run makes it again"


def test_upgrade_local_when_the_kit_offers_nothing_new(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("ADOPTER EDIT\n")
    _commit_all(target, "edit")

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "LOCAL"
    assert (target / "docs" / "pack.md").read_text() == "ADOPTER EDIT\n"
    assert not (target / "docs" / "pack.md.kit-new").exists(), (
        "no sidecar when the kit's version IS the baseline they diverged from"
    )


def test_upgrade_aligned_advances_the_baseline_after_a_merge(tmp_path):
    # The adopter merged a sidecar (or otherwise landed exactly the new kit
    # bytes). The pathname is already managed and current equals new, so
    # advancing the baseline is safe -- and unsticks the former false-conflict.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("v2\n")
    _commit_all(target, "merge ahead of the kit")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "ALIGNED"
    entry = _read_manifest(target)["docs/pack.md"]
    assert entry[0] == "managed"
    assert entry[3] == _git(
        "hash-object", "--no-filters", str(target / "docs" / "pack.md"), cwd=target
    )
    _commit_all(target, "record the upgraded baseline")
    second = _upgrade(target, kit)
    assert second.returncode == 0
    assert _plan(second) == {}, "after aligning, the next upgrade is silent"


# Git for Windows defaults to core.autocrlf=true, so one committed kit file is LF on
# macOS and Linux and CRLF on Windows. Neither form is an adopter edit.
@pytest.mark.parametrize("crlf", ["target", "toolkit", "both"])
def test_upgrade_updates_untouched_files_across_line_endings(tmp_path, crlf):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n", "docs/same.md": "same\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
    if crlf in ("toolkit", "both"):
        kit = _clone(kit, tmp_path / "kit-win", autocrlf=True)
        assert b"\r\n" in (kit / "starter" / "docs" / "pack.md").read_bytes(), "precondition"
    if crlf in ("target", "both"):
        target = _clone(target, tmp_path / "proj-win", autocrlf=True)
        assert b"\r\n" in (target / "docs" / "same.md").read_bytes(), "precondition"

    res = _upgrade(target, kit)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res) == {"docs/pack.md": "UPDATED"}
    assert (target / "docs" / "pack.md").read_text() == "v2\n"
    assert not (target / "docs" / "pack.md.kit-new").exists()
    entries = _read_manifest(target)
    assert entries["docs/pack.md"][3] == _blob_oid(b"v2\n"), (
        "the baseline must not depend on which platform ran the upgrade"
    )
    assert entries["docs/same.md"][3] == _blob_oid(b"same\n")


@pytest.mark.parametrize("install_crlf", [False, True], ids=["lf-install", "crlf-install"])
def test_dry_run_on_the_other_platform_is_silent_without_a_kit_change(tmp_path, install_crlf):
    # ALIGNED here would advance the baseline, flipping the manifest between LF and
    # CRLF hashes depending on who upgraded last.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    kit_win = _clone(kit, tmp_path / "kit-win", autocrlf=True)
    target = _init_repo(tmp_path / "proj")
    if install_crlf:
        subprocess.run(["git", "config", "core.autocrlf", "true"], cwd=target, check=True)
    subprocess.run(
        ["bash", str(_kit_script(kit_win if install_crlf else kit)), str(target)],
        capture_output=True, text=True, check=True,
    )
    _commit_all(target, "install")
    teammate = _clone(target, tmp_path / "teammate", autocrlf=not install_crlf)

    res = _upgrade(teammate, kit if install_crlf else kit_win, dry_run=True)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res) == {}


def test_an_edit_in_a_crlf_checkout_is_still_a_conflict(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _clone(_installed_target(tmp_path, kit), tmp_path / "proj-win", autocrlf=True)
    (target / "docs" / "pack.md").write_bytes(b"ADOPTER EDIT\r\n")
    _commit_all(target, "edit")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res) == {"docs/pack.md": "CONFLICT"}
    assert (target / "docs" / "pack.md").read_bytes() == b"ADOPTER EDIT\r\n"
    assert (target / "docs" / "pack.md.kit-new").read_text() == "v2\n"


@pytest.mark.parametrize(
    ("content", "baseline"),
    [
        (b"", b""),
        (b"v1", b"v1"),
        (b"v1\r", b"v1\r"),
        (b"v1\n", b"v1\n"),
        (b"v1\r\n", b"v1\n"),
        (b"v1\r\nlast\r", b"v1\nlast\r"),
        (b"v1\r\r\n", b"v1\r\n"),
        (b"\x00\xff\r\nlast\x00\r", b"\x00\xff\nlast\x00\r"),
    ],
)
def test_manifest_normalizes_only_cr_followed_by_lf(tmp_path, content, baseline):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "placeholder\n"})
    (kit / "starter" / "docs" / "pack.md").write_bytes(content)
    _commit_all(kit, "exact bytes")

    target = _installed_target(tmp_path, kit)

    assert (target / "docs" / "pack.md").read_bytes() == content
    assert _read_manifest(target)["docs/pack.md"][3] == _blob_oid(baseline)


@pytest.mark.parametrize("removed", [False, True], ids=["kit-updates", "kit-removes"])
def test_upgrade_preserves_a_bare_cr_edit_at_eof(tmp_path, removed):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_bytes(b"v1\r")
    _commit_all(target, "adopter adds a bare CR")
    if removed:
        _evolve_kit(kit, remove=["docs/pack.md"])
    else:
        _evolve_kit(kit, {"docs/pack.md": "v2"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res) == {"docs/pack.md": "ORPHANED" if removed else "CONFLICT"}
    assert (target / "docs" / "pack.md").read_bytes() == b"v1\r"
    if not removed:
        assert (target / "docs" / "pack.md.kit-new").read_bytes() == b"v2"


@pytest.mark.parametrize("legacy", [False, True], ids=["normalized", "legacy-raw"])
@pytest.mark.parametrize("removed", [False, True], ids=["kit-updates", "kit-removes"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "dry-run"])
def test_upgrade_preserves_bare_cr_edits_when_raw_and_normalized_oids_overlap(
    tmp_path, legacy, removed, dry_run,
):
    original, edited = (b"v1\r\n", b"v1\r\r\n") if legacy else (b"v1\r\r\n", b"v1\r\n")
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": original.decode()})
    target = _installed_target(tmp_path, kit)
    if legacy:
        _record_legacy_raw_manifest(target)
    (target / "docs" / "pack.md").write_bytes(edited)
    _commit_all(target, "adopter changes a bare CR")
    if removed:
        _evolve_kit(kit, remove=["docs/pack.md"])
    else:
        _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit, dry_run=dry_run)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res) == {"docs/pack.md": "ORPHANED" if removed else "CONFLICT"}
    assert (target / "docs" / "pack.md").read_bytes() == edited
    sidecar = target / "docs" / "pack.md.kit-new"
    if not removed and not dry_run:
        assert sidecar.read_bytes() == b"v2\n"
    else:
        assert not sidecar.exists()


def test_upgrade_migrates_a_raw_crlf_baseline_from_an_older_install(tmp_path):
    # Earlier installs from a CRLF toolkit checkout recorded raw CRLF hashes. A file
    # still holding exactly those bytes is untouched, so its entry is rewritten in the
    # line-ending-blind form instead of every later kit change arriving as a sidecar.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n", "docs/same.md": "same\n"})
    target = _clone(_installed_target(tmp_path, kit), tmp_path / "proj-win", autocrlf=True)
    _record_legacy_raw_manifest(target)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res) == {"docs/pack.md": "UPDATED"}
    assert _read_manifest(target)["docs/same.md"][3] == _blob_oid(b"same\n")
    assert all(entry[6] == "crlf" for entry in _read_manifest(target).values())


@pytest.mark.parametrize(
    ("original", "current", "new", "status"),
    [
        ("v1\r\n", "v1\r\n", "v2\n", "UPDATED"),
        ("v1\r\n", "MINE\r\n", "v1\r\n", "LOCAL"),
        ("v1\n", "v1\r\n", "v2\n", "UPDATED"),
        ("v1\n", "MINE\r\n", "v1\r\n", "LOCAL"),
    ],
    ids=["raw-current", "raw-source", "normalized-current", "normalized-source"],
)
def test_legacy_migration_preserves_cross_platform_classification(
    tmp_path, original, current, new, status,
):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": original})
    target = _installed_target(tmp_path, kit)
    _record_legacy_raw_manifest(target)
    (target / "docs" / "pack.md").write_bytes(current.encode())
    if current != original:
        _commit_all(target, "teammate checkout or edit")
    if new != original:
        _evolve_kit(kit, {"docs/pack.md": new})

    res = _upgrade(target, kit)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res) == {"docs/pack.md": status}
    assert (target / "docs" / "pack.md").read_bytes() == (new if status == "UPDATED" else current).encode()
    assert not (target / "docs" / "pack.md.kit-new").exists()
    assert _read_manifest(target)["docs/pack.md"][6] == "crlf"


def test_v3_round_trips_unproven_raw_baselines_beside_normalized_entries(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\r\n"})
    target = _installed_target(tmp_path, kit)
    _record_legacy_raw_manifest(target)
    old_oid = _read_manifest(target)["docs/pack.md"][3]
    _git("rm", "docs/pack.md", cwd=target)
    _commit_all(target, "adopter deletion")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    first = _upgrade(target, kit)

    assert first.returncode == 0, (first.stdout, first.stderr)
    entries = _read_manifest(target)
    assert entries["docs/pack.md"][3] == old_oid
    assert entries["docs/pack.md"][6] == "raw"
    assert entries["SETUP.md"][6] == "crlf"
    assert (target / MANIFEST_REL).read_text().startswith("# ai-toolkit overlay install manifest v3\n")
    _commit_all(target, "v3 mixed baselines")

    second = _upgrade(target, kit)

    assert second.returncode == 0, (second.stdout, second.stderr)
    assert _read_manifest(target) == entries
    assert not (target / "docs" / "pack.md").exists()


@pytest.mark.parametrize(
    ("rel", "status"),
    [("docs/pack.md", "CONFLICT"), ("docs/ai/PROJECT-CONTEXT.md", "TEMPLATE")],
)
def test_upgrade_offers_each_kit_version_once(tmp_path, rel, status):
    kit = _make_kit(tmp_path / "kit", {rel: "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / rel).write_text("ADOPTER EDIT\n")
    _commit_all(target, "edit")
    side = target / f"{rel}.kit-new"
    _evolve_kit(kit, {rel: "v2\n"})

    first = _upgrade(target, kit)

    assert first.returncode == 9, (first.stdout, first.stderr)
    assert _plan(first)[rel] == status
    side.unlink()
    _commit_all(target, "dismiss the offer")

    second = _upgrade(target, kit)

    assert second.returncode == 0, (second.stdout, second.stderr)
    assert _plan(second)[rel] == "LOCAL"
    assert not side.exists(), "a dismissed offer must not come back"

    _evolve_kit(kit, {rel: "v3\n"})
    third = _upgrade(target, kit)

    assert third.returncode == 9, (third.stdout, third.stderr)
    assert _plan(third)[rel] == status
    assert side.read_text() == "v3\n", "a newer kit version is a new offer"
    assert (target / rel).read_text() == "ADOPTER EDIT\n"


def test_upgrade_updates_a_file_merged_to_the_offered_version(tmp_path):
    # The recorded offer authorizes a later overwrite only for a file equal to
    # it, and such a file holds no adopter edit.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("ADOPTER EDIT\n")
    _commit_all(target, "edit")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
    assert _upgrade(target, kit).returncode == 9
    os.replace(target / "docs" / "pack.md.kit-new", target / "docs" / "pack.md")
    _commit_all(target, "take the kit's version")

    merged = _upgrade(target, kit)

    assert merged.returncode == 0, (merged.stdout, merged.stderr)
    assert _plan(merged) == {}

    _evolve_kit(kit, {"docs/pack.md": "v3\n"})
    res = _upgrade(target, kit)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res)["docs/pack.md"] == "UPDATED"
    assert (target / "docs" / "pack.md").read_text() == "v3\n"


@pytest.mark.parametrize("owner", ["managed", "unmanaged"])
def test_upgrade_exits_9_while_a_sidecar_sits_unmerged(tmp_path, owner):
    # The offer is recorded once, but exit 0 with a .kit-new on disk is the
    # green scripted upgrade that exit 9 exists to prevent.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _diverged_target(tmp_path, kit, owner)
    side = target / "docs" / "pack.md.kit-new"
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
    assert _upgrade(target, kit).returncode == 9
    subprocess.run(
        ["git", "commit", "-qm", "record the offer", MANIFEST_REL],
        cwd=target, check=True, env=GIT_ENV,
    )

    dry = _upgrade(target, kit, dry_run=True)
    res = _upgrade(target, kit)

    assert dry.returncode == 9, (dry.stdout, dry.stderr)
    assert res.returncode == 9, (res.stdout, res.stderr)
    assert "docs/pack.md.kit-new" in res.stdout
    assert side.read_text() == "v2\n"
    side.unlink()
    assert _upgrade(target, kit).returncode == 0


def test_upgrade_asks_for_a_commit_only_when_the_baseline_changed(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    changed = _upgrade(target, kit)

    assert "Rewrote the baseline" in changed.stdout
    _commit_all(target, "record the upgrade")

    unchanged = _upgrade(target, kit)

    assert unchanged.returncode == 0, (unchanged.stdout, unchanged.stderr)
    assert "Rewrote the baseline" not in unchanged.stdout
    assert _git("status", "--porcelain", cwd=target) == ""


def test_upgrade_orphaned_keeps_the_edit_and_flips_ownership(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    baseline = _read_manifest(target)["docs/pack.md"]
    (target / "docs" / "pack.md").write_text("ADOPTER EDIT\n")
    _commit_all(target, "edit")
    _evolve_kit(kit, remove=["docs/pack.md"])

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)["docs/pack.md"] == "ORPHANED"
    assert (target / "docs" / "pack.md").read_text() == "ADOPTER EDIT\n"
    entry = _read_manifest(target)["docs/pack.md"]
    assert entry[0] == "unmanaged"
    assert entry[3] == baseline[3], (
        "the tombstone carries the prior managed tuple as the last offer"
    )


def test_upgrade_never_resurrects_a_deleted_managed_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    subprocess.run(["git", "rm", "-q", "docs/pack.md"], cwd=target, check=True)
    _commit_all(target, "deliberate deletion")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "DELETED"
    assert not (target / "docs" / "pack.md").exists()
    assert _read_manifest(target)["docs/pack.md"][0] == "managed", (
        "while the kit ships the path, the baseline is kept for a manual restore"
    )


def test_upgrade_tombstones_a_deletion_once_the_kit_drops_the_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    subprocess.run(["git", "rm", "-q", "docs/pack.md"], cwd=target, check=True)
    _commit_all(target, "deliberate deletion")
    _evolve_kit(kit, remove=["docs/pack.md"])

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "DELETED"
    entry = _read_manifest(target)["docs/pack.md"]
    assert entry[0] == "unmanaged", "the pathname decision outlives the kit path"
    _commit_all(target, "record upgrade")
    _evolve_kit(kit, {"docs/pack.md": "reintroduced\n"})
    second = _upgrade(target, kit)
    assert second.returncode == 0, second.stderr
    assert not (target / "docs" / "pack.md").exists(), (
        "a reintroduced kit path must not silently claim a tombstoned pathname"
    )
    assert _read_manifest(target)["docs/pack.md"][0] == "unmanaged"


def test_upgrade_adds_a_new_kit_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/new/deep.md": "brand new\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/new/deep.md"] == "ADDED"
    assert (target / "docs" / "new" / "deep.md").read_text() == "brand new\n"
    assert _read_manifest(target)["docs/new/deep.md"][0] == "managed"
    assert "docs/new/deep.md" in res.stdout.split("Added files")[1], (
        "added files are named in the summary; git status may not show them"
    )


def test_upgrade_collision_on_a_new_kit_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "mine.md").write_text("MINE\n")
    _commit_all(target, "adopter file")
    _evolve_kit(kit, {"docs/mine.md": "kit version\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)["docs/mine.md"] == "COLLISION"
    assert (target / "docs" / "mine.md").read_text() == "MINE\n"
    assert (target / "docs" / "mine.md.kit-new").read_text() == "kit version\n"
    entry = _read_manifest(target)["docs/mine.md"]
    assert entry[0] == "unmanaged", "a collision never becomes managed"


def test_upgrade_collision_without_a_sidecar_when_content_matches(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "mine.md").write_text("same bytes\n")
    _commit_all(target, "adopter file")
    _evolve_kit(kit, {"docs/mine.md": "same bytes\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)["docs/mine.md"] == "COLLISION"
    assert not (target / "docs" / "mine.md.kit-new").exists(), (
        "a sidecar identical to the adopter's file explains nothing"
    )
    assert _read_manifest(target)["docs/mine.md"][0] == "unmanaged", (
        "equal bytes never auto-convert adopter ownership into kit ownership"
    )


def test_upgrade_installs_a_file_to_directory_restructure_on_the_next_run(tmp_path):
    # The kit turns the file docs/guide into a directory. The same run REMOVES
    # the old file, so a tombstone for the structural collision would block
    # the new path for good once its parent is gone.
    kit = _make_kit(tmp_path / "kit", {"docs/guide": "v1 file\n"})
    target = _installed_target(tmp_path, kit)
    subprocess.run(["git", "rm", "-q", "starter/docs/guide"], cwd=kit, check=True)
    _evolve_kit(kit, {"docs/guide/index.md": "now a directory\n"})

    preview = _upgrade(target, kit, dry_run=True)
    first = _upgrade(target, kit)

    assert "docs/guide is removed in this run; rerun --upgrade" in preview.stdout, (
        "a dry run shows plan notes too"
    )
    assert first.returncode == 9, (first.stdout, first.stderr)
    assert _plan(first) == {"docs/guide": "REMOVED", "docs/guide/index.md": "COLLISION"}
    assert "docs/guide/index.md" not in _read_manifest(target)
    _commit_all(target, "record upgrade")
    second = _upgrade(target, kit)
    assert second.returncode == 0, (second.stdout, second.stderr)
    assert _plan(second) == {"docs/guide/index.md": "ADDED"}
    assert (target / "docs" / "guide" / "index.md").read_text() == "now a directory\n"


def test_upgrade_tombstones_a_new_kit_path_under_an_adopter_file(tmp_path):
    # The blocking parent is the adopter's own file and stays: that is a
    # standing pathname decision, reported once rather than on every run.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "guide").write_text("MINE\n")
    _commit_all(target, "adopter file")
    _evolve_kit(kit, {"docs/guide/index.md": "kit\n"})
    first = _upgrade(target, kit)
    assert first.returncode == 9, (first.stdout, first.stderr)
    assert _plan(first) == {"docs/guide/index.md": "COLLISION"}
    assert _read_manifest(target)["docs/guide/index.md"][0] == "unmanaged"
    _commit_all(target, "record upgrade")

    second = _upgrade(target, kit)

    assert second.returncode == 0, (second.stdout, second.stderr)
    assert _plan(second) == {}
    assert (target / "docs" / "guide").read_text() == "MINE\n"


def test_upgrade_never_touches_an_unmanaged_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "kit v1\n"})
    target = _installed_target(
        tmp_path, kit, pre={"docs/pack.md": "MINE FIRST\n"}
    )
    assert _read_manifest(target)["docs/pack.md"][0] == "unmanaged"
    _evolve_kit(kit, {"docs/pack.md": "kit v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)["docs/pack.md"] == "COLLISION"
    assert (target / "docs" / "pack.md").read_text() == "MINE FIRST\n"
    assert (target / "docs" / "pack.md.kit-new").read_text() == "kit v2\n"
    (target / "docs" / "pack.md.kit-new").unlink()
    subprocess.run(["git", "rm", "-q", "docs/pack.md"], cwd=target, check=True)
    _commit_all(target, "adopter deletes their own file")
    _evolve_kit(kit, {"docs/pack.md": "kit v3\n"})
    second = _upgrade(target, kit)
    assert second.returncode == 0, second.stderr
    assert _plan(second)["docs/pack.md"] == "DELETED"
    assert not (target / "docs" / "pack.md").exists(), (
        "an unmanaged entry can never authorize a write"
    )
    assert _read_manifest(target)["docs/pack.md"][0] == "unmanaged"


def test_upgrade_offers_an_unmanaged_collision_only_once(tmp_path):
    # The unmanaged tuple is the kit version last offered. Keeping the older
    # one would re-offer the same sidecar, and exit 9, on every later run.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "kit v1\n"})
    target = _installed_target(tmp_path, kit, pre={"docs/pack.md": "MINE\n"})
    _evolve_kit(kit, {"docs/pack.md": "kit v2\n"})
    first = _upgrade(target, kit)
    assert first.returncode == 9, (first.stdout, first.stderr)
    (target / "docs" / "pack.md.kit-new").unlink()
    _commit_all(target, "reviewed the offer")

    second = _upgrade(target, kit)

    assert second.returncode == 0, (second.stdout, second.stderr)
    assert _plan(second) == {}
    assert not (target / "docs" / "pack.md.kit-new").exists(), (
        "a sidecar the adopter already dismissed must not come back"
    )


def test_upgrade_applies_a_mode_only_kit_change(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"hook.sh": ("#!/bin/sh\nexit 0\n", False)})
    target = _installed_target(tmp_path, kit)
    assert not os.access(target / "hook.sh", os.X_OK)
    _evolve_kit(kit, {"hook.sh": ("#!/bin/sh\nexit 0\n", True)})

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["hook.sh"] == "UPDATED"
    assert os.access(target / "hook.sh", os.X_OK)
    assert _read_manifest(target)["hook.sh"][1] == "100755"


def test_upgrade_treats_a_mode_only_adopter_change_as_an_edit(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").chmod(0o755)
    _commit_all(target, "chmod")

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "LOCAL"
    assert os.access(target / "docs" / "pack.md", os.X_OK), "their chmod stands"


# ---------------------------------------------------------------------------
# Upgrade: templates and generated files
# ---------------------------------------------------------------------------


def test_upgrade_reports_template_divergence_as_template_not_conflict(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/ai/PROJECT-CONTEXT.md": "template v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text("my filled contract\n")
    _commit_all(target, "fill in the contract")
    _evolve_kit(kit, {"docs/ai/PROJECT-CONTEXT.md": "template v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)["docs/ai/PROJECT-CONTEXT.md"] == "TEMPLATE"
    assert (target / "docs" / "ai" / "PROJECT-CONTEXT.md").read_text() == "my filled contract\n"
    assert (target / "docs" / "ai" / "PROJECT-CONTEXT.md.kit-new").read_text() == "template v2\n"
    assert f"rerun {_generator(kit)} from the project root after you merge" in res.stdout


def test_upgrade_notes_adapter_regeneration_on_a_direct_context_update(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/ai/PROJECT-CONTEXT.md": "template v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/ai/PROJECT-CONTEXT.md": "template v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/ai/PROJECT-CONTEXT.md"] == "UPDATED"
    assert f"rerun {_generator(kit)} from the project root now" in res.stdout


def test_upgrade_reports_a_generated_copilot_file_once_without_a_sidecar(tmp_path):
    kit = _make_kit(tmp_path / "kit", {".github/copilot-instructions.md": "kit v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / ".github" / "copilot-instructions.md").write_bytes(_copilot_file(LEGACY_MARKER))
    _commit_all(target, "generated adapter")
    _evolve_kit(kit, {".github/copilot-instructions.md": "kit v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)[".github/copilot-instructions.md"] == "TEMPLATE"
    assert not (target / ".github" / "copilot-instructions.md.kit-new").exists(), (
        "the correct refresh is rerunning the generator, not merging a sidecar"
    )
    assert f"rerun {_generator(kit)} from the project root instead of merging" in res.stdout
    _commit_all(target, "record the report")

    second = _upgrade(target, kit)

    assert second.returncode == 0, (second.stdout, second.stderr)
    assert _plan(second)[".github/copilot-instructions.md"] == "LOCAL"
    assert _generator(kit) not in second.stdout, (
        "the generator's output never equals the template, so repeating this is permanent"
    )


# ---------------------------------------------------------------------------
# Upgrade: cleanliness preflight
# ---------------------------------------------------------------------------


def test_upgrade_refuses_a_dirty_managed_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("uncommitted edit\n")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert "docs/pack.md" in res.stderr
    assert (target / "docs" / "pack.md").read_text() == "uncommitted edit\n"


def test_upgrade_refuses_a_staged_managed_change(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("staged edit\n")
    subprocess.run(["git", "add", "docs/pack.md"], cwd=target, check=True)

    res = _upgrade(target, kit)

    assert res.returncode == 6
    assert "docs/pack.md" in res.stderr


def test_upgrade_refuses_an_uncommitted_managed_deletion(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").unlink()

    res = _upgrade(target, kit)

    assert res.returncode == 6
    assert "docs/pack.md" in res.stderr


def test_upgrade_refuses_a_present_but_untracked_managed_path(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    subprocess.run(
        ["git", "rm", "-q", "--cached", "docs/pack.md"], cwd=target, check=True
    )
    # Commit the staged removal directly; add -A would just re-track the file.
    subprocess.run(
        ["git", "commit", "-qm", "untrack"], cwd=target, check=True, env=GIT_ENV
    )

    res = _upgrade(target, kit)

    assert res.returncode == 6
    assert "docs/pack.md" in res.stderr


def test_upgrade_refuses_an_uncommitted_manifest(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _init_repo(tmp_path / "proj")
    subprocess.run(
        ["bash", str(_kit_script(kit)), str(target)],
        capture_output=True, text=True, check=True,
    )

    res = _upgrade(target, kit)

    assert res.returncode == 6
    assert MANIFEST_REL in res.stderr
    assert "commit" in res.stderr


def test_upgrade_ignores_unrelated_and_unmanaged_dirty_files(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "kit v1\n"})
    target = _installed_target(
        tmp_path, kit, pre={"docs/pack.md": "MINE\n"}
    )
    (target / "wip.txt").write_text("work in progress\n")
    (target / "docs" / "pack.md").write_text("MINE, edited uncommitted\n")

    res = _upgrade(target, kit)

    assert res.returncode == 0, (res.stdout, res.stderr)


# ---------------------------------------------------------------------------
# Upgrade: manifest eligibility
# ---------------------------------------------------------------------------


def test_upgrade_refuses_a_missing_manifest(tmp_path):
    target = _init_repo(tmp_path / "proj")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "not found" in res.stderr
    assert "manual" in res.stderr, "archive installs are named as the manual path"


def test_upgrade_refuses_a_v1_manifest(tmp_path):
    target = _init_repo(tmp_path / "proj")
    (target / "docs" / "ai").mkdir(parents=True)
    (target / MANIFEST_REL).write_text(
        "# ai-toolkit overlay install manifest v1\n"
    )

    res = _upgrade(target)

    assert res.returncode == 6
    assert "v1" in res.stderr


def test_upgrade_refuses_a_foreign_manifest(tmp_path):
    target = _init_repo(tmp_path / "proj")
    (target / "docs" / "ai").mkdir(parents=True)
    (target / MANIFEST_REL).write_text("MINE\n")

    res = _upgrade(target)

    assert res.returncode == 6
    assert "not written by this installer" in res.stderr


# ---------------------------------------------------------------------------
# Upgrade: CLI grammar and dry-run
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--upgrade"],
        ["--dry-run", "--upgrade", "TARGET"],
        ["--dry-run", "TARGET"],
        ["--bogus", "TARGET"],
        ["--upgrade", "--bogus", "TARGET"],
        ["--upgrade", "TARGET", "extra"],
        ["--upgrade", "--dry-run", "TARGET", "extra"],
    ],
)
def test_cli_rejects_malformed_invocations(tmp_path, args):
    target = _init_repo(tmp_path / "proj")
    argv = [str(target) if a == "TARGET" else a for a in args]

    res = subprocess.run(
        ["bash", str(SCRIPT), *argv], capture_output=True, text=True
    )

    assert res.returncode == 2
    assert "usage:" in res.stderr


def _tree_snapshot(root):
    snapshot = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if rel.parts and rel.parts[0] == ".git":
            continue
        if path.is_file():
            snapshot[str(rel)] = (path.read_bytes(), os.access(path, os.X_OK))
    return snapshot


def test_dry_run_plans_everything_and_changes_nothing(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n", "docs/gone.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "mine.md").write_text("MINE\n")
    _commit_all(target, "adopter file")
    _evolve_kit(
        kit,
        {"docs/pack.md": "v2\n", "docs/new.md": "new\n", "docs/mine.md": "kit\n"},
        remove=["docs/gone.md"],
    )
    before = _tree_snapshot(target)

    res = _upgrade(target, kit, dry_run=True)

    assert res.returncode == 9, (res.stdout, res.stderr)
    plan = _plan(res)
    assert plan["docs/pack.md"] == "UPDATED"
    assert plan["docs/new.md"] == "ADDED"
    assert plan["docs/gone.md"] == "REMOVED"
    assert plan["docs/mine.md"] == "COLLISION"
    assert "Dry run: no changes made." in res.stdout
    assert "exit 9:" in res.stderr
    assert _tree_snapshot(target) == before
    assert not list(target.rglob("*.kit-new"))
    assert not list(target.rglob("*.lock"))


def test_dry_run_exits_zero_when_no_human_action_is_needed(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit, dry_run=True)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res)["docs/pack.md"] == "UPDATED"
    assert (target / "docs" / "pack.md").read_text() == "v1\n"


def test_plan_output_is_path_sorted_tsv(tmp_path):
    kit = _make_kit(
        tmp_path / "kit",
        {"docs/b.md": "v1\n", "docs/a.md": "v1\n", "zz.md": "v1\n"},
    )
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/b.md": "v2\n", "docs/a.md": "v2\n", "zz.md": "v2\n"})

    res = _upgrade(target, kit)

    paths = [line.split("\t", 1)[1] for line in res.stdout.splitlines() if "\t" in line]
    assert paths == sorted(paths)
    assert len(paths) == 3


# ---------------------------------------------------------------------------
# Upgrade: sidecar occupancy
# ---------------------------------------------------------------------------


def test_an_occupied_sidecar_path_is_reported_not_overwritten(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("ADOPTER EDIT\n")
    occupied = target / "docs" / "pack.md.kit-new"
    occupied.write_text("ALSO MINE\n")
    _commit_all(target, "edit plus occupied sidecar path")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert occupied.read_text() == "ALSO MINE\n", (
        "a sidecar must never displace a second adopter path to explain the first"
    )
    assert "NOT written" in res.stdout


# ---------------------------------------------------------------------------
# Upgrade: races and fault injection
# ---------------------------------------------------------------------------


def test_upgrade_preserves_a_destination_that_changes_after_planning(tmp_path):
    # The claim-and-revalidate protocol: a leaf that changed between planning
    # and publication is restored (or preserved at a reported recovery path),
    # never replaced.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
    before = _tree_snapshot(target)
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
        f'   [[ "$last" == "$RACE_DEST".* ]] && [[ "$last" != *".claim."* ]]; then\n'
        f'  printf "RACED EDIT\\n" > "$RACE_DEST"\n'
        f'fi\n'
        f'exit "$status"\n'
    )
    git_wrapper.chmod(0o755)
    dest = target / "docs" / "pack.md"
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_DEST": str(dest),
    }

    res = _upgrade(target, kit, env=env)

    assert res.returncode == 8, (res.stdout, res.stderr)
    assert "changed during upgrade" in res.stderr
    assert dest.read_text() == "RACED EDIT\n", "the raced edit survives"
    v2_oid = _git(
        "hash-object", "--no-filters",
        str(kit / "starter" / "docs" / "pack.md"), cwd=kit,
    )
    assert _read_manifest(target)["docs/pack.md"][3] != v2_oid, (
        "an aborted upgrade must leave the old baseline, not the new one"
    )
    after = _tree_snapshot(target)
    after.pop("docs/pack.md")  # the deliberately raced edit
    before.pop("docs/pack.md")
    assert after == before, "an abort must leave no staged temp files behind"


@pytest.mark.parametrize("local", [False, True])
def test_upgrade_rolls_everything_back_when_manifest_publication_fails(tmp_path, local):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n", "docs/gone.md": "v1\n"})
    target = _local_target(tmp_path, kit) if local else _installed_target(tmp_path, kit)
    (target / "docs" / "edited.md").write_text("MINE\n")
    _commit_all(target, "adopter file")
    _evolve_kit(
        kit,
        {"docs/pack.md": "v2\n", "docs/new.md": "new\n", "docs/edited.md": "kit\n"},
        remove=["docs/gone.md"],
    )
    manifest = target / MANIFEST_REL
    manifest_before = manifest.read_bytes()
    before = _tree_snapshot(target)
    real_link = shutil.which("link")
    assert real_link
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    flag = tmp_path / "fired.flag"
    link_wrapper = wrapper_dir / "link"
    link_wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'if [[ "${{!#}}" == "$RACE_MANIFEST" && ! -e "{flag}" ]]; then\n'
        f'  touch "{flag}"\n'
        f'  exit 42\n'
        f'fi\n'
        f'exec "{real_link}" "$@"\n'
    )
    link_wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_MANIFEST": str(manifest),
    }

    res = _upgrade(target, kit, env=env)

    assert res.returncode != 0, (res.stdout, res.stderr)
    assert flag.exists(), "precondition: the fault must actually fire"
    assert manifest.read_bytes() == manifest_before, "the old baseline survives"
    assert (target / "docs" / "pack.md").read_text() == "v1\n", "update rolled back"
    assert (target / "docs" / "gone.md").read_text() == "v1\n", "removal rolled back"
    assert not (target / "docs" / "new.md").exists(), "addition rolled back"
    assert not (target / "docs" / "edited.md.kit-new").exists(), "sidecar rolled back"
    assert (target / "docs" / "edited.md").read_text() == "MINE\n"
    assert _tree_snapshot(target) == before, (
        "a failed upgrade must be a byte-for-byte no-op, temp files included"
    )
    if local:
        assert _status(target) == "", "restored local files must remain private"


def test_upgrade_exits_9_when_a_claim_changes_after_verification(tmp_path):
    # A claim rewritten through an already-open descriptor after verification is
    # adopter data: it is preserved at its recovery path, and a file left for a
    # person to inspect is follow-up work, not a clean exit.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
    real_git = shutil.which("git")
    assert real_git
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    git_wrapper = wrapper_dir / "git"
    # The manifest claim is hashed after every file claim is verified and
    # before claims are released: the window this fault targets.
    git_wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'"{real_git}" "$@"\n'
        f'status=$?\n'
        f'if [[ "$*" == *"hash-object --no-filters"* ]] &&\n'
        f'   [[ "${{!#}}" == *"/install-manifest.txt.previous."* ]]; then\n'
        f'  for claim in "$RACE_DIR"/pack.md.claim.*; do\n'
        f'    printf "LATE WRITE\\n" > "$claim"\n'
        f'  done\n'
        f'fi\n'
        f'exit "$status"\n'
    )
    git_wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_DIR": str(target / "docs"),
    }

    res = _upgrade(target, kit, env=env)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert "Recovery paths preserved" in res.stdout
    assert (target / "docs" / "pack.md").read_text() == "v2\n"
    claims = list((target / "docs").glob("pack.md.claim.*"))
    assert [c.read_text() for c in claims] == ["LATE WRITE\n"], "the late write survives"


def test_an_interrupt_while_verifying_a_claim_still_rolls_back(tmp_path):
    # SIGINT lands while a claimed file is being hashed. The EXIT trap can only
    # put back claims it knows about, so the claim must be registered first.
    kit = _make_kit(tmp_path / "kit", {"docs/a.md": "a1\n", "docs/b.md": "b1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/a.md": "a2\n", "docs/b.md": "b2\n"})
    before = _tree_snapshot(target)
    real_git = shutil.which("git")
    assert real_git
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    git_wrapper = wrapper_dir / "git"
    git_wrapper.write_text(
        f'#!/usr/bin/env bash\n'
        f'"{real_git}" "$@"\n'
        f'status=$?\n'
        f'if [[ "$*" == *"hash-object"* && "${{!#}}" == *"b.md.claim."* ]]; then\n'
        f'  kill -INT -- "-$(ps -o pgid= $$ | tr -d " ")"\n'
        f'fi\n'
        f'exit "$status"\n'
    )
    git_wrapper.chmod(0o755)
    env = {**os.environ, "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}"}

    # A new session makes the installer its own process group, so the
    # group-wide SIGINT (what Ctrl-C sends) cannot reach pytest.
    res = subprocess.run(
        ["bash", str(_kit_script(kit)), "--upgrade", str(target)],
        capture_output=True, text=True, env=env, start_new_session=True,
    )

    assert res.returncode != 0, (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before, "an interrupted upgrade must be a no-op"
    assert not (target / (MANIFEST_REL + ".lock")).exists()


def test_dry_run_leaves_the_toolkit_index_alone(tmp_path):
    # git status refreshes a stale index by default: a write outside the
    # target that a dry run promises not to make.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    source = kit / "starter" / "docs" / "pack.md"
    stat = source.stat()
    os.utime(source, (stat.st_atime + 100, stat.st_mtime + 100))  # stale the index
    index = kit / ".git" / "index"
    before = index.read_bytes()

    res = _upgrade(target, kit, dry_run=True)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert index.read_bytes() == before


def test_upgrade_holds_the_manifest_lock_against_a_second_run(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    lock = target / (MANIFEST_REL + ".lock")
    lock.mkdir()

    res = _upgrade(target, kit)

    assert res.returncode == 6
    assert ".lock" in res.stderr
    assert lock.is_dir(), "the foreign lock is left alone"


# ---------------------------------------------------------------------------
# Upgrade: source-side semantics
# ---------------------------------------------------------------------------


def test_upgrade_publishes_dirty_source_bytes_and_says_so(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (kit / "starter" / "docs" / "pack.md").write_text("dirty v2\n")

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert (target / "docs" / "pack.md").read_text() == "dirty v2\n"
    assert "working-tree bytes" in res.stdout
    assert _read_manifest(target)["docs/pack.md"][3] == _git(
        "hash-object", "--no-filters", str(target / "docs" / "pack.md"), cwd=target
    ), "the baseline records the landed dirty bytes, not the committed ones"


def test_upgrade_treats_a_staged_source_deletion_as_removed(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    subprocess.run(
        ["git", "rm", "-q", "starter/docs/pack.md"], cwd=kit, check=True
    )

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert _plan(res)["docs/pack.md"] == "REMOVED"
    assert not (target / "docs" / "pack.md").exists()


def test_upgrade_ignores_untracked_source_files(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (kit / "starter" / "docs" / "untracked.md").write_text("never shipped\n")

    res = _upgrade(target, kit)

    assert res.returncode == 0, res.stderr
    assert "docs/untracked.md" not in _plan(res)
    assert not (target / "docs" / "untracked.md").exists()


def test_upgrade_refuses_a_missing_indexed_source_file(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (kit / "starter" / "docs" / "pack.md").unlink()

    res = _upgrade(target, kit)

    assert res.returncode == 7
    assert "not a regular file" in res.stderr


def _current_marker(tmp_path):
    project = tmp_path / "marker-probe"
    (project / "docs" / "ai").mkdir(parents=True)
    (project / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text("# context\n")
    subprocess.run(["bash", str(GENERATOR)], cwd=project, capture_output=True, check=True)
    lines = (project / "CLAUDE.md").read_text().splitlines()
    return next(line for line in lines if line.startswith("<!-- AUTO-GENERATED"))


@pytest.mark.parametrize(
    ("shape", "generated"),
    [
        ("current", True),
        ("current, CRLF checkout", True),
        ("written by v0.2.0 or earlier", True),
        ("marker quoted inside a line", False),
    ],
)
def test_installer_marker_matches_the_generator(tmp_path, shape, generated):
    # For a generated copilot-instructions.md the installer offers no sidecar and
    # says to rerun the generator, so the generator must accept every file the
    # installer calls generated, and refuse every file it offers a sidecar for.
    # Otherwise the upgrade sends someone to a generator that refuses the file.
    marker = LEGACY_MARKER if shape.startswith("written by") else _current_marker(tmp_path)
    content = _copilot_file(
        marker, eol="\r\n" if "CRLF" in shape else "\n", quoted=shape.startswith("marker quoted")
    )

    project = tmp_path / "generator-run"
    (project / "docs" / "ai").mkdir(parents=True)
    (project / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text("# context\n")
    (project / ".github").mkdir()
    (project / ".github" / "copilot-instructions.md").write_bytes(content)
    gen = subprocess.run(["bash", str(GENERATOR)], cwd=project, capture_output=True, text=True)

    kit = _make_kit(tmp_path / "kit", {".github/copilot-instructions.md": "kit v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / ".github" / "copilot-instructions.md").write_bytes(content)
    _commit_all(target, "adapter")
    _evolve_kit(kit, {".github/copilot-instructions.md": "kit v2\n"})
    res = _upgrade(target, kit)
    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)[".github/copilot-instructions.md"] == "TEMPLATE"
    installer_says_generated = not (target / ".github" / "copilot-instructions.md.kit-new").exists()

    assert (gen.returncode == 0) == generated, gen.stderr
    assert installer_says_generated == generated, res.stdout


def test_starter_paths_never_differ_only_by_case():
    # On a case-insensitive filesystem (the macOS and Windows defaults) a kit
    # path renamed by case only resolves to the old installed file, so
    # --upgrade REMOVES that file and tombstones the new name: the content is
    # lost for good. A manifest can hold any path the kit ever shipped, so the
    # whole history counts, not just the current tree.
    log = subprocess.run(
        ["git", "log", "--no-renames", "--format=", "--name-only", "--", "starter/"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout
    paths = {p[len("starter/"):] for p in log.splitlines() if p} | _tracked_starter_paths()
    folded = {}
    for path in paths:
        folded.setdefault(path.lower(), set()).add(path)

    twins = sorted(sorted(names) for names in folded.values() if len(names) > 1)

    assert not twins, f"starter/ paths differ only by case; rename via a new name: {twins}"


def test_upgrade_works_with_zero_managed_entries(tmp_path):
    # Every kit path collided at install, so the manifest holds only unmanaged
    # tombstones. The managed-path loops and status pathspecs must all cope
    # with the empty case.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "kit v1\n"})
    target = _installed_target(
        tmp_path, kit,
        pre={"SETUP.md": "MINE\n", "docs/pack.md": "MINE\n"},
    )
    entries = _read_manifest(target)
    assert all(entry[0] == "unmanaged" for entry in entries.values())

    res = _upgrade(target, kit)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert _plan(res) == {}
    assert (target / "SETUP.md").read_text() == "MINE\n"
    assert (target / "docs" / "pack.md").read_text() == "MINE\n"


@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize("mode", ["install", "upgrade", "dry-run"])
def test_failed_source_enumeration_never_authorizes_removal(tmp_path, partial, mode):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = (
        _init_repo(tmp_path / "proj")
        if mode == "install"
        else _installed_target(tmp_path, kit)
    )
    before = _tree_snapshot(target)
    real_git = shutil.which("git")
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "git"
    wrapper.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "$*" == *"ls-files -z"* ]]; then\n'
        + (f'  "{real_git}" "$@"\n' if partial else "")
        + '  exit 42\n'
        'fi\n'
        f'exec "{real_git}" "$@"\n'
    )
    wrapper.chmod(0o755)
    env = {**os.environ, "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}"}

    if mode == "install":
        res = subprocess.run(
            ["bash", str(_kit_script(kit)), str(target)],
            capture_output=True, text=True, env=env,
        )
    else:
        res = _upgrade(target, kit, dry_run=mode == "dry-run", env=env)

    assert res.returncode == 7, (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before


@pytest.mark.parametrize("kind", ["directory", "symlink-directory"])
@pytest.mark.parametrize("phase", ["install", "add", "replace", "sidecar", "manifest"])
def test_publication_never_links_inside_a_racing_directory(tmp_path, kind, phase):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    if phase == "install":
        target = _init_repo(tmp_path / "proj")
    else:
        pre = {"docs/pack.md": "MINE\n"} if phase == "sidecar" else None
        target = _installed_target(tmp_path, kit, pre=pre)
        files = {"docs/new.md": "new\n"} if phase == "add" else {"docs/pack.md": "v2\n"}
        _evolve_kit(kit, files)
    rel = {
        "install": "docs/pack.md",
        "add": "docs/new.md",
        "replace": "docs/pack.md",
        "sidecar": "docs/pack.md.kit-new",
        "manifest": MANIFEST_REL,
    }[phase]
    dest = target / rel
    old_manifest = (target / MANIFEST_REL).read_bytes() if phase != "install" else None
    outside = tmp_path / "outside"
    outside.mkdir()
    flag = tmp_path / "fired"
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    real_ln = shutil.which("ln")
    for command in ("ln", "link"):
        real_command = shutil.which(command)
        assert real_command
        wrapper = wrapper_dir / command
        race = (
            '  mkdir "$RACE_DEST"\n'
            if kind == "directory"
            else f'  "{real_ln}" -s "$RACE_OUTSIDE" "$RACE_DEST"\n'
        )
        wrapper.write_text(
            '#!/usr/bin/env bash\n'
            'if [[ "${!#}" == "$RACE_DEST" && ! -e "$RACE_FLAG" ]]; then\n'
            '  touch "$RACE_FLAG"\n'
            + race
            + 'fi\n'
            f'exec "{real_command}" "$@"\n'
        )
        wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "RACE_DEST": str(dest),
        "RACE_OUTSIDE": str(outside),
        "RACE_FLAG": str(flag),
    }

    if phase == "install":
        res = subprocess.run(
            ["bash", str(_kit_script(kit)), str(target)],
            capture_output=True, text=True, env=env,
        )
    else:
        res = _upgrade(target, kit, env=env)

    assert flag.exists(), "the destination race must fire"
    assert not list(dest.iterdir()), "no staged inode may land inside the raced directory"
    assert not list(outside.iterdir())
    assert res.returncode == {"install": 0, "sidecar": 9, "manifest": 6}.get(phase, 8)
    if phase == "manifest":
        claims = list((target / "docs" / "ai").glob("install-manifest.txt.previous.*"))
        assert [claim.read_bytes() for claim in claims] == [old_manifest]
        assert (target / "docs" / "pack.md").read_text() == "v1\n"
    elif phase == "replace":
        claims = list((target / "docs").glob("pack.md.claim.*"))
        assert [claim.read_text() for claim in claims] == ["v1\n"]
        assert (target / MANIFEST_REL).read_bytes() == old_manifest
    elif phase == "install":
        assert _read_manifest(target)["docs/pack.md"][0] == "unmanaged"
    elif phase == "sidecar":
        assert (target / "docs" / "pack.md").read_text() == "MINE\n"


@pytest.mark.parametrize("where", ["path", "header"])
def test_embedded_nul_manifest_is_refused_before_any_action(tmp_path, where):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    (target / "docs" / "pa").write_text("v1\n")
    manifest = target / MANIFEST_REL
    content = manifest.read_bytes()
    if where == "path":
        content = content.replace(b"\tdocs/pack.md", b"\tdocs/pa\0ck.md")
    else:
        content = content.replace(b"manifest v3\n", b"manifest v3\0\n")
    manifest.write_bytes(content)
    _commit_all(target, "committed corrupt manifest")
    before = _tree_snapshot(target)

    res = _upgrade(target, kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before


@pytest.mark.parametrize("mode", ["install", "upgrade", "dry-run"])
def test_unmerged_source_is_refused_before_publishing_a_baseline(tmp_path, mode):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "base\n"})
    target = (
        _init_repo(tmp_path / "proj")
        if mode == "install"
        else _installed_target(tmp_path, kit)
    )
    branch = _git("branch", "--show-current", cwd=kit)
    _git("checkout", "-qb", "other", cwd=kit)
    _write_kit_files(kit, {"docs/pack.md": "theirs\n"})
    _commit_all(kit, "theirs")
    _git("checkout", branch, cwd=kit)
    _write_kit_files(kit, {"docs/pack.md": "ours\n"})
    _commit_all(kit, "ours")
    merge = subprocess.run(
        ["git", "merge", "other"], cwd=kit, env=GIT_ENV, capture_output=True, text=True
    )
    assert merge.returncode == 1
    before = _tree_snapshot(target)

    if mode == "install":
        res = subprocess.run(
            ["bash", str(_kit_script(kit)), str(target)], capture_output=True, text=True
        )
    else:
        res = _upgrade(target, kit, dry_run=mode == "dry-run")

    assert res.returncode == 7, (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before


@pytest.mark.parametrize("owner", ["managed", "unmanaged"])
@pytest.mark.parametrize("failure", ["occupied", "publication"])
def test_an_undelivered_sidecar_can_be_retried(tmp_path, failure, owner):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _diverged_target(tmp_path, kit, owner)
    old_offer = _read_manifest(target)["docs/pack.md"]
    _evolve_kit(kit, {"docs/pack.md": "v2\n", "docs/new.md": "new\n"})
    side = target / "docs" / "pack.md.kit-new"
    env = None
    if failure == "occupied":
        side.write_text("previous offer\n")
    else:
        wrapper_dir = tmp_path / "bin"
        wrapper_dir.mkdir()
        for command in ("ln", "link"):
            real_command = shutil.which(command)
            wrapper = wrapper_dir / command
            wrapper.write_text(
                '#!/usr/bin/env bash\n'
                'if [[ "${!#}" == "$FAILED_SIDE" ]]; then exit 42; fi\n'
                f'exec "{real_command}" "$@"\n'
            )
            wrapper.chmod(0o755)
        env = {
            **os.environ,
            "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
            "FAILED_SIDE": str(side),
        }

    first = _upgrade(target, kit, env=env)

    assert first.returncode == 9, (first.stdout, first.stderr)
    assert _read_manifest(target)["docs/pack.md"] == old_offer
    if failure == "occupied":
        assert side.read_text() == "previous offer\n"
        side.unlink()
    _commit_all(target, "record safe changes")
    retry = _upgrade(target, kit)
    assert retry.returncode == 9, (retry.stdout, retry.stderr)
    assert side.read_text() == "v2\n"
    assert (target / "docs" / "pack.md").read_text() == "MINE\n"


@pytest.mark.parametrize("mode", ["install", "upgrade", "dry-run"])
def test_case_aliases_of_control_paths_are_refused(tmp_path, mode):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = (
        _init_repo(tmp_path / "proj")
        if mode == "install"
        else _installed_target(tmp_path, kit)
    )
    _evolve_kit(kit, {"DOCS/AI/INSTALL-MANIFEST.TXT.lock/payload": "control alias\n"})
    before = _tree_snapshot(target)

    if mode == "install":
        res = subprocess.run(
            ["bash", str(_kit_script(kit)), str(target)], capture_output=True, text=True
        )
    else:
        res = _upgrade(target, kit, dry_run=mode == "dry-run")

    assert res.returncode == 7, (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before
    assert not (target / (MANIFEST_REL + ".lock")).exists()


@pytest.mark.parametrize("mode", ["install", "upgrade", "dry-run"])
def test_resolved_git_administrative_paths_are_refused(tmp_path, mode):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = (
        _init_repo(tmp_path / "proj")
        if mode == "install"
        else _installed_target(tmp_path, kit)
    )
    _git("init", "-q", f"--separate-git-dir={target / 'gitdb'}", cwd=target)
    (target / ".gitignore").write_text("/gitdb/\n")
    _commit_all(target, "separate Git directory")
    commit = _git("rev-parse", "HEAD", cwd=target)
    _evolve_kit(kit, {"gitdb/refs/heads/from-toolkit": f"{commit}\n"})
    before = _tree_snapshot(target)

    if mode == "install":
        res = subprocess.run(
            ["bash", str(_kit_script(kit)), str(target)], capture_output=True, text=True
        )
    else:
        res = _upgrade(target, kit, dry_run=mode == "dry-run")

    assert res.returncode == 7, (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before
    assert not (target / "gitdb" / "refs" / "heads" / "from-toolkit").exists()


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("phase", ["source", "target"])
def test_failed_git_status_is_refused_before_planning(tmp_path, dry_run, phase):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _installed_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})
    before = _tree_snapshot(target)
    real_git = shutil.which("git")
    wrapper_dir = tmp_path / "bin"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "git"
    wrapper.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "$2" == "$FAILED_REPO" && "$*" == *"status --porcelain"* ]]; then\n'
        '  exit 42\n'
        'fi\n'
        f'exec "{real_git}" "$@"\n'
    )
    wrapper.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{wrapper_dir}{os.pathsep}{os.environ['PATH']}",
        "FAILED_REPO": str(kit if phase == "source" else target),
    }

    res = _upgrade(target, kit, dry_run=dry_run, env=env)

    assert res.returncode == (7 if phase == "source" else 6), (res.stdout, res.stderr)
    assert _tree_snapshot(target) == before


def test_setup_explains_every_upgrade_status():
    # Every upgrade prints these to the adopter; an unexplained one is a bug.
    statuses = set(re.findall(r"\bstatus=([A-Z]+)", SCRIPT.read_text()))
    assert len(statuses) >= 10, "the installer's status assignments changed form"
    setup = (REPO_ROOT / "starter" / "SETUP.md").read_text()
    assert not {s for s in statuses if f"\n| `{s}` |" not in setup}


# ---------------------------------------------------------------------------
# Local mode: install and upgrade without committing any kit file
# ---------------------------------------------------------------------------

EXCLUDE_BEGIN = "# >>> ai-toolkit overlay (local install; tools/install-overlay.sh rewrites this block) >>>"
EXCLUDE_END = "# <<< ai-toolkit overlay <<<"


def _install_local(target, kit=None):
    script = _kit_script(kit) if kit else SCRIPT
    return subprocess.run(
        ["bash", str(script), "--local", str(target)], capture_output=True, text=True
    )


def _exclude_file(target):
    common = _git("rev-parse", "--git-common-dir", cwd=target)
    return (target / common).resolve() / "info" / "exclude"


def _status(target):
    return _git("status", "--porcelain", "--untracked-files=all", cwd=target)


def test_local_install_leaves_nothing_for_git_to_commit(tmp_path):
    target = _init_repo(tmp_path / "proj")

    res = _install_local(target)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert (target / "docs" / "ai" / "PROJECT-CONTEXT.md").exists()
    assert (target / MANIFEST_REL).exists()
    assert _status(target) == ""
    exclude = _exclude_file(target).read_text()
    assert exclude.count(EXCLUDE_BEGIN) == 1
    assert exclude.count(EXCLUDE_END) == 1
    # Every pattern is one anchored file, so the block can never hide adopter files.
    assert "/docs/ai/PROJECT-CONTEXT.md\n" in exclude
    assert f"/{MANIFEST_REL}\n" in exclude
    assert "/tools/\n" not in exclude
    # The committed-install advice is wrong here, and the warning would fire on every path.
    for advice in ("git add -f", "ignored by", "Commit this", "core.hooksPath .githooks"):
        assert advice not in res.stdout


def test_local_install_skips_the_commit_guard_hook(tmp_path):
    # A repo whose core.hooksPath is already .githooks would run it at once.
    target = _init_repo(tmp_path / "proj")
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=target, check=True)

    res = _install_local(target)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert not (target / ".githooks" / "pre-commit").exists()
    assert _read_manifest(target)[".githooks/pre-commit"][0] == "unmanaged"
    assert "starter/.githooks/pre-commit" in res.stdout


def test_local_install_keeps_existing_exclude_lines(tmp_path):
    target = _init_repo(tmp_path / "proj")
    exclude = _exclude_file(target)
    exclude.parent.mkdir(parents=True, exist_ok=True)
    exclude.write_text("# mine\nscratch/\n")

    assert _install_local(target).returncode == 0

    text = exclude.read_text()
    assert text.startswith("# mine\nscratch/\n")
    assert text.count(EXCLUDE_BEGIN) == 1


def test_local_install_writes_the_shared_exclude_from_a_linked_worktree(tmp_path):
    main = _init_repo(tmp_path / "main")
    (main / "README").write_text("x\n")
    _commit_all(main, "init")
    linked = tmp_path / "linked"
    subprocess.run(["git", "worktree", "add", "-q", str(linked)], cwd=main, check=True)

    assert _install_local(linked).returncode == 0

    assert EXCLUDE_BEGIN in (main / ".git" / "info" / "exclude").read_text()
    assert _status(linked) == ""


@pytest.mark.parametrize("args", [["--local"], ["--local", "--upgrade", "TARGET"],
                                  ["--upgrade", "--local", "TARGET"],
                                  ["--local", "TARGET", "extra"]])
def test_cli_rejects_malformed_local_invocations(tmp_path, args):
    target = _init_repo(tmp_path / "proj")
    argv = [str(target) if a == "TARGET" else a for a in args]

    res = subprocess.run(["bash", str(SCRIPT), *argv], capture_output=True, text=True)

    assert res.returncode == 2
    assert "usage:" in res.stderr


def _local_target(tmp_path, kit):
    target = _init_repo(tmp_path / "proj")
    res = _install_local(target, kit)
    assert res.returncode == 0, (res.stdout, res.stderr)
    return target


@pytest.mark.parametrize("dry_run", [False, True])
def test_local_upgrade_runs_without_a_commit(tmp_path, dry_run):
    # Nothing is tracked: the committed-install preflight would refuse every path.
    kit = _make_kit(
        tmp_path / "kit", {"docs/pack.md": "v1\n", "docs/gone.md": "gone\n"}
    )
    target = _local_target(tmp_path, kit)
    _evolve_kit(kit, {"docs/pack.md": "v2\n", "docs/new.md": "new\n"}, remove=["docs/gone.md"])
    before = _tree_snapshot(target)
    exclude_before = _exclude_file(target).read_text()

    res = _upgrade(target, kit=kit, dry_run=dry_run)

    assert res.returncode == 0, (res.stdout, res.stderr)
    plan = _plan(res)
    assert plan["docs/pack.md"] == "UPDATED"
    assert plan["docs/new.md"] == "ADDED"
    assert plan["docs/gone.md"] == "REMOVED"
    assert "git add -f" not in res.stdout
    assert "commit it" not in res.stdout
    if dry_run:
        assert _tree_snapshot(target) == before
        assert _exclude_file(target).read_text() == exclude_before
        return
    assert (target / "docs" / "pack.md").read_text() == "v2\n"
    assert (target / "docs" / "new.md").read_text() == "new\n"
    assert not (target / "docs" / "gone.md").exists()
    assert _status(target) == ""
    exclude = _exclude_file(target).read_text()
    assert exclude.count(EXCLUDE_BEGIN) == 1
    assert "/docs/gone.md\n" not in exclude
    assert _upgrade(target, kit=kit).returncode == 0


def test_local_upgrade_preserves_an_edit_and_hides_its_sidecar(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _local_target(tmp_path, kit)
    (target / "docs" / "pack.md").write_text("MINE\n")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit=kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)["docs/pack.md"] == "CONFLICT"
    assert (target / "docs" / "pack.md").read_text() == "MINE\n"
    assert (target / "docs" / "pack.md.kit-new").read_text() == "v2\n"
    assert _status(target) == ""


def test_local_upgrade_never_installs_the_skipped_hook(tmp_path):
    kit = _make_kit(
        tmp_path / "kit", {".githooks/pre-commit": ("#!/bin/sh\nexit 0\n", True)}
    )
    target = _local_target(tmp_path, kit)
    _evolve_kit(kit, {".githooks/pre-commit": ("#!/bin/sh\nexit 1\n", True)})

    res = _upgrade(target, kit=kit)

    assert res.returncode == 0, (res.stdout, res.stderr)
    assert not (target / ".githooks" / "pre-commit").exists()


def test_local_upgrade_still_refuses_a_tracked_edit(tmp_path):
    # A kit file the adopter chose to commit after all keeps the committed rule.
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _local_target(tmp_path, kit)
    subprocess.run(["git", "add", "-f", "docs/pack.md"], cwd=target, check=True)
    _commit_all(target, "track one kit file")
    (target / "docs" / "pack.md").write_text("MINE\n")
    _evolve_kit(kit, {"docs/pack.md": "v2\n"})

    res = _upgrade(target, kit=kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert "docs/pack.md (uncommitted changes)" in res.stderr


@pytest.mark.parametrize("rel", ["docs/pack.md", "docs/a [pack]?.md"])
def test_local_upgrade_keeps_an_orphan_private_across_later_runs(tmp_path, rel):
    kit = _make_kit(tmp_path / "kit", {rel: "v1\n"})
    target = _local_target(tmp_path, kit)
    (target / rel).write_text("MINE\n")
    _evolve_kit(kit, remove=[rel])

    res = _upgrade(target, kit=kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert _plan(res)[rel] == "ORPHANED"
    assert _read_manifest(target)[rel][0] == "unmanaged"
    assert (target / rel).read_text() == "MINE\n"
    assert _status(target) == ""
    assert _upgrade(target, kit=kit).returncode == 0
    assert _status(target) == ""


def test_local_upgrade_does_not_hide_an_adopter_collision(tmp_path):
    kit = _make_kit(tmp_path / "kit", {"docs/mine.md": "kit\n"})
    target = _init_repo(tmp_path / "proj")
    (target / "docs").mkdir()
    (target / "docs/mine.md").write_text("MINE\n")
    assert _install_local(target, kit).returncode == 0

    assert _upgrade(target, kit=kit).returncode == 0

    assert _status(target) == "?? docs/mine.md"
    assert "/docs/mine.md\n" not in _exclude_file(target).read_text()


@pytest.mark.parametrize("rel", ["SETUP.md", MANIFEST_REL])
def test_local_install_reports_paths_exposed_by_gitignore_negation(tmp_path, rel):
    kit = _make_kit(tmp_path / "kit", {})
    target = _init_repo(tmp_path / "proj")
    (target / ".gitignore").write_text(f"!/{rel}\n")
    _commit_all(target, "adopter ignore rules")

    res = _install_local(target, kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert "not ignored" in res.stderr
    assert rel in res.stderr
    assert "Kept every installed path out of Git" not in res.stdout
    assert f"?? {rel}" in _status(target)
    assert (target / MANIFEST_REL).exists()


@pytest.mark.parametrize("sidecar", [False, True])
def test_local_upgrade_reports_new_paths_exposed_by_gitignore_negation(tmp_path, sidecar):
    kit = _make_kit(tmp_path / "kit", {"docs/pack.md": "v1\n"})
    target = _local_target(tmp_path, kit)
    rel = "docs/new.md"
    if sidecar:
        (target / "docs/pack.md").write_text("MINE\n")
        rel = "docs/pack.md.kit-new"
    (target / ".gitignore").write_text(f"!/{rel}\n")
    _commit_all(target, "adopter ignore rules")
    _evolve_kit(kit, {"docs/pack.md" if sidecar else rel: "v2\n"})

    res = _upgrade(target, kit=kit)

    assert res.returncode == 9, (res.stdout, res.stderr)
    assert "not ignored" in res.stderr
    assert rel in res.stderr
    assert "kept out of Git by the local-install block" not in res.stdout
    assert f"?? {rel}" in _status(target)


@pytest.mark.parametrize("upgrade", [False, True])
def test_local_install_refuses_to_drop_other_worktrees_exclusions(tmp_path, upgrade):
    kit = _make_kit(tmp_path / "kit", {"docs/private.md": "private\n"})
    main = _local_target(tmp_path, kit)
    (main / "README").write_text("adopter\n")
    _commit_all(main, "adopter readme")
    linked = tmp_path / "linked"
    subprocess.run(["git", "worktree", "add", "-q", str(linked)], cwd=main, check=True)
    if upgrade:
        assert _install_local(linked, kit).returncode == 0
    exclude_before = _exclude_file(main).read_bytes()
    linked_before = _tree_snapshot(linked)
    _evolve_kit(kit, remove=["docs/private.md"])

    if upgrade:
        preview = _upgrade(linked, kit=kit, dry_run=True)
        assert preview.returncode == 6, (preview.stdout, preview.stderr)
        assert _tree_snapshot(linked) == linked_before
        res = _upgrade(linked, kit=kit)
    else:
        res = _install_local(linked, kit)

    assert res.returncode == 6, (res.stdout, res.stderr)
    assert "shared" in res.stderr
    assert "worktree" in res.stderr
    assert _exclude_file(main).read_bytes() == exclude_before
    assert (main / "docs/private.md").read_text() == "private\n"
    assert _status(main) == _status(linked) == ""
    assert _tree_snapshot(linked) == linked_before


def test_concurrent_local_installs_cannot_replace_each_others_exclusions(tmp_path):
    kit_a = _make_kit(tmp_path / "kit-a", {"docs/a-private.md": "a\n"})
    kit_b = _make_kit(tmp_path / "kit-b", {"docs/b-private.md": "b\n"})
    main = _init_repo(tmp_path / "main")
    (main / "README").write_text("adopter\n")
    _commit_all(main, "adopter readme")
    linked = tmp_path / "linked"
    subprocess.run(["git", "worktree", "add", "-q", str(linked)], cwd=main, check=True)
    real_mv = shutil.which("mv")
    assert real_mv
    wrappers = tmp_path / "bin"
    wrappers.mkdir()
    wrapper = wrappers / "mv"
    wrapper.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "${!#}" == "$RACE_EXCLUDE" ]]; then\n'
        '  touch "$RACE_GATE.ready"\n'
        '  while [[ ! -e "$RACE_GATE.release" ]]; do sleep 0.01; done\n'
        'fi\n'
        f'exec "{real_mv}" "$@"\n'
    )
    wrapper.chmod(0o755)
    gates = [tmp_path / "first", tmp_path / "second"]
    processes = []
    try:
        for kit, target, gate in zip([kit_a, kit_b], [main, linked], gates, strict=True):
            env = {
                **os.environ,
                "PATH": f"{wrappers}{os.pathsep}{os.environ['PATH']}",
                "RACE_EXCLUDE": str(_exclude_file(main)),
                "RACE_GATE": str(gate),
            }
            proc = subprocess.Popen(
                ["bash", str(_kit_script(kit)), "--local", str(target)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
            )
            processes.append(proc)
            deadline = time.monotonic() + 5
            while not gate.with_suffix(".ready").exists() and proc.poll() is None:
                assert time.monotonic() < deadline, "installer did not reach exclude publication"
                time.sleep(0.01)
        gates[0].with_suffix(".release").touch()
        first = processes[0].communicate(timeout=10)
        gates[1].with_suffix(".release").touch()
        second = processes[1].communicate(timeout=10)
    finally:
        for gate in gates:
            gate.with_suffix(".release").touch()
        for proc in processes:
            proc.communicate(timeout=10)

    assert processes[0].returncode == 0, first
    assert processes[1].returncode == 6, second
    assert "lock" in second[1]
    assert _status(main) == _status(linked) == ""
    assert (main / "docs/a-private.md").read_text() == "a\n"
    assert not (linked / MANIFEST_REL).exists()
