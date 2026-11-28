import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "generate-context.sh"
ADAPTERS = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".github/copilot-instructions.md"]
BEGIN = "<!-- BEGIN GENERATED REVIEW CYCLE -->"
END = "<!-- END GENERATED REVIEW CYCLE -->"
STARTER_COPILOT = REPO_ROOT / "starter" / ".github" / "copilot-instructions.md"
# The generator lives in the kit checkout, never in the adopter's project.
BARE_GENERATOR = re.compile(r"(?<!path/to/ai-toolkit/)tools/generate-context\.sh")


def _release_tags():
    tags = subprocess.run(
        ["git", "tag", "--list", "v*"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    return sorted(t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)) or ["(no tags)"]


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
        assert "tries to break the change" in text  # Pass 2 is more than a re-check


def test_refuses_to_run_at_the_toolkit_root(tmp_path):
    # The toolkit now has a docs/ai/PROJECT-CONTEXT.md of its own, so the contract
    # check alone passes and the script would overwrite the hand-written root
    # CLAUDE.md / AGENTS.md pointers with adapters full of broken references.
    # Simulated in tmp_path rather than run in REPO_ROOT: a test that only detects
    # the regression *after* clobbering real tracked files is itself the hazard.
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "generate_invocations.py").write_text("# marker\n")
    (tmp_path / "starter" / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text("# context\n")
    before = {}
    for index, adapter in enumerate(ADAPTERS):
        path = tmp_path / adapter
        path.parent.mkdir(parents=True, exist_ok=True)
        before[adapter] = f"hand-written adapter {index}\n".encode()
        path.write_bytes(before[adapter])

    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True
    )

    assert res.returncode == 1
    assert "ai-toolkit checkout itself" in res.stderr
    for adapter in ADAPTERS:
        assert (tmp_path / adapter).read_bytes() == before[adapter]


@pytest.mark.parametrize("protected_adapter", ADAPTERS)
def test_refuses_to_overwrite_hand_written_adapter(tmp_path, protected_adapter):
    root = _seed_and_run(tmp_path)
    protected = root / protected_adapter
    protected.write_text("hand-written project instructions\n")
    before = {adapter: (root / adapter).read_bytes() for adapter in ADAPTERS}

    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=root, capture_output=True, text=True
    )

    assert res.returncode == 1
    assert protected_adapter in res.stderr
    for adapter in ADAPTERS:
        assert (root / adapter).read_bytes() == before[adapter]


def test_refuses_to_follow_adapter_symlink(tmp_path):
    root = _seed_and_run(tmp_path)
    adapter = root / ".github" / "copilot-instructions.md"
    starter = (
        REPO_ROOT / "starter" / ".github" / "copilot-instructions.md"
    ).read_bytes()
    outside = root / "outside.md"
    outside.write_bytes(starter)
    adapter.unlink()
    adapter.symlink_to(outside)

    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=root, capture_output=True, text=True
    )

    assert res.returncode == 1
    assert ".github/copilot-instructions.md" in res.stderr
    assert outside.read_bytes() == starter


def test_refuses_to_follow_symlinked_adapter_parent(tmp_path):
    root = _seed_and_run(tmp_path)
    github = root / ".github"
    (github / "copilot-instructions.md").unlink()
    github.rmdir()
    outside = root / "outside"
    outside.mkdir()
    starter = (
        REPO_ROOT / "starter" / ".github" / "copilot-instructions.md"
    ).read_bytes()
    target = outside / "copilot-instructions.md"
    target.write_bytes(starter)
    github.symlink_to(outside, target_is_directory=True)

    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=root, capture_output=True, text=True
    )

    assert res.returncode == 1
    assert ".github/copilot-instructions.md" in res.stderr
    assert target.read_bytes() == starter


def test_refuses_non_directory_adapter_parent_before_writing(tmp_path):
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text("# context\n")
    github = tmp_path / ".github"
    github.write_text("not a directory\n")

    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True
    )

    assert res.returncode == 1
    assert ".github/copilot-instructions.md" in res.stderr
    assert github.read_text() == "not a directory\n"
    for adapter in ADAPTERS[:3]:
        assert not (tmp_path / adapter).exists()


def test_replaces_unmodified_starter_copilot_template(tmp_path):
    target = tmp_path / ".github" / "copilot-instructions.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(
        (REPO_ROOT / "starter" / ".github" / "copilot-instructions.md").read_bytes()
    )

    _seed_and_run(tmp_path)

    assert "AUTO-GENERATED" in target.read_text()


@pytest.mark.parametrize("release", _release_tags())
def test_replaces_the_untouched_copilot_template_of_every_release(tmp_path, release):
    # A project holds the template of the kit version it installed until it first
    # generates, and the template changes between releases. If this fails for a
    # new tag, add that tag's template blob to generate-context.sh.
    if release == "(no tags)":
        pytest.fail("this clone has no release tags; run git fetch --tags")
    template = subprocess.run(
        ["git", "show", f"{release}:starter/.github/copilot-instructions.md"],
        cwd=REPO_ROOT, capture_output=True, check=True,
    ).stdout
    target = tmp_path / ".github" / "copilot-instructions.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(template)

    _seed_and_run(tmp_path)

    assert "AUTO-GENERATED" in target.read_text()


def test_replaces_a_crlf_checkout_of_the_copilot_template(tmp_path):
    # Git for Windows checks the template out with CRLF; that is not an edit.
    target = tmp_path / ".github" / "copilot-instructions.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(STARTER_COPILOT.read_bytes().replace(b"\n", b"\r\n"))

    _seed_and_run(tmp_path)

    assert "AUTO-GENERATED" in target.read_text()


def test_refuses_an_edited_copilot_template(tmp_path):
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text("# context\n")
    target = tmp_path / ".github" / "copilot-instructions.md"
    target.parent.mkdir(parents=True)
    edited = STARTER_COPILOT.read_bytes() + b"\nOur own rule.\n"
    target.write_bytes(edited)

    res = subprocess.run(["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True)

    assert res.returncode == 1
    assert ".github/copilot-instructions.md" in res.stderr
    assert target.read_bytes() == edited


def test_adopter_facing_text_names_the_generator_by_its_kit_path(tmp_path):
    # Adopters run the generator from their project root, where a bare
    # tools/generate-context.sh does not exist.
    root = _seed_and_run(tmp_path)
    for name, text in (
        ("starter/SETUP.md", (REPO_ROOT / "starter" / "SETUP.md").read_text()),
        ("the generated marker", (root / "CLAUDE.md").read_text()),
    ):
        bare = [line for line in text.splitlines() if BARE_GENERATOR.search(line)]
        assert not bare, f"{name} names the generator by a path the project lacks: {bare}"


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
