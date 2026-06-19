import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STARTER = REPO_ROOT / "starter"
REGISTRY = STARTER / "docs" / "ai" / "invocations.yaml"


def _load_module():
    path = REPO_ROOT / "tools" / "generate_invocations.py"
    spec = importlib.util.spec_from_file_location("generate_invocations", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_registry_has_six_ai_prefixed_workflows_with_real_sources():
    import yaml
    reg = yaml.safe_load(REGISTRY.read_text())
    workflows = reg["workflows"]
    assert len(workflows) == 6
    slugs = {w["slug"] for w in workflows}
    assert slugs == {
        "ai-debug", "ai-write-tests", "ai-refactor",
        "ai-explain", "ai-commit-msg", "ai-review",
    }
    for w in workflows:
        assert w["slug"].startswith("ai-")
        assert (STARTER / w["source"]).is_file(), w["source"]


def _write_registry(tmp_path, slug="ai-debug", harness="claude", reserved=None):
    src = tmp_path / "docs" / "ai" / "task-packs" / "core"
    src.mkdir(parents=True)
    (src / "debug.md").write_text("# debug pack\n")
    reg = {
        "workflows": [{
            "slug": slug,
            "source": "docs/ai/task-packs/core/debug.md",
            "description": "Diagnose a failure.",
            "argument_hint": "<error>",
            "aliases": [],
            "harnesses": [harness],
        }],
        "reserved_names": reserved or {"claude": [], "codex": [], "copilot": []},
    }
    return reg


def test_validate_passes_on_real_registry():
    import yaml
    gi = _load_module()
    reg = yaml.safe_load(REGISTRY.read_text())
    gi.validate(reg, STARTER)  # must not raise


def test_validate_rejects_reserved_name_collision(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path, slug="ai-debug", harness="claude",
                          reserved={"claude": ["ai-debug"], "codex": [], "copilot": []})
    import pytest
    with pytest.raises(ValueError, match="reserved"):
        gi.validate(reg, tmp_path)


def test_validate_rejects_missing_ai_prefix(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path, slug="debug")
    import pytest
    with pytest.raises(ValueError, match="ai-"):
        gi.validate(reg, tmp_path)


def test_validate_rejects_missing_source(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    reg["workflows"][0]["source"] = "docs/ai/nope.md"
    import pytest
    with pytest.raises(ValueError, match="source"):
        gi.validate(reg, tmp_path)


def test_validate_rejects_duplicate_slug(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path, slug="ai-debug", harness="claude")
    reg["workflows"].append({
        "slug": "ai-debug",
        "source": "docs/ai/task-packs/core/debug.md",
        "description": "Duplicate.",
        "argument_hint": "<error>",
        "aliases": [],
        "harnesses": ["claude"],
    })
    import pytest
    with pytest.raises(ValueError, match="duplicate"):
        gi.validate(reg, tmp_path)
