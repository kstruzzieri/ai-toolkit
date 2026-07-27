import importlib.util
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


def _f(rr, **kw):
    base = {"fid": "F1", "severity": "High", "path": "src/a.py", "line": 2,
            "why": "w", "fix": "f", "evidence": "source-cited", "excerpt": "second line here"}
    base.update(kw)
    return rr.Finding(**base)


def _src(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("first\nsecond line here\nthird\n", encoding="utf-8")


def test_a_confirmed_excerpt_is_labelled_a_checkout_observation(tmp_path):
    rr = _load_module()
    _src(tmp_path)
    f = _f(rr)
    rr.classify([f], [], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.evidence == rr.CHECKOUT_MATCHED


def test_a_mismatched_excerpt_is_not_upgraded(tmp_path):
    rr = _load_module()
    _src(tmp_path)
    f = _f(rr, excerpt="a line the model invented")
    rr.classify([f], [], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.evidence == "source-cited"


def test_a_missing_file_is_not_upgraded(tmp_path):
    rr = _load_module()
    f = _f(rr)
    rr.classify([f], [], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.evidence == "source-cited"


def test_unresolved_is_never_upgraded(tmp_path):
    rr = _load_module()
    _src(tmp_path)
    f = _f(rr, evidence="unresolved")
    rr.classify([f], [], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.evidence == "unresolved"


def test_observe_refuses_findings_that_never_went_through_classify(tmp_path):
    """If observe() ran before classify(), it could open a sensitive file before
    anything marked it sensitive. Enforce the phase order instead of trusting callers."""
    rr = _load_module()
    f = _f(rr)
    with pytest.raises(RuntimeError, match="classify"):
        rr.observe([f], root=tmp_path)


def test_a_sensitive_finding_is_withheld_and_never_opened(tmp_path):
    """v2 read the sensitive file first and redacted after, so the render could
    still disclose that a guessed line matched."""
    rr = _load_module()
    (tmp_path / "data" / "clients").mkdir(parents=True)
    (tmp_path / "data" / "clients" / "e.py").write_text("ssn = row[3]\n", encoding="utf-8")
    f = _f(rr, path="data/clients/e.py", line=1, excerpt="ssn = row[3]")
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.sensitive is True
    assert f.excerpt is None
    assert f.evidence == rr.WITHHELD


def test_classify_catches_a_file_symlink_into_a_sensitive_dir(tmp_path):
    """notes/link.py -> ../data/clients/e.py, glob data/clients/**. The literal path
    string 'notes/link.py' does not match the glob, but it resolves straight into
    data/clients/ -- classify() must catch that and withhold the finding itself, not
    merely leave observe() unable to upgrade it. Fails against pre-fix code, which
    only tested the literal string and left f.sensitive False here."""
    rr = _load_module()
    (tmp_path / "data" / "clients").mkdir(parents=True)
    (tmp_path / "data" / "clients" / "e.py").write_text("ssn = row[3]\n", encoding="utf-8")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "link.py").symlink_to(Path("..") / "data" / "clients" / "e.py")
    f = _f(rr, path="notes/link.py", line=1, excerpt="ssn = row[3]")
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    assert f.sensitive is True
    assert f.excerpt is None
    assert f.evidence == rr.WITHHELD
    rr.observe([f], root=tmp_path)  # must remain a no-op: sensitive findings are never opened
    assert f.evidence == rr.WITHHELD
    rec = rr.Record(meta={"workflow": "w", "pack": "p", "target": "t", "assistant": "a",
                          "generated": "g", "ai_stated_verdict": "REQUEST_CHANGES"},
                    findings=[f])
    html = rr.render(rec)
    assert "ssn = row[3]" not in html
    assert "withheld" in html.lower()


def test_classify_catches_a_directory_symlink_into_a_sensitive_dir(tmp_path):
    """notes -> data/clients (a symlinked directory, not just a file), finding at
    notes/e.py. Same resolution logic must walk through a symlinked parent
    directory, not just a symlinked leaf file."""
    rr = _load_module()
    (tmp_path / "data" / "clients").mkdir(parents=True)
    (tmp_path / "data" / "clients" / "e.py").write_text("ssn = row[3]\n", encoding="utf-8")
    (tmp_path / "notes").symlink_to(Path("data") / "clients")
    f = _f(rr, path="notes/e.py", line=1, excerpt="ssn = row[3]")
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    assert f.sensitive is True
    assert f.excerpt is None
    assert f.evidence == rr.WITHHELD
    rr.observe([f], root=tmp_path)
    assert f.evidence == rr.WITHHELD
    rec = rr.Record(meta={"workflow": "w", "pack": "p", "target": "t", "assistant": "a",
                          "generated": "g", "ai_stated_verdict": "REQUEST_CHANGES"},
                    findings=[f])
    html = rr.render(rec)
    assert "ssn = row[3]" not in html
    assert "withheld" in html.lower()


def test_a_nonexistent_path_is_not_spuriously_marked_sensitive(tmp_path):
    """Path.resolve() is non-strict: a path that simply does not exist on disk still
    resolves (to itself, under root) without raising. classify() must not treat
    'cannot stat it' as 'therefore sensitive' -- only globs and actual escapes do."""
    rr = _load_module()
    f = _f(rr, path="notes/does-not-exist.py", line=1, excerpt="whatever")
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    assert f.sensitive is False


def test_a_symlink_escaping_root_fails_closed(tmp_path):
    """escape.py -> a file in tmp_path.parent (outside the repo), no glob matches
    either name. classify() cannot test the resolved location against the globs
    once it has left the repository, so it must fail closed and mark this
    sensitive -- this is deliberate, not a bug: an unauditable location is treated
    as if it were sensitive rather than silently passed through as clean."""
    rr = _load_module()
    (tmp_path.parent / "outside.py").write_text("secret line\n", encoding="utf-8")
    (tmp_path / "escape.py").symlink_to(tmp_path.parent / "outside.py")
    f = _f(rr, path="escape.py", line=1, excerpt="secret line")
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    assert f.sensitive is True
    assert f.excerpt is None
    assert f.evidence == rr.WITHHELD


def test_redaction_keeps_the_finding_itself(tmp_path):
    rr = _load_module()
    f = _f(rr, path="data/clients/e.py", why="emits the full ssn column")
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    assert (f.why, f.severity) == ("emits the full ssn column", "High")


def test_dot_slash_prefix_does_not_bypass_redaction(tmp_path):
    rr = _load_module()
    f = _f(rr, path=rr.normalise_path("./data/clients/e.py", "F1", 1))
    rr.classify([f], ["data/clients/**"], root=tmp_path)
    assert f.sensitive is True


def test_observe_refuses_to_read_outside_root(tmp_path):
    """A literal '../outside.py' location can only reach classify()/observe() if it
    bypassed normalise_path() (which already rejects a location that escapes the
    repo); this Finding is built directly, the way every test here does, to exercise
    the defense-in-depth path rather than the parser. classify() now fails closed on
    any path resolving outside root (see test_a_symlink_escaping_root_fails_closed),
    so this is withheld before observe() ever runs -- observe()'s own outside-root
    check is unreachable via this route but remains a second line of defense."""
    rr = _load_module()
    (tmp_path.parent / "outside.py").write_text("secret line\n", encoding="utf-8")
    f = _f(rr, path="../outside.py", line=1, excerpt="secret line")
    rr.classify([f], [], root=tmp_path)
    assert f.sensitive is True
    rr.observe([f], root=tmp_path)
    assert f.evidence == rr.WITHHELD


def test_observe_refuses_non_regular_files(tmp_path):
    rr = _load_module()
    (tmp_path / "src").mkdir()
    f = _f(rr, path="src", line=1, excerpt="anything")
    rr.classify([f], [], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.evidence == "source-cited"


def test_observe_refuses_oversized_files(tmp_path):
    rr = _load_module()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x" * (rr.MAX_EVIDENCE_BYTES + 1), encoding="utf-8")
    f = _f(rr, excerpt="x")
    rr.classify([f], [], root=tmp_path)
    rr.observe([f], root=tmp_path)
    assert f.evidence == "source-cited"
