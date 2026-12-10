"""The 1.x compatibility promises, pinned.

README.md, "Versioning and compatibility", lists what adopters may rely on from v1.0.0
until the next major version. Each test here fails when one of those promises stops
holding. Adding to a frozen list is not breaking; a change that needs a test here
removed or loosened is, and README says how such a change is versioned and announced.

Promises these tests leave to the suites that already hold them:
- renderer arguments and exit statuses: test_report_cli.py (test_root_is_required,
  test_output_writes_where_it_is_told, test_validate_exits_zero_without_writing,
  test_every_blocking_verdict_exits_1, the tests asserting returncode == 2) and
  test_report_index.py (test_index_takes_no_record_output_or_validate,
  test_a_record_is_still_required_without_index,
  test_an_invalid_record_is_a_failed_row_and_the_run_exits_2);
- installer invocations and exit 0/9: test_install_overlay.py
  (test_cli_rejects_malformed_invocations, test_dry_run_plans_everything_and_changes_nothing,
  test_upgrade_conflict_preserves_the_edit_and_offers_a_sidecar), plan lines
  (test_plan_output_is_path_sorted_tsv), v2 manifests (test_upgrade_migrates_a_raw_crlf_
  baseline_from_an_older_install);
- what each upgrade status word means: the test_install_overlay.py test that produces it
  (test_upgrade_updates_an_untouched_file, test_upgrade_adds_a_new_kit_path,
  test_upgrade_removes_a_file_the_kit_dropped, test_upgrade_aligned_advances_the_baseline_
  after_a_merge, test_upgrade_local_when_the_kit_offers_nothing_new, test_upgrade_never_
  resurrects_a_deleted_managed_path, test_upgrade_conflict_preserves_the_edit_and_offers_a_
  sidecar, test_upgrade_reports_template_divergence_as_template_not_conflict,
  test_upgrade_collision_on_a_new_kit_path, test_upgrade_orphaned_keeps_the_edit_and_flips_
  ownership), against the table in docs/DECISIONS.md;
- commit guard: test_pre_commit_hook.py (test_blocks_staged_secret, test_bypass_env_var);
- adapter generator: test_generate_ai_context.py.
"""

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
STARTER = REPO_ROOT / "starter"
INSTALLER = REPO_ROOT / "tools" / "install-overlay.sh"
RENDERER = STARTER / "tools" / "render_report.py"
MANIFEST_REL = "docs/ai/install-manifest.txt"

COMMANDS = (
    "ai-audit-platform",
    "ai-build",
    "ai-close-merged-work",
    "ai-commit-msg",
    "ai-debug",
    "ai-explain",
    "ai-frontend",
    "ai-plan-feature",
    "ai-refactor",
    "ai-review",
    "ai-write-tests",
)
# Claude Code reads the first; Codex and Copilot read the second.
SKILL_DIRS = (".claude/skills", ".agents/skills")

ENTRY_POINTS = (
    ".githooks/pre-commit",
    ".github/copilot-instructions.md",
    "docs/ai/PROJECT-CONTEXT.md",
    "docs/ai/ai-kit.yaml",
    "docs/ai/report-format.md",
    "docs/ai/safety-rules.md",
    "gitignore-additions.txt",
    "tools/render_report.py",
)

UPGRADE_STATUSES = {
    "UPDATED", "ADDED", "REMOVED", "ALIGNED", "LOCAL",
    "DELETED", "CONFLICT", "TEMPLATE", "COLLISION", "ORPHANED",
}

V3_MARKER = "# ai-toolkit overlay install manifest v3"
_OID = r"[0-9a-f]{40}(?:[0-9a-f]{24})?"
MANIFEST_ENTRY = re.compile(
    rf"(managed|unmanaged) 100(644|755) blob {_OID} {_OID} {_OID} (raw|crlf)\t[^\t\r\n]+"
)

VERDICTS = ("APPROVE", "NEEDS_HUMAN_REVIEW", "REQUEST_CHANGES", "CRITICAL_FINDINGS_PRESENT")


# Commits and installs here must not depend on the machine's Git identity, config, or
# ignore files (a personal `.claude/` rule would make an upgrade exit 9), nor on Git
# variables inherited from a hook that runs the suite.
GIT_ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "XDG_CONFIG_HOME": os.devnull,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@e",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@e",
}


def _git(*args, cwd=REPO_ROOT):
    return subprocess.run(
        ["git", *args], cwd=cwd, env=GIT_ENV, capture_output=True, text=True, check=True
    ).stdout


def _tracked_starter():
    """starter-relative path -> mode, for every file the installer would ship."""
    out = _git("ls-files", "-s", "-z", "--", "starter/")
    entries = {}
    for record in filter(None, out.split("\0")):
        meta, _, path = record.partition("\t")
        entries[path[len("starter/"):]] = meta.split(" ")[0]
    return entries


def _renderer():
    spec = importlib.util.spec_from_file_location("render_report_compat", RENDERER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report_compat"] = mod
    spec.loader.exec_module(mod)
    return mod


def _installer(script, *args):
    return subprocess.run(
        ["bash", str(script), *map(str, args)], env=GIT_ENV, capture_output=True, text=True
    )


def _project(path):
    path.mkdir()
    _git("init", "-q", cwd=path)
    return path


def _commit_all(repo, msg):
    _git("add", "-A", cwd=repo)
    _git("commit", "--allow-empty", "-qm", msg, cwd=repo)


def _final_releases():
    tags = _git("tag", "--list", "v*").split()
    final = [t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return sorted(final, key=lambda t: tuple(int(n) for n in t[1:].split(".")))


# Every 1.x installer must upgrade an install recorded by any release from v0.1.0 on.
# ponytail: one clone, install and upgrade per tag, about 16 s each; if the release count
# makes that slow, keep the oldest, the newest, and each tag that changed the manifest.
RECORDED_RELEASES = _final_releases() or ["(no tags)"]


def _plan(res):
    return [line for line in res.stdout.splitlines() if "\t" in line]


# --- installed layout --------------------------------------------------------


@pytest.mark.parametrize("name", COMMANDS)
def test_every_command_ships_for_all_three_harnesses(name):
    tracked = _tracked_starter()
    for skills in SKILL_DIRS:
        rel = f"{skills}/{name}/SKILL.md"
        assert rel in tracked, f"{rel} no longer ships"
        front = (STARTER / rel).read_text(encoding="utf-8").split("---")[1]
        assert f"\nname: {name}\n" in front, f"{rel} no longer invokes as {name}"


def test_entry_points_ship_where_adopters_find_them():
    tracked = _tracked_starter()
    assert not [p for p in ENTRY_POINTS if p not in tracked]
    assert tracked[".githooks/pre-commit"] == "100755"


def test_the_files_the_renderer_reads_keep_their_anchors():
    # The renderer answers its data-sensitivity gate from these headings and reads
    # redaction globs from this key; records are saved under the ignored state tree.
    def lines(rel):
        return (STARTER / rel).read_text(encoding="utf-8").splitlines()

    assert "## 7. Data sensitivity" in lines("docs/ai/PROJECT-CONTEXT.md")
    assert "## Data sensitivity" in lines(".github/copilot-instructions.md")
    assert any(line.startswith("sensitive_paths:") for line in lines("docs/ai/ai-kit.yaml"))
    assert "docs/ai/state/" in lines("gitignore-additions.txt")


# --- install manifest and upgrade --------------------------------------------


def test_install_writes_a_v3_manifest_in_the_frozen_format(tmp_path):
    target = _project(tmp_path / "proj")

    res = _installer(INSTALLER, target)

    assert res.returncode == 0, res.stderr
    lines = (target / MANIFEST_REL).read_text(encoding="utf-8").splitlines()
    assert lines[0] == V3_MARKER
    entries = [line for line in lines if line and not line.startswith("#")]
    assert [e for e in entries if not MANIFEST_ENTRY.fullmatch(e)] == []
    assert {e.split("\t", 1)[1] for e in entries} == set(_tracked_starter())


def test_upgrade_status_words_are_frozen():
    statuses = set(re.findall(r"\bstatus=([A-Z]+)", INSTALLER.read_text(encoding="utf-8")))
    assert not UPGRADE_STATUSES - statuses


def test_a_manifest_from_a_newer_installer_is_refused(tmp_path):
    target = _project(tmp_path / "proj")
    manifest = target / MANIFEST_REL
    manifest.parent.mkdir(parents=True)
    manifest.write_text(V3_MARKER.replace("v3", "v4") + "\n", encoding="utf-8")

    for args in (("--upgrade",), ("--upgrade", "--dry-run"), ()):
        res = _installer(INSTALLER, *args, target)
        assert res.returncode == 6, (args, res.stderr)
    assert manifest.read_text(encoding="utf-8") == V3_MARKER.replace("v3", "v4") + "\n"
    assert sorted(p.name for p in target.iterdir()) == [".git", "docs"]


# HEAD also exercises an unchanged upgrade, as happens on a release checkout.
@pytest.mark.parametrize("release", [*RECORDED_RELEASES, "HEAD"])
def test_an_untouched_install_from_a_release_upgrades_cleanly(tmp_path, release):
    if release == "(no tags)":
        pytest.fail("this clone has no release tags; run git fetch --tags")
    kit = tmp_path / "kit"
    _git("clone", "-q", "--no-checkout", str(REPO_ROOT), str(kit))
    _git("-c", "advice.detachedHead=false", "checkout", "-q", release, cwd=kit)
    target = _project(tmp_path / "proj")
    installed = _installer(kit / "tools" / "install-overlay.sh", target)
    assert installed.returncode == 0, installed.stderr
    _commit_all(target, f"install {release}")

    upgraded = _installer(INSTALLER, "--upgrade", target)

    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    assert (target / MANIFEST_REL).read_text(encoding="utf-8").splitlines()[0] == V3_MARKER
    assert not list(target.rglob("*.kit-new"))
    _commit_all(target, "upgrade")
    again = _installer(INSTALLER, "--upgrade", "--dry-run", target)
    assert again.returncode == 0, again.stdout + again.stderr
    assert _plan(again) == []


# --- report records ----------------------------------------------------------


def _documented_example():
    text = (STARTER / "docs/ai/report-format.md").read_text(encoding="utf-8")
    shape = text.split("## Required shape", 1)[1]
    return shape.split("```\n", 2)[1]


def test_the_documented_example_record_parses_with_its_verdict():
    rr = _renderer()
    rec = rr.parse_record(_documented_example())
    assert rr.derive_verdict(rec) == "REQUEST_CHANGES"
    assert rr.verdict_disagreement(rec) is None


@pytest.mark.parametrize(
    ("severity", "verdict"),
    [("Critical", "CRITICAL_FINDINGS_PRESENT"), ("High", "REQUEST_CHANGES"),
     ("Medium", "APPROVE"), ("Low", "APPROVE")],
)
def test_each_documented_severity_derives_its_verdict(severity, verdict):
    rr = _renderer()
    text = _documented_example().replace("severity: High", f"severity: {severity}")
    text = text.replace("ai_stated_verdict: REQUEST_CHANGES", f"ai_stated_verdict: {verdict}")
    rec = rr.parse_record(text)
    assert rr.derive_verdict(rec) == verdict
    assert rr.verdict_disagreement(rec) is None


def test_missing_context_derives_needs_human_review():
    rr = _renderer()
    text = _documented_example().replace("severity: High", "severity: Low")
    text = text.replace("loaded: docs/ai/ai-kit.yaml", "missing: data sensitivity")
    text = text.replace("ai_stated_verdict: REQUEST_CHANGES",
                        "ai_stated_verdict: NEEDS_HUMAN_REVIEW")
    rec = rr.parse_record(text)
    assert rr.derive_verdict(rec) == "NEEDS_HUMAN_REVIEW"
    assert rr.verdict_disagreement(rec) is None


def _documented_debug_example():
    text = (STARTER / "docs/ai/report-format.md").read_text(encoding="utf-8")
    shape = text.split("## Debug records", 1)[1]
    return shape.split("```text\n", 1)[1].split("```", 1)[0]


def test_the_documented_debug_record_parses_with_its_verdict():
    rr = _renderer()
    rec = rr.parse_record(_documented_debug_example())
    assert rec.meta["workflow"] == "ai-debug"
    assert "RULED OUT" in {block.get("status") for block in rec.chain.values()}
    assert rr.derive_verdict(rec) == "APPROVE"
    assert rr.verdict_disagreement(rec) is None


def test_the_documented_debug_record_without_a_red_run_needs_review():
    rr = _renderer()
    text = _documented_debug_example().replace(
        "fails_without_fix: command-observed", "fails_without_fix: unresolved")
    text = text.replace("ai_stated_verdict: APPROVE", "ai_stated_verdict: NEEDS_HUMAN_REVIEW")
    rec = rr.parse_record(text)
    assert rr.derive_verdict(rec) == "NEEDS_HUMAN_REVIEW"
    assert rr.verdict_disagreement(rec) is None


def _documented_plan_example():
    text = (STARTER / "docs/ai/report-format.md").read_text(encoding="utf-8")
    shape = text.split("## Plan records", 1)[1]
    return shape.split("```text\n", 1)[1].split("```", 1)[0]


def test_the_documented_plan_record_parses_with_its_verdict():
    rr = _renderer()
    rec = rr.parse_record(_documented_plan_example())
    assert rec.meta["workflow"] == "ai-plan-feature"
    assert [mark for mark, _ in rec.unknowns] == ["non-blocking"]
    assert rec.escalation_asserted
    assert rr.derive_verdict(rec) == "APPROVE"
    assert rr.verdict_disagreement(rec) is None


def test_the_documented_plan_record_with_a_blocking_unknown_needs_review():
    rr = _renderer()
    text = _documented_plan_example().replace("- non-blocking: The column", "- blocking: The column")
    text = text.replace("ai_stated_verdict: APPROVE", "ai_stated_verdict: NEEDS_HUMAN_REVIEW")
    rec = rr.parse_record(text)
    assert rr.derive_verdict(rec) == "NEEDS_HUMAN_REVIEW"
    assert rr.verdict_disagreement(rec) is None


def test_the_verdict_vocabulary_is_frozen():
    assert tuple(_renderer().VERDICT_ORDER) == VERDICTS


@pytest.mark.parametrize(
    "evidence",
    ["source-cited", "command-observed", "human-reference-cited", "unresolved"],
)
def test_each_documented_evidence_value_parses(evidence):
    rr = _renderer()
    claim = {
        "source-cited": "evidence: source-cited\nexcerpt: meta = 1",
        "human-reference-cited": "evidence: human-reference-cited\nreference: PR 12 review",
    }.get(evidence, f"evidence: {evidence}")
    text = _documented_example().replace(
        'evidence: source-cited\nexcerpt: meta = yaml.safe_load(raw.split("---")[1])', claim)
    rec = rr.parse_record(text)
    assert rec.findings[0].evidence == evidence


@pytest.mark.parametrize(("section_7", "manifest", "status"), [
    ("None here.", "sensitive_paths: []\n", 0),
    ("> **Fill in:** x", "sensitive_paths: []\n", 1),
    ("Sensitivity status: unreviewed\n\n> **Fill in:** x",
     'sensitive_paths:\n  - "**/.env"\n', 0),
])
def test_the_documented_record_gates_ci_through_the_command_line(
        tmp_path, section_7, manifest, status):
    """The verdict promise holds where CI sees it: the renderer's exit status, which also
    checks section 7 of the checkout. Low findings derive APPROVE once it is answered, or
    while it is unreviewed and sensitive_paths lists at least one glob; unanswered blocks."""
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text(manifest)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        f"## 7. Data sensitivity\n\n{section_7}\n")
    record = tmp_path / "r.txt"
    text = _documented_example().replace("severity: High", "severity: Low")
    record.write_text(text.replace("ai_stated_verdict: REQUEST_CHANGES",
                                   "ai_stated_verdict: APPROVE"), encoding="utf-8")

    res = subprocess.run(
        [sys.executable, str(RENDERER), str(record), "--root", str(tmp_path), "--validate"],
        capture_output=True, text=True,
    )

    assert res.returncode == status, res.stdout + res.stderr


def test_the_reports_index_command_line_promise(tmp_path):
    """--index rescans docs/ai/state/reports/*.txt, exits 0 even with blocking verdicts,
    and exits 2 when a record fails to parse."""
    reports = tmp_path / "docs" / "ai" / "state" / "reports"
    reports.mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text("sensitive_paths: []\n")
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\nNone here.\n")
    (reports / "a.txt").write_text(_documented_example(), encoding="utf-8")

    ok = subprocess.run(
        [sys.executable, str(RENDERER), "--index", "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert ok.returncode == 0, ok.stdout + ok.stderr
    index_html = (tmp_path / "docs" / "ai" / "state" / "reports-index.html").read_text("utf-8")
    assert "REQUEST_CHANGES" in index_html

    (reports / "broken.txt").write_text("not a record\n", encoding="utf-8")
    bad = subprocess.run(
        [sys.executable, str(RENDERER), "--index", "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert bad.returncode == 2, bad.stdout + bad.stderr
    assert "NOT DERIVED" in (tmp_path / "docs/ai/state/reports-index.html").read_text("utf-8")


def test_work_file_paths_are_promised():
    readme = (REPO_ROOT / "README.md").read_text()
    row = next(line for line in readme.splitlines() if line.startswith("| Installed entry points"))
    for path in ("docs/ai/work/", "docs/ai/state/work/"):
        assert path in row, path
    stage = (STARTER / "docs" / "ai" / "task-packs" / "advanced" / "build" / "work-file.md").read_text()
    for path in ("docs/ai/work/", "docs/ai/state/work/"):
        assert path in stage, path
