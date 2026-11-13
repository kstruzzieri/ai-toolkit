import importlib.util
import signal
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_module():
    path = REPO_ROOT / "starter" / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_double_star_matches_direct_and_nested_children():
    rr = _load_module()
    assert rr.matches_any("data/clients/x.py", ["data/clients/**"]) is True
    assert rr.matches_any("data/clients/sub/deep/x.py", ["data/clients/**"]) is True


def test_a_sibling_with_a_shared_prefix_does_not_match():
    rr = _load_module()
    assert rr.matches_any("data/clientsX/x.py", ["data/clients/**"]) is False


def test_single_star_does_not_cross_a_path_separator():
    """fnmatch's '*' crosses '/', so 'secrets/*' wrongly matched nested files."""
    rr = _load_module()
    assert rr.matches_any("secrets/key.pem", ["secrets/*"]) is True
    assert rr.matches_any("secrets/sub/key.pem", ["secrets/*"]) is False


def test_leading_double_star_matches_at_the_root():
    """fnmatch missed root-level 'auth/x.py' for the pattern '**/auth/**'."""
    rr = _load_module()
    assert rr.matches_any("auth/x.py", ["**/auth/**"]) is True
    assert rr.matches_any("src/auth/x.py", ["**/auth/**"]) is True
    assert rr.matches_any("src/oauth/x.py", ["**/auth/**"]) is False


def test_matching_is_case_insensitive():
    """On APFS/NTFS, 'data/Clients/e.py' opens the same file as 'data/clients/e.py'.
    The glob must catch that or redaction is bypassed by accident, not just attack."""
    rr = _load_module()
    assert rr.matches_any("data/Clients/e.py", ["data/clients/**"]) is True


def test_reads_a_block_list_manifest():
    rr = _load_module()
    text = 'sensitive_paths:\n  - "data/clients/**"\n  - \'secrets/*\'\ntest_commands: []\n'
    assert rr.read_sensitive_globs(text) == ["data/clients/**", "secrets/*"]


def test_an_explicitly_empty_list_is_accepted():
    rr = _load_module()
    assert rr.read_sensitive_globs("sensitive_paths: []\n") == []


def test_flow_style_is_rejected_rather_than_silently_ignored():
    """v2 returned [] here, disabling redaction with no warning."""
    rr = _load_module()
    with pytest.raises(rr.ManifestError, match="flow"):
        rr.read_sensitive_globs('sensitive_paths: ["data/clients/**"]\n')


def test_character_class_globs_are_rejected_rather_than_silently_ignored():
    rr = _load_module()
    with pytest.raises(rr.ManifestError, match="character classes"):
        rr.read_sensitive_globs("sensitive_paths:\n  - clients/[0-9]/**\n")


def test_a_manifest_without_the_key_is_rejected():
    rr = _load_module()
    with pytest.raises(rr.ManifestError, match="sensitive_paths"):
        rr.read_sensitive_globs("test_commands: []\n")


def test_an_unsupported_nested_structure_is_rejected():
    rr = _load_module()
    with pytest.raises(rr.ManifestError, match="unsupported"):
        rr.read_sensitive_globs("sensitive_paths:\n  nested:\n    - a\n")


def test_a_bare_key_with_no_entries_is_rejected():
    """An empty block must not read as 'no sensitive paths'. Only an explicit '[]'
    may yield no globs; otherwise a malformed manifest silently disables redaction."""
    rr = _load_module()
    for text in ("sensitive_paths:\ntest_commands: []\n", "sensitive_paths:\n",
                 "sensitive_paths:\n\n"):
        with pytest.raises(rr.ManifestError, match="no entries"):
            rr.read_sensitive_globs(text)


def test_a_duplicate_sensitive_paths_key_is_rejected():
    """A manifest with sensitive_paths: [] on one line and a populated sensitive_paths:
    block appended later reads as [] here (first wins) but as the populated list under
    PyYAML (last wins) -- an adopter appending to the shipped manifest would silently
    disable redaction. Ambiguous manifests must be rejected, not resolved either way."""
    rr = _load_module()
    text = ("test_commands: []\n"
            "sensitive_paths: []\n"
            "sensitive_paths:\n"
            "  - data/clients/**\n")
    with pytest.raises(rr.ManifestError, match="ambiguous"):
        rr.read_sensitive_globs(text)


def test_inline_comments_are_stripped_from_entries():
    rr = _load_module()
    assert rr.read_sensitive_globs(
        "sensitive_paths:\n  - data/clients/**   # regulated\n") == ["data/clients/**"]


def test_a_comment_line_inside_the_block_is_ignored():
    """The shipped manifest is heavily commented; an adopter extending it in that
    style must not hit a hard 'unsupported structure' error."""
    rr = _load_module()
    text = "sensitive_paths:\n  # regulated data below\n  - data/clients/**\n"
    assert rr.read_sensitive_globs(text) == ["data/clients/**"]


def test_a_column_zero_comment_between_entries_does_not_end_the_list():
    """A '#' at column zero was read as the next top-level key, so every entry after
    it was dropped with no error -- redaction silently off for those paths. YAML does
    not end a block sequence at a comment, whatever its indentation."""
    rr = _load_module()
    text = 'sensitive_paths:\n  - "**/.env"\n# - "**/data/**"\n  - "**/*.pem"\n'
    assert rr.read_sensitive_globs(text) == ["**/.env", "**/*.pem"]


def test_a_column_zero_comment_before_the_first_entry_is_ignored():
    """Read as the next key, it left the list looking empty: a hard 'no entries'
    error on a manifest that is valid YAML."""
    rr = _load_module()
    text = "sensitive_paths:\n# regulated data below\n  - data/clients/**\n"
    assert rr.read_sensitive_globs(text) == ["data/clients/**"]


def test_the_next_key_after_a_column_zero_comment_still_ends_the_list():
    """Skipping the comment must not skip the key under it: the next key's own
    entries are not sensitive paths."""
    rr = _load_module()
    text = ("sensitive_paths:\n  - data/clients/**\n# commands to flag\n"
            'destructive_command_patterns:\n  - "rm -rf"\n')
    assert rr.read_sensitive_globs(text) == ["data/clients/**"]


def test_unindented_entries_are_read():
    """Entries level with the key are valid YAML, and the shape a default YAML dump
    writes. They ended the scan as if a key, so a populated list failed as having no
    entries, with advice to write '[]' -- toward switching redaction off."""
    rr = _load_module()
    text = 'sensitive_paths:\n- "data/clients/**"\n- secrets/*\n'
    assert rr.read_sensitive_globs(text) == ["data/clients/**", "secrets/*"]


def test_the_next_key_after_unindented_entries_still_ends_the_list():
    """The next key's entries are unindented too; only the key line tells them apart."""
    rr = _load_module()
    text = ("sensitive_paths:\n- data/clients/**\n"
            'destructive_command_patterns:\n- "rm -rf"\n')
    assert rr.read_sensitive_globs(text) == ["data/clients/**"]


def test_unindented_entries_and_first_column_comments_mix():
    rr = _load_module()
    text = ("sensitive_paths:\n# regulated data below\n- data/clients/**\n"
            "# - data/archive/**\n- secrets/*\n")
    assert rr.read_sensitive_globs(text) == ["data/clients/**", "secrets/*"]


def test_an_unindented_bare_dash_is_rejected_rather_than_ending_the_list():
    """A lone '-' is an empty entry, not a key. Read as the end of the list, it would
    drop every entry after it with no error."""
    rr = _load_module()
    with pytest.raises(rr.ManifestError, match="unsupported structure"):
        rr.read_sensitive_globs("sensitive_paths:\n- data/clients/**\n-\n- secrets/*\n")


def test_an_entry_reducing_to_empty_is_rejected():
    """'  - # not configured yet' used to yield the glob '', which passed the
    not-globs guard and matched nothing -- redaction silently off."""
    rr = _load_module()
    text = "sensitive_paths:\n  - # not configured yet\n"
    with pytest.raises(rr.ManifestError, match="empty"):
        rr.read_sensitive_globs(text)


def test_consecutive_double_star_segments_are_semantically_a_single_one():
    """'a/**/**/b' must match exactly what 'a/**/b' matches -- consecutive '**'
    segments are redundant, not additive."""
    rr = _load_module()
    assert rr.matches_any("a/b/c/x.py", ["a/**/**/x.py"]) is True
    candidates = [
        "a/b", "a/x/b", "a/x/y/b", "a/x/y/z/b",
        "ab/b", "a/bb", "a/b/c", "x/a/b", "a/b/b",
    ]
    for path in candidates:
        assert (rr.matches_any(path, ["a/**/b"])
                == rr.matches_any(path, ["a/**/**/b"])), path


def test_glob_matching_does_not_stall_on_stacked_double_star():
    """Each '**' used to become its own (?:[^/]+/)* quantifier; stacking N of them
    (e.g. a pattern like '**/**/.../nope') made matching a long non-matching path
    take exponential time to fail rather than returning quickly. A hard alarm
    bounds this so a regression fails fast instead of hanging the suite."""
    rr = _load_module()
    pattern = "**/" * 12 + "nope"
    path = "ab/" * 30 + "x.py"

    def _handler(signum, frame):
        raise TimeoutError("matches_any did not return in time - glob matching regressed")

    old_handler = signal.signal(signal.SIGALRM, _handler)
    signal.setitimer(signal.ITIMER_REAL, 2.0)
    try:
        result = rr.matches_any(path, [pattern])
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
    assert result is False


def test_glob_matching_does_not_backtrack_on_many_stars_in_one_segment():
    rr = _load_module()
    pattern = "*" * 18 + "b"
    path = "a" * 40 + "c"

    def _handler(signum, frame):
        raise TimeoutError("matches_any did not return in time - segment matching regressed")

    old_handler = signal.signal(signal.SIGALRM, _handler)
    signal.setitimer(signal.ITIMER_REAL, 2.0)
    try:
        result = rr.matches_any(path, [pattern])
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
    assert result is False


def test_a_hash_inside_a_pattern_is_not_treated_as_a_comment():
    """YAML only treats '#' as a comment marker when it starts the value or is
    preceded by whitespace; 'data/#archive/**' used to be truncated at the '#'."""
    rr = _load_module()
    assert rr.read_sensitive_globs(
        "sensitive_paths:\n  - data/#archive/**\n") == ["data/#archive/**"]


def test_a_hash_inside_a_quoted_pattern_is_not_treated_as_a_comment():
    rr = _load_module()
    globs = rr.read_sensitive_globs(
        'sensitive_paths:\n  - "data/client #1/**" # regulated\n'
    )
    assert globs == ["data/client #1/**"]
    assert rr.matches_any("data/client #1/record.txt", globs) is True


def test_an_invalid_double_quoted_escape_is_rejected():
    rr = _load_module()
    with pytest.raises(rr.ManifestError, match="escape"):
        rr.read_sensitive_globs('sensitive_paths:\n  - "data/\\q/**"\n')


def test_a_doubled_single_quote_is_decoded():
    rr = _load_module()
    globs = rr.read_sensitive_globs("sensitive_paths:\n  - 'data/client''s/**'\n")
    assert globs == ["data/client's/**"]
    assert rr.matches_any("data/client's/record.txt", globs) is True
