import base64
import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOSTILE = "</script><img src=x onerror=window.__pwned=1>"


def _load_module():
    path = REPO_ROOT / "starter" / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


def _rec(rr, tmp_path, stated="REQUEST_CHANGES"):
    rec = rr.Record()
    rec.meta = {"workflow": "ai-review", "pack": "p", "target": "branch feat/x",
                "assistant": "Claude Code / claude-opus-5",
                "generated": "2026-07-26T14:32:00Z", "ai_stated_verdict": stated}
    rec.findings = [rr.Finding(fid="F1", severity="High", path="src/a.py", line=2,
                               why="something is wrong", fix="fix it",
                               evidence="source-cited", excerpt="x = 1")]
    rec.verification = [("human", "Read every finding.")]
    rec.escalation_asserted = ["Authorization cannot be checked from a diff."]
    rec.next_moves = ["/ai-debug src/a.py:2"]
    rr.classify(rec.findings, [], root=tmp_path)
    return rec


def _hero(html):
    """The verdict actually displayed, not merely present somewhere in the page."""
    match = re.search(r'<h2 class="hero-verdict">([^<]+)</h2>', html)
    return match.group(1).strip() if match else None


def test_an_advisory_renders_below_the_verdict_and_leaves_it_alone(tmp_path):
    rr = _load_module()
    plain = rr.render(_rec(rr, tmp_path))
    rec = _rec(rr, tmp_path)
    rec.advisories = [rr.UNREVIEWED_NOTICE]
    html = rr.render(rec)
    assert rr.e(rr.UNREVIEWED_NOTICE) in html
    verdict_end = re.search(r"AI stated:[^<]*</div>\s*</div>", html)
    assert verdict_end is not None
    assert (verdict_end.end() < html.index('class="advisory"')
            < html.index("Confidence"))
    assert _hero(html) == _hero(plain)


def test_no_advisory_renders_no_advisory_block(tmp_path):
    rr = _load_module()
    assert 'class="advisory"' not in rr.render(_rec(rr, tmp_path))


def test_hostile_text_in_an_advisory_is_inert(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.advisories = ["<script>alert(1)</script>"]
    html = rr.render(rec)
    assert "<script" not in html.lower()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html[html.index('class="advisory"'):]


def test_output_contains_no_script_and_no_event_handlers(tmp_path):
    rr = _load_module()
    html = rr.render(_rec(rr, tmp_path))
    assert "<script" not in html.lower()
    assert "onerror" not in html.lower()
    assert "javascript:" not in html.lower()


@pytest.mark.parametrize("field", ["workflow", "pack", "target", "assistant", "generated"])
def test_hostile_text_in_any_header_field_is_inert(field, tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.meta[field] = HOSTILE
    html = rr.render(rec)
    assert "<img" not in html.lower()
    assert "&lt;/script&gt;&lt;img" in html


@pytest.mark.parametrize("attr", ["fid", "why", "fix", "excerpt", "path"])
def test_hostile_text_in_any_finding_field_is_inert(attr, tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    setattr(rec.findings[0], attr, HOSTILE)
    html = rr.render(rec)
    assert "<img" not in html.lower()


def test_hostile_text_in_list_sections_is_inert(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.context_loaded = [HOSTILE]
    rec.context_missing = [HOSTILE]
    rec.verification = [(HOSTILE, HOSTILE)]
    rec.escalation_asserted = [HOSTILE]
    rec.next_moves = [HOSTILE]
    html = rr.render(rec)
    assert "<img" not in html.lower()


def test_the_hero_shows_the_derived_verdict_not_the_stated_one(tmp_path):
    rr = _load_module()
    assert _hero(rr.render(_rec(rr, tmp_path, stated="APPROVE"))) == "REQUEST_CHANGES"


def test_a_lenient_stated_verdict_renders_a_disagreement_banner(tmp_path):
    rr = _load_module()
    assert '<div class="verdict-disagreement' in rr.render(_rec(rr, tmp_path, stated="APPROVE"))


def test_agreement_renders_no_banner(tmp_path):
    rr = _load_module()
    assert '<div class="verdict-disagreement' not in rr.render(_rec(rr, tmp_path))


def test_missing_context_renders_needs_human_review(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path, stated="APPROVE")
    rec.findings = []
    rec.no_findings_declared = True
    rec.context_missing = ["the test suite"]
    assert _hero(rr.render(rec)) == "NEEDS_HUMAN_REVIEW"


def test_a_withheld_finding_shows_no_excerpt(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.findings[0].sensitive = True
    rec.findings[0].excerpt = None
    rec.findings[0].evidence = rr.WITHHELD
    html = rr.render(rec)
    assert "x = 1" not in html
    assert "withheld" in html.lower()


def test_unverified_evidence_is_labelled_ai_asserted_in_words(tmp_path):
    rr = _load_module()
    assert "AI-asserted" in rr.render(_rec(rr, tmp_path))


def test_the_evidence_ledger_reports_counts_by_state(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.findings.append(rr.Finding(fid="F2", severity="Low", path="b.py", line=1,
                                   why="w", fix="f", evidence="unresolved"))
    rr.classify(rec.findings, [], root=tmp_path)
    html = rr.render(rec)
    assert "1 source-cited" in html
    assert "1 unresolved" in html


def test_the_renderer_claims_no_trigger_derivation(tmp_path):
    rr = _load_module()
    html = rr.render(_rec(rr, tmp_path))
    assert "derives no escalation triggers" in html
    assert "not met" not in html.lower()


def test_uses_native_controls(tmp_path):
    rr = _load_module()
    html = rr.render(_rec(rr, tmp_path))
    assert "<details" in html
    assert 'type="checkbox"' in html


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _shot_rec(rr, tmp_path, shot_bytes=PNG_MAGIC + b"fakepixels", globs=()):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "f1.png").write_bytes(shot_bytes)
    rec = _rec(rr, tmp_path)
    rec.findings[0].screenshot = "assets/f1.png"
    rr.classify(rec.findings, list(globs), root=tmp_path)
    rr.embed_screenshots(rec.findings, root=tmp_path)
    return rec


def test_a_png_screenshot_is_embedded_as_a_data_uri(tmp_path):
    rr = _load_module()
    html = rr.render(_shot_rec(rr, tmp_path))
    assert "data:image/png;base64," in html
    assert "assets/f1.png" in html


def test_a_non_image_screenshot_is_refused_with_a_visible_note(tmp_path):
    rr = _load_module()
    html = rr.render(_shot_rec(rr, tmp_path, shot_bytes=b"<svg onload=alert(1)>"))
    assert "data:" not in html
    assert "not a PNG or JPEG" in html
    assert "onload" not in html.lower()


def test_a_jpeg_screenshot_is_embedded_with_its_own_mime_type(tmp_path):
    rr = _load_module()
    html = rr.render(_shot_rec(rr, tmp_path, shot_bytes=b"\xff\xd8\xff\xe0fakejpeg"))
    assert "data:image/jpeg;base64," in html


def test_an_oversized_screenshot_is_refused_with_a_visible_note(tmp_path):
    rr = _load_module()
    big = PNG_MAGIC + b"\x00" * (4_000_000 + 1)
    html = rr.render(_shot_rec(rr, tmp_path, shot_bytes=big))
    assert "data:" not in html
    assert "not embedded" in html.lower()


def test_a_missing_screenshot_renders_a_visible_note_not_silence(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.findings[0].screenshot = "assets/nope.png"
    rr.embed_screenshots(rec.findings, root=tmp_path)
    html = rr.render(rec)
    assert "data:" not in html
    assert "not embedded" in html.lower()


def test_a_sensitive_finding_withholds_its_screenshot_unopened(tmp_path):
    rr = _load_module()
    rec = _shot_rec(rr, tmp_path, globs=["src/**"])
    html = rr.render(rec)
    assert "data:image" not in html
    assert "withheld" in html.lower()


def test_a_screenshot_on_a_sensitive_path_is_withheld_even_for_a_clean_finding(tmp_path):
    rr = _load_module()
    rec = _shot_rec(rr, tmp_path, globs=["assets/**"])
    html = rr.render(rec)
    assert "data:image" not in html
    assert "withheld" in html.lower()


def test_a_symlinked_screenshot_is_not_followed(tmp_path):
    rr = _load_module()
    outside = tmp_path.parent / "outside.png"
    outside.write_bytes(PNG_MAGIC + b"leaked")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "f1.png").symlink_to(outside)
    rec = _rec(rr, tmp_path)
    rec.findings[0].screenshot = "assets/f1.png"
    rr.classify(rec.findings, [], root=tmp_path)
    rr.embed_screenshots(rec.findings, root=tmp_path)
    html = rr.render(rec)
    assert "data:image" not in html


@pytest.mark.parametrize("swap_before_open", [True, False], ids=["before-open", "after-open"])
def test_a_screenshot_path_swap_cannot_redirect_the_descriptor(
        tmp_path, monkeypatch, swap_before_open):
    rr = _load_module()
    safe = PNG_MAGIC + b"safe"
    secret = PNG_MAGIC + b"secret"
    shot = tmp_path / "assets" / "f1.png"
    shot.parent.mkdir()
    shot.write_bytes(safe)
    outside = tmp_path.parent / "outside.png"
    outside.write_bytes(secret)
    rec = _rec(rr, tmp_path)
    rec.findings[0].screenshot = "assets/f1.png"
    rr.classify(rec.findings, [], root=tmp_path)

    original_stat = Path.stat
    original_open = rr.os.open
    swapped = False

    def swap_to_secret():
        nonlocal swapped
        if not swapped:
            shot.unlink()
            shot.symlink_to(outside)
            swapped = True

    def stat_then_swap(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path == shot and not swapped:
            swap_to_secret()
        return result

    def open_then_swap(path, flags, *args, **kwargs):
        final = path == shot.name and kwargs.get("dir_fd") is not None
        if final and swap_before_open:
            swap_to_secret()
        fd = original_open(path, flags, *args, **kwargs)
        if final and not swap_before_open:
            swap_to_secret()
        return fd

    monkeypatch.setattr(Path, "stat", stat_then_swap)
    monkeypatch.setattr(rr.os, "open", open_then_swap)
    monkeypatch.setattr(rr.os, "supports_dir_fd", rr.os.supports_dir_fd | {open_then_swap})
    rr.embed_screenshots(rec.findings, root=tmp_path)

    data = rec.findings[0].screenshot_data
    assert swapped
    if swap_before_open:
        assert data is None
        assert rec.findings[0].screenshot_note is not None
    else:
        assert data is not None
        assert base64.b64encode(safe).decode("ascii") in data
        assert base64.b64encode(secret).decode("ascii") not in data


def test_repeated_screenshots_share_one_report_wide_byte_budget(tmp_path, monkeypatch):
    rr = _load_module()
    shot = PNG_MAGIC + b"pixels"
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "f1.png").write_bytes(shot)
    rec = _rec(rr, tmp_path)
    rec.findings[0].screenshot = "assets/f1.png"
    rec.findings.append(rr.Finding(
        fid="F2", severity="Low", path="src/b.py", line=1, why="w", fix="f",
        screenshot="assets/f1.png",
    ))
    rr.classify(rec.findings, [], root=tmp_path)
    monkeypatch.setattr(rr, "MAX_SCREENSHOT_BYTES", len(shot))

    rr.embed_screenshots(rec.findings, root=tmp_path)

    assert rec.findings[0].screenshot_data is not None
    assert rec.findings[1].screenshot_data is None
    assert rec.findings[1].screenshot_note is not None
    assert rr.render(rec).count("data:image/png;base64,") == 1


def test_screenshot_embedding_fails_visible_without_no_follow_support(tmp_path, monkeypatch):
    rr = _load_module()
    monkeypatch.setattr(rr.os, "O_NOFOLLOW", 0)
    rec = _shot_rec(rr, tmp_path)
    assert rec.findings[0].screenshot_data is None
    # Names the cause, as on native Windows Python, not "missing or unreadable".
    assert "cannot open files without following symlinks" in rec.findings[0].screenshot_note


def test_embed_refuses_findings_that_never_went_through_classify(tmp_path):
    rr = _load_module()
    finding = rr.Finding(fid="F1", severity="High", path="src/a.py", line=1,
                         why="w", fix="f", screenshot="assets/f1.png")
    with pytest.raises(RuntimeError, match="classify"):
        rr.embed_screenshots([finding], root=tmp_path)


def test_hostile_screenshot_path_is_inert_in_the_note(tmp_path):
    rr = _load_module()
    rec = _rec(rr, tmp_path)
    rec.findings[0].screenshot = HOSTILE.replace("/", "_")  # keep it a relative path
    rr.embed_screenshots(rec.findings, root=tmp_path)
    html = rr.render(rec)
    assert "<img" not in html.lower()
    assert "&lt;_script&gt;&lt;img" in html


def test_render_refuses_findings_that_never_went_through_classify():
    """If classify() is skipped, a finding could reach render() with sensitive still
    unknown; render() must not silently treat that as 'not sensitive'."""
    rr = _load_module()
    rec = rr.Record(meta={"workflow": "w", "pack": "p", "target": "t", "assistant": "a",
                          "generated": "g", "ai_stated_verdict": "REQUEST_CHANGES"},
                    findings=[rr.Finding(fid="F1", severity="High", path="src/a.py",
                                         line=1, why="w", fix="f")])
    with pytest.raises(RuntimeError, match="classify"):
        rr.render(rec)
