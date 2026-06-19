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
