import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

RECORD = """# Report: Invocation layer

workflow: ai-review
pack: docs/ai/review/core-review.md
target: branch feat/x (base main)
assistant: Claude Code / claude-opus-5
generated: 2026-07-26T14:32:00Z
ai_stated_verdict: REQUEST_CHANGES

## Context

loaded: docs/ai/PROJECT-CONTEXT.md

## Findings

### F1
severity: High
location: tools/generate_invocations.py:88
why_it_matters: Crashes with a bare KeyError so the adopter sees a traceback
  instead of the broken file name.
suggested_fix: Raise a named PackError including the path.
evidence: source-cited
excerpt: meta = yaml.safe_load(raw)

## Verification

- human: Read every finding against the actual code.
- command: uv run --frozen pytest -q

## Escalation

- asserted: Authorization cannot be checked from a diff alone.

## Next

- /ai-debug tools/generate_invocations.py:88
"""


def _load_module():
    path = REPO_ROOT / "starter" / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report", path)
    mod = importlib.util.module_from_spec(spec)
    # Required: @dataclass resolves string annotations (PEP 563) through
    # sys.modules[cls.__module__]. Without this the import raises AttributeError.
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


def _without_findings_body(text):
    return text.replace(text[text.index("## Findings"):text.index("## Verification")],
                        "## Findings\n\n")


def test_parses_header_findings_and_sections():
    rr = _load_module()
    rec = rr.parse_record(RECORD)
    assert rec.meta["workflow"] == "ai-review"
    assert rec.context_loaded == ["docs/ai/PROJECT-CONTEXT.md"]
    assert rec.context_missing == []
    f = rec.findings[0]
    assert (f.fid, f.severity, f.path, f.line) == ("F1", "High",
                                                   "tools/generate_invocations.py", 88)
    assert "broken file name." in f.why
    assert f.evidence == "source-cited"
    assert f.excerpt == "meta = yaml.safe_load(raw)"
    assert rec.verification == [
        ("human", "Read every finding against the actual code."),
        ("command", "uv run --frozen pytest -q"),
    ]
    assert rec.escalation_asserted == ["Authorization cannot be checked from a diff alone."]
    assert rec.next_moves == ["/ai-debug tools/generate_invocations.py:88"]


def test_truncation_after_the_header_is_rejected_not_approved():
    """The v2 parser returned zero findings here and derived APPROVE."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="missing required section"):
        rr.parse_record(RECORD.split("## Context")[0])


def test_misspelled_section_heading_is_rejected():
    """v2 accepted '## Findigns' with prose and derived APPROVE from zero findings."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="unknown section"):
        rr.parse_record(RECORD.replace("## Findings", "## Findigns"))


def test_empty_findings_section_is_an_error_not_an_approval():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="findings: none"):
        rr.parse_record(_without_findings_body(RECORD))


def test_explicit_no_findings_sentinel_is_accepted():
    rr = _load_module()
    rec = rr.parse_record(_without_findings_body(RECORD).replace(
        "## Findings\n\n", "## Findings\n\nfindings: none\n\n"))
    assert rec.findings == []
    assert rec.no_findings_declared is True


def test_duplicate_finding_ids_are_rejected():
    rr = _load_module()
    block = RECORD[RECORD.index("### F1"):RECORD.index("## Verification")]
    with pytest.raises(rr.RecordError, match="duplicate finding id"):
        rr.parse_record(RECORD.replace(block, block + block))


def test_duplicate_keys_within_a_finding_are_rejected():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="duplicate key"):
        rr.parse_record(RECORD.replace("severity: High", "severity: High\nseverity: Low"))


def test_empty_values_are_rejected():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="empty value"):
        rr.parse_record(RECORD.replace(
            "suggested_fix: Raise a named PackError including the path.", "suggested_fix:"))


def test_missing_required_header_key_is_rejected():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="ai_stated_verdict"):
        rr.parse_record(RECORD.replace("ai_stated_verdict: REQUEST_CHANGES\n", ""))


def test_bad_severity_names_the_line():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="line 17"):
        rr.parse_record(RECORD.replace("severity: High", "severity: Catastrophic"))


def test_source_cited_without_an_excerpt_is_rejected():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="requires an excerpt"):
        rr.parse_record(RECORD.replace("excerpt: meta = yaml.safe_load(raw)\n", ""))


@pytest.mark.parametrize("claimed",
                         ["source-matched", "current-checkout-excerpt-matched", "human-confirmed",
                          "withheld-sensitive"])
def test_a_record_may_not_claim_a_renderer_only_evidence_state(claimed):
    """Reproduced against v2: a record claiming source-matched for a nonexistent file
    survived verification untouched and rendered as a receipt."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="may not be claimed"):
        rr.parse_record(RECORD.replace("evidence: source-cited", f"evidence: {claimed}"))


def test_human_reference_cited_requires_a_reference():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="requires a reference"):
        rr.parse_record(RECORD.replace(
            "evidence: source-cited\nexcerpt: meta = yaml.safe_load(raw)",
            "evidence: human-reference-cited"))


@pytest.mark.parametrize("written", ["./tools/generate_invocations.py:88",
                                     "tools/./generate_invocations.py:88",
                                     "tools/x/../generate_invocations.py:88"])
def test_location_forms_normalise_to_one_repo_relative_path(written):
    rr = _load_module()
    rec = rr.parse_record(RECORD.replace("tools/generate_invocations.py:88", written))
    assert rec.findings[0].path == "tools/generate_invocations.py"


def test_absolute_and_escaping_locations_are_rejected():
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="repo-relative"):
        rr.parse_record(RECORD.replace("location: tools/generate_invocations.py:88",
                                       "location: /etc/passwd:1"))
    with pytest.raises(rr.RecordError, match="escapes the repository"):
        rr.parse_record(RECORD.replace("location: tools/generate_invocations.py:88",
                                       "location: ../../../etc/passwd:1"))


def _with_screenshot(path):
    return RECORD.replace("excerpt: meta = yaml.safe_load(raw)",
                          f"excerpt: meta = yaml.safe_load(raw)\nscreenshot: {path}")


SHOT = "docs/ai/state/reports/assets/f1.png"


def test_screenshot_path_is_parsed_and_normalised():
    rr = _load_module()
    rec = rr.parse_record(_with_screenshot(f"./{SHOT}"))
    assert rec.findings[0].screenshot == SHOT


def test_screenshot_is_optional():
    rr = _load_module()
    assert rr.parse_record(RECORD).findings[0].screenshot is None


def test_absolute_and_escaping_screenshot_paths_are_rejected():
    """The screenshot path is opened by the renderer, so it enters through the same
    normalisation gate as location - an absolute path would discard --root."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="repo-relative"):
        rr.parse_record(_with_screenshot("/etc/passwd"))
    with pytest.raises(rr.RecordError, match="escapes the repository"):
        rr.parse_record(_with_screenshot("../../secrets/x.png"))


@pytest.mark.parametrize("path", ["docs/design/mockup.png", "assets/f1.png",
                                  "docs/ai/state/reports/f1.png"])
def test_a_screenshot_outside_the_assets_directory_is_rejected(path):
    """A record naming an arbitrary in-repo image would have the renderer copy those
    bytes into a shareable page; only the review session's own capture directory
    is embeddable."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="must live under"):
        rr.parse_record(_with_screenshot(path))


def test_renderer_screenshot_state_keys_in_a_record_are_rejected():
    """screenshot_data and screenshot_note are renderer-assigned; a record writing
    them is carrying unknown keys and is rejected outright."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="unknown key 'screenshot_data'"):
        rr.parse_record(_with_screenshot(SHOT).replace(
            f"screenshot: {SHOT}", f"screenshot: {SHOT}\nscreenshot_data: data:text/html,x"))


def test_unknown_finding_key_is_rejected_naming_line_and_key():
    """A typo like 'screenshoot' parsed cleanly and dropped the value silently --
    the fail-visible note in the renderer never fired because the field was
    never populated. Unknown keys are an error at the parse boundary."""
    rr = _load_module()
    with pytest.raises(rr.RecordError, match="line 17: finding F1 has unknown key 'severty'"):
        rr.parse_record(RECORD.replace("severity: High", "severty: High"))
    with pytest.raises(rr.RecordError, match="unknown key 'screenshoot'"):
        rr.parse_record(RECORD.replace(
            "evidence: source-cited",
            f"evidence: source-cited\nscreenshoot: {SHOT}"))
