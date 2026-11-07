import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "starter" / "tools" / "render_report.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("render_report", TOOL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod

GOOD = """# Report: t

workflow: ai-review
pack: docs/ai/review/core-review.md
target: branch feat/x
assistant: Claude Code / claude-opus-5
generated: 2026-07-26T14:32:00Z
ai_stated_verdict: APPROVE

## Context

loaded: docs/ai/PROJECT-CONTEXT.md

## Findings

findings: none

## Verification

- human: Read the diff.

## Escalation

- asserted: nothing mechanical to report.

## Next

- /ai-review again after changes
"""

CRITICAL = """# Report: t

workflow: ai-review
pack: docs/ai/review/core-review.md
target: branch feat/x
assistant: Claude Code / claude-opus-5
generated: 2026-07-26T14:32:00Z
ai_stated_verdict: CRITICAL_FINDINGS_PRESENT

## Context

loaded: docs/ai/PROJECT-CONTEXT.md

## Findings

### F1
severity: Critical
location: src/a.py:1
why_it_matters: Executes untrusted input unsanitized.
suggested_fix: Sanitize the input before use.
evidence: unresolved

## Verification

- human: Read the diff.

## Escalation

- asserted: nothing mechanical to report.

## Next

- /ai-review again after changes
"""

HIGH = CRITICAL.replace(
    "CRITICAL_FINDINGS_PRESENT", "REQUEST_CHANGES"
).replace("severity: Critical", "severity: High")

MISSING_CONTEXT = GOOD.replace(
    "ai_stated_verdict: APPROVE", "ai_stated_verdict: NEEDS_HUMAN_REVIEW"
).replace(
    "loaded: docs/ai/PROJECT-CONTEXT.md",
    "loaded: docs/ai/PROJECT-CONTEXT.md\nmissing: the test suite",
)


def _run(*args):
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, check=False)


def _setup(tmp_path, body=GOOD, manifest="sensitive_paths: []\n"):
    (tmp_path / "docs" / "ai").mkdir(parents=True)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").write_text(manifest, encoding="utf-8")
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\nNone. This project holds no regulated data.\n",
        encoding="utf-8",
    )
    rec = tmp_path / "r.txt"
    rec.write_text(body, encoding="utf-8")
    return rec


def test_writes_html_next_to_the_record(tmp_path):
    rec = _setup(tmp_path)
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "r.html").is_file()


def test_root_is_required(tmp_path):
    rec = _setup(tmp_path)
    result = _run(str(rec))
    assert result.returncode != 0
    assert "--root" in result.stderr


def test_validate_exits_zero_without_writing(tmp_path):
    rec = _setup(tmp_path)
    result = _run("--validate", str(rec), "--root", str(tmp_path))
    assert result.returncode == 0
    assert not (tmp_path / "r.html").exists()


def test_unanswered_section_7_blocks_a_record_that_omits_the_gap(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\n> **Fill in:** What data is sensitive?\n",
        encoding="utf-8",
    )

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 1
    assert "derived verdict NEEDS_HUMAN_REVIEW" in result.stdout


def test_copilot_only_answer_clears_the_section_7_gate(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / "docs" / "ai" / "PROJECT-CONTEXT.md").write_text(
        "## 7. Data sensitivity\n\n> **Fill in:** What data is sensitive?\n",
        encoding="utf-8",
    )
    adapter = tmp_path / ".github" / "copilot-instructions.md"
    adapter.parent.mkdir()
    adapter.write_text("## Data sensitivity\n\nNo regulated data exists here.\n",
                       encoding="utf-8")

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 0


CONTEXT_FILE = Path("docs") / "ai" / "PROJECT-CONTEXT.md"
ANSWERED_SECTION_7 = "## 7. Data sensitivity\n\nNo regulated data exists here.\n"
UNFILLED_SECTION_7 = "## 7. Data sensitivity\n\n> **Fill in:** What data is sensitive?\n"
COPILOT_ANSWER = "## Data sensitivity\n\nNo regulated data exists here.\n"


def _answer_in_copilot_file(root):
    adapter = root / ".github" / "copilot-instructions.md"
    adapter.parent.mkdir()
    adapter.write_text(COPILOT_ANSWER, encoding="utf-8")


@pytest.mark.parametrize("mode", [["--validate"], []], ids=["validate", "render"])
def test_the_section_7_gate_says_why_and_where_to_answer(tmp_path, mode):
    # The record holds no `missing:` line for this, so a CI log has nowhere else to say why.
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_text(UNFILLED_SECTION_7, encoding="utf-8")

    result = _run(*mode, str(rec), "--root", str(tmp_path))

    assert result.returncode == 1
    assert "docs/ai/PROJECT-CONTEXT.md" in result.stderr
    assert ".github/copilot-instructions.md" in result.stderr


def test_the_section_7_gate_shows_where_to_answer_on_the_page(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_text(UNFILLED_SECTION_7, encoding="utf-8")

    _run(str(rec), "--root", str(tmp_path))

    assert ".github/copilot-instructions.md" in (tmp_path / "r.html").read_text(encoding="utf-8")


def test_absent_guidance_files_block_and_still_render(tmp_path):
    # Not exit 2 as for a missing manifest: nothing here is unsafe to render. Not a pass
    # either, or deleting the template would be the cheapest way to clear the gate.
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).unlink()

    result = _run(str(rec), "--root", str(tmp_path))

    assert result.returncode == 1, result.stderr
    assert (tmp_path / "r.html").is_file()


def test_an_undecodable_context_file_blocks_instead_of_failing_the_run(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_bytes(b"## 7. Data sensitivity\n\nCaf\xe9 data\n")

    result = _run(str(rec), "--root", str(tmp_path))

    assert result.returncode == 1, result.stderr
    assert (tmp_path / "r.html").is_file()


def test_an_undecodable_context_file_does_not_hide_a_copilot_answer(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_bytes(b"\xff\xfe")
    _answer_in_copilot_file(tmp_path)

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="needs a user that file permissions apply to")
def test_a_context_file_without_read_permission_blocks_instead_of_failing_the_run(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).chmod(0)

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 1, result.stderr


def test_a_guidance_file_marked_sensitive_is_not_opened(tmp_path):
    # _setup's context file answers the question, so opening it would derive APPROVE.
    rec = _setup(tmp_path, manifest='sensitive_paths:\n  - "docs/ai/PROJECT-CONTEXT.md"\n')

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 1


def test_a_guidance_symlink_into_a_sensitive_directory_is_not_opened(tmp_path):
    rec = _setup(tmp_path, manifest='sensitive_paths:\n  - "data/clients/**"\n')
    target = tmp_path / "data" / "clients" / "notes.md"
    target.parent.mkdir(parents=True)
    target.write_text(ANSWERED_SECTION_7, encoding="utf-8")
    (tmp_path / CONTEXT_FILE).unlink()
    (tmp_path / CONTEXT_FILE).symlink_to(target)

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 1


def test_a_guidance_symlink_out_of_the_repo_is_not_opened(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    rec = _setup(project)
    outside = tmp_path / "outside.md"
    outside.write_text(ANSWERED_SECTION_7, encoding="utf-8")
    (project / CONTEXT_FILE).unlink()
    (project / CONTEXT_FILE).symlink_to(outside)

    result = _run("--validate", str(rec), "--root", str(project))

    assert result.returncode == 1


@pytest.mark.parametrize("relative", [CONTEXT_FILE, Path(".github/copilot-instructions.md")])
@pytest.mark.parametrize("swap_parent", [False, True], ids=["file", "parent-directory"])
def test_a_guidance_path_swap_cannot_supply_a_sensitive_answer(tmp_path, monkeypatch,
                                                              relative, swap_parent):
    rr = _load_module()
    rec = _setup(tmp_path, manifest='sensitive_paths:\n  - "sensitive/**"\n')
    (tmp_path / CONTEXT_FILE).write_text(UNFILLED_SECTION_7, encoding="utf-8")
    guidance = tmp_path / relative
    guidance.parent.mkdir(parents=True, exist_ok=True)
    heading = "## 7. Data sensitivity" if relative == CONTEXT_FILE else "## Data sensitivity"
    guidance.write_text(f"{heading}\n\n> **Fill in:** What?\n", encoding="utf-8")
    sensitive = tmp_path / "sensitive" / guidance.name
    sensitive.parent.mkdir()
    sensitive.write_text(ANSWERED_SECTION_7 + COPILOT_ANSWER, encoding="utf-8")
    original_resolve = Path.resolve
    swapped = False

    def resolve_then_swap(path, *args, **kwargs):
        nonlocal swapped
        resolved = original_resolve(path, *args, **kwargs)
        if path == guidance and not swapped:
            if swap_parent:
                guidance.parent.rename(guidance.parent.with_name("saved-guidance"))
                guidance.parent.symlink_to(sensitive.parent, target_is_directory=True)
            else:
                guidance.unlink()
                guidance.symlink_to(sensitive)
            swapped = True
        return resolved

    monkeypatch.setattr(Path, "resolve", resolve_then_swap)

    result = rr.main(["--validate", str(rec), "--root", str(tmp_path)])

    assert swapped
    assert result == 1


@pytest.mark.parametrize("relative", [CONTEXT_FILE, Path(".github/copilot-instructions.md")])
def test_safe_in_repo_guidance_symlinks_can_still_answer(tmp_path, relative):
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_text(UNFILLED_SECTION_7, encoding="utf-8")
    guidance = tmp_path / relative
    guidance.parent.mkdir(parents=True, exist_ok=True)
    if guidance.exists():
        guidance.unlink()
    target = tmp_path / "answered.md"
    target.write_text(ANSWERED_SECTION_7 + COPILOT_ANSWER, encoding="utf-8")
    guidance.symlink_to(target)

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 0, result.stderr


def test_guidance_fails_closed_without_secure_open_support(tmp_path, monkeypatch):
    rr = _load_module()
    rec = _setup(tmp_path)
    monkeypatch.setattr(rr.os, "O_NOFOLLOW", 0)

    assert rr.main(["--validate", str(rec), "--root", str(tmp_path)]) == 1


def test_without_secure_opens_the_gap_names_the_platform_not_the_file(tmp_path, monkeypatch,
                                                                     capsys):
    # Native Windows Python. Section 7 is answered, so "answer it" would send the
    # user to fix a file that is already right.
    rr = _load_module()
    rec = _setup(tmp_path)
    monkeypatch.setattr(rr.os, "O_NOFOLLOW", 0)

    assert rr.main([str(rec), "--root", str(tmp_path)]) == 1

    err = capsys.readouterr().err
    html = (tmp_path / "r.html").read_text(encoding="utf-8")
    for shown in (err, html):
        assert "cannot open files without following symlinks" in shown
        assert "WSL" in shown
    assert "answer it in either file" not in err


def test_a_root_ancestor_swap_cannot_supply_an_outside_answer(tmp_path, monkeypatch):
    rr = _load_module()
    root = tmp_path / "projects" / "project"
    rec = _setup(root)
    guidance = root / CONTEXT_FILE
    guidance.write_text(UNFILLED_SECTION_7, encoding="utf-8")
    outside = tmp_path / "outside" / "project"
    _setup(outside)
    _answer_in_copilot_file(outside)
    original_resolve = Path.resolve
    swapped = False

    def resolve_then_swap(path, *args, **kwargs):
        nonlocal swapped
        resolved = original_resolve(path, *args, **kwargs)
        if path == guidance and not swapped:
            root.parent.rename(tmp_path / "saved-projects")
            root.parent.symlink_to(outside.parent, target_is_directory=True)
            swapped = True
        return resolved

    monkeypatch.setattr(Path, "resolve", resolve_then_swap)

    result = rr.main(["--validate", str(rec), "--root", str(root)])

    assert swapped
    assert result == 1


def test_a_guidance_directory_does_not_leak_a_descriptor(tmp_path, monkeypatch):
    rr = _load_module()
    _setup(tmp_path)
    guidance = tmp_path / CONTEXT_FILE
    guidance.unlink()
    guidance.mkdir()
    original_open = os.open
    opened = []

    def track_open(*args, **kwargs):
        fd = original_open(*args, **kwargs)
        opened.append(fd)
        return fd

    monkeypatch.setattr(rr.os, "open", track_open)
    monkeypatch.setattr(rr.os, "supports_dir_fd", rr.os.supports_dir_fd | {track_open})

    assert not rr._answered_sensitivity_section(
        tmp_path, CONTEXT_FILE.as_posix(), "## 7. Data sensitivity", [])
    assert opened
    for fd in set(opened):
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(fd)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs POSIX FIFOs")
def test_a_guidance_fifo_cannot_answer_or_block_the_run(tmp_path):
    rec = _setup(tmp_path)
    guidance = tmp_path / CONTEXT_FILE
    guidance.unlink()
    os.mkfifo(guidance)

    result = subprocess.run([sys.executable, str(TOOL), "--validate", str(rec),
                             "--root", str(tmp_path)], capture_output=True, text=True,
                            timeout=5, check=False)

    assert result.returncode == 1, result.stderr


@pytest.mark.parametrize("context", [
    pytest.param("<!--\n## 7. Data sensitivity\n\nNo regulated data.\n-->\n",
                 id="section-commented-out"),
    pytest.param("## 7. Data sensitivity\n\n<!-- No regulated data.\n",
                 id="unterminated-comment"),
    pytest.param("## 7. Data sensitivity\n\n<!-- e.g.\n## Example\n-->\n> **Fill in:** What?\n",
                 id="comment-holding-a-heading-above-the-prompt"),
])
def test_commented_out_text_does_not_answer_section_7(tmp_path, context):
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_text(context, encoding="utf-8")

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 1


def test_an_answer_below_the_templates_comment_clears_the_gate(tmp_path):
    # How a filled-in template really looks: the REQUIRED comment stays above the answer.
    rec = _setup(tmp_path)
    (tmp_path / CONTEXT_FILE).write_text(
        "## 7. Data sensitivity\n\n<!-- REQUIRED. What data? -->\n\nNo regulated data.\n",
        encoding="utf-8",
    )

    result = _run("--validate", str(rec), "--root", str(tmp_path))

    assert result.returncode == 0, result.stderr


def test_malformed_record_fails_closed_and_writes_nothing(tmp_path):
    rec = _setup(tmp_path, GOOD.replace("findings: none", ""))
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode != 0
    assert "findings: none" in result.stderr
    assert not (tmp_path / "r.html").exists()


def test_a_malformed_record_never_deletes_a_hand_written_output(tmp_path):
    """_discard must not delete files this tool never wrote. Reproduced: a malformed
    record with --output pointing at a hand-written file used to unlink it."""
    rec = _setup(tmp_path, GOOD.replace("findings: none", ""))
    victim = tmp_path / "site" / "index.html"
    victim.parent.mkdir(parents=True)
    victim.write_text("<html>hand-written</html>", encoding="utf-8")
    result = _run(str(rec), "--root", str(tmp_path), "--output", str(victim))
    assert result.returncode != 0
    assert victim.read_text(encoding="utf-8") == "<html>hand-written</html>"


def test_a_valid_record_never_overwrites_a_hand_written_output(tmp_path):
    rec = _setup(tmp_path)
    victim = tmp_path / "site" / "index.html"
    victim.parent.mkdir(parents=True)
    victim.write_text("<html>hand-written</html>", encoding="utf-8")
    result = _run(str(rec), "--root", str(tmp_path), "--output", str(victim))
    assert result.returncode == 2
    assert victim.read_text(encoding="utf-8") == "<html>hand-written</html>"


def test_a_valid_record_may_refresh_a_generated_output(tmp_path):
    rec = _setup(tmp_path)
    assert _run(str(rec), "--root", str(tmp_path)).returncode == 0
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode == 0
    assert (tmp_path / "r.html").read_text(encoding="utf-8").startswith(
        "<!-- generated by render_report.py -->"
    )


def test_a_later_failure_removes_the_stale_previous_output(tmp_path):
    rec = _setup(tmp_path)
    assert _run(str(rec), "--root", str(tmp_path)).returncode == 0
    assert (tmp_path / "r.html").is_file()
    rec.write_text(GOOD.replace("findings: none", ""), encoding="utf-8")
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode != 0
    assert not (tmp_path / "r.html").exists(), "a stale view must not survive a failed render"


def test_a_missing_manifest_fails_closed(tmp_path):
    rec = _setup(tmp_path)
    (tmp_path / "docs" / "ai" / "ai-kit.yaml").unlink()
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode != 0
    assert "ai-kit.yaml" in result.stderr


@pytest.mark.parametrize("target", ["record", "manifest"])
def test_invalid_utf8_is_a_tool_error(tmp_path, target):
    rec = _setup(tmp_path)
    path = rec if target == "record" else tmp_path / "docs" / "ai" / "ai-kit.yaml"
    path.write_bytes(b"\xff")
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode == 2
    assert not (tmp_path / "r.html").exists()


def test_a_manifest_without_sensitive_paths_fails_closed(tmp_path):
    rec = _setup(tmp_path, manifest="test_commands: []\n")
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode != 0
    assert "sensitive_paths" in result.stderr


def test_a_non_txt_record_is_rejected(tmp_path):
    _setup(tmp_path)
    other = tmp_path / "r.md"
    other.write_text(GOOD, encoding="utf-8")
    result = _run(str(other), "--root", str(tmp_path))
    assert result.returncode != 0
    assert ".txt" in result.stderr


def test_output_may_not_overwrite_the_record(tmp_path):
    rec = _setup(tmp_path)
    result = _run(str(rec), "--root", str(tmp_path), "--output", str(rec))
    assert result.returncode != 0
    assert rec.read_text(encoding="utf-8").startswith("# Report:")


def test_validate_exits_1_on_a_record_with_critical_findings(tmp_path):
    """--validate is the obvious CI gate (SETUP.md points adopters at it); it must not
    print 'ok' and exit 0 for a record whose derived verdict is CRITICAL_FINDINGS_PRESENT."""
    rec = _setup(tmp_path, CRITICAL)
    result = _run("--validate", str(rec), "--root", str(tmp_path))
    assert result.returncode == 1


def test_validate_stdout_never_says_ok_for_a_locked_record(tmp_path):
    """The stdout line is what lands in a CI log; 'ok' on it for a Critical record is
    actively misleading. It must state the outcome truthfully instead."""
    rec = _setup(tmp_path, CRITICAL)
    result = _run("--validate", str(rec), "--root", str(tmp_path))
    assert result.returncode == 1
    assert "ok" not in result.stdout
    assert "FAILED" in result.stdout


def test_validate_stdout_reports_success_for_a_clean_record(tmp_path):
    rec = _setup(tmp_path, GOOD)
    result = _run("--validate", str(rec), "--root", str(tmp_path))
    assert result.returncode == 0
    assert "parsed" in result.stdout


def test_a_normal_render_exits_1_on_critical_findings_but_still_writes_html(tmp_path):
    rec = _setup(tmp_path, CRITICAL)
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode == 1
    assert (tmp_path / "r.html").is_file()


@pytest.mark.parametrize("body", [HIGH, MISSING_CONTEXT])
@pytest.mark.parametrize("validate", [False, True])
def test_every_blocking_verdict_exits_1(tmp_path, body, validate):
    rec = _setup(tmp_path, body)
    args = ["--validate"] if validate else []
    result = _run(*args, str(rec), "--root", str(tmp_path))
    assert result.returncode == 1
    assert validate or (tmp_path / "r.html").is_file()


def test_a_screenshot_finding_renders_an_embedded_data_uri(tmp_path):
    """End-to-end: main() must call embed_screenshots(); without it the record parses,
    the page renders, and the screenshot silently never appears."""
    body = HIGH.replace(
        "evidence: unresolved",
        "evidence: unresolved\nscreenshot: docs/ai/state/reports/assets/f1.png",
    )
    rec = _setup(tmp_path, body)
    assets = tmp_path / "docs" / "ai" / "state" / "reports" / "assets"
    assets.mkdir(parents=True)
    (assets / "f1.png").write_bytes(b"\x89PNG\r\n\x1a\npixels")
    result = _run(str(rec), "--root", str(tmp_path))
    assert result.returncode == 1  # High finding: blocking verdict, page still written
    assert "data:image/png;base64," in (tmp_path / "r.html").read_text(encoding="utf-8")


def test_validate_never_opens_screenshot_files(tmp_path, monkeypatch):
    """--validate is parse-and-derive only; the screenshot bytes play no part in the
    verdict, so validate mode must not read image files at all."""
    rr = _load_module()
    body = HIGH.replace(
        "evidence: unresolved",
        "evidence: unresolved\nscreenshot: docs/ai/state/reports/assets/f1.png",
    )
    rec = _setup(tmp_path, body)

    def _boom(findings, root):
        raise AssertionError("embed_screenshots must not run under --validate")

    monkeypatch.setattr(rr, "embed_screenshots", _boom)
    assert rr.main(["--validate", str(rec), "--root", str(tmp_path)]) == 1


def test_the_module_rejects_python_3_10(monkeypatch):
    class VersionInfo(tuple):
        major = property(lambda self: self[0])
        minor = property(lambda self: self[1])

    spec = importlib.util.spec_from_file_location("render_report_floor", TOOL)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "render_report_floor", mod)
    monkeypatch.setattr(sys, "version_info", VersionInfo((3, 10)))
    with pytest.raises(SystemExit, match=r"requires Python 3\.11 or newer"):
        spec.loader.exec_module(mod)


def test_a_symlink_output_is_refused(tmp_path):
    rec = _setup(tmp_path)
    victim = tmp_path / "victim.html"
    victim.write_text("important", encoding="utf-8")
    link = tmp_path / "out.html"
    link.symlink_to(victim)
    result = _run(str(rec), "--root", str(tmp_path), "--output", str(link))
    assert result.returncode != 0
    assert victim.read_text(encoding="utf-8") == "important"


def test_a_self_referential_symlink_output_is_refused(tmp_path):
    rec = _setup(tmp_path)
    loop = tmp_path / "loop.html"
    loop.symlink_to(loop.name)
    result = _run(str(rec), "--root", str(tmp_path), "--output", str(loop))
    assert result.returncode == 2
    assert "symlink" in result.stderr


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="os.mkfifo does not exist on Windows")
def test_a_fifo_at_output_does_not_hang_on_a_malformed_record(tmp_path):
    """_discard must not open() a non-regular file: a FIFO at --output blocks forever
    on open('rb'). Reproduced: mkfifo out.html, then a malformed record with
    --output out.html never returned. A bounded subprocess timeout turns a hang
    into a clear test failure instead of stalling the suite."""
    rec = _setup(tmp_path, GOOD.replace("findings: none", ""))
    fifo = tmp_path / "out.html"
    os.mkfifo(fifo)
    try:
        result = subprocess.run(
            [sys.executable, str(TOOL), str(rec), "--root", str(tmp_path),
             "--output", str(fifo)],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("render_report.py hung opening a FIFO at --output via _discard")
    assert result.returncode != 0


def test_an_unrelated_valueerror_is_not_disguised_as_a_record_error(tmp_path, monkeypatch):
    """RecordError and ManifestError are both ValueError subclasses, so 'except
    (RecordError, ManifestError, ValueError)' was really a bare 'except ValueError':
    an unrelated ValueError raised by a bug in this tool's own pipeline (not in the
    adopter's record) would be caught, printed as if the record were malformed, and
    exit 2 -- disguising a bug in this tool as bad input. Force a plain ValueError
    out of classify() and confirm main() lets it propagate instead of swallowing it."""
    rr = _load_module()
    rec = _setup(tmp_path)

    def _boom(findings, sensitive_globs, root):
        raise ValueError("boom: an unrelated bug, not a malformed record")

    monkeypatch.setattr(rr, "classify", _boom)
    with pytest.raises(ValueError, match="boom"):
        rr.main([str(rec), "--root", str(tmp_path)])
