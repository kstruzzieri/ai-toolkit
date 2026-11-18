import importlib.util
import re
import shutil
import sys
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


def test_registry_has_eleven_ai_prefixed_workflows_with_real_sources():
    import yaml
    reg = yaml.safe_load(REGISTRY.read_text())
    workflows = reg["workflows"]
    assert len(workflows) == 11
    slugs = {w["slug"] for w in workflows}
    assert slugs == {
        "ai-debug", "ai-write-tests", "ai-refactor",
        "ai-explain", "ai-commit-msg", "ai-review",
        "ai-plan-feature", "ai-frontend", "ai-audit-platform",
        "ai-close-merged-work", "ai-build",
    }
    for w in workflows:
        assert w["slug"].startswith("ai-")
        assert (STARTER / w["source"]).is_file(), w["source"]


def test_advanced_argument_hints_represent_every_workflow_input():
    import yaml
    workflows = {
        workflow["slug"]: workflow
        for workflow in yaml.safe_load(REGISTRY.read_text())["workflows"]
    }
    expected = {
        "ai-plan-feature": (
            {"feature description", "entry point", "deadline or sequencing constraint"},
            set(),
        ),
        "ai-frontend": (
            {"task", "success criteria", "references", "target environments"},
            set(),
        ),
        "ai-audit-platform": ({"scope", "audience", "depth"}, set()),
        "ai-close-merged-work": (
            {"pull request", "worktree"},
            {"tracker item"},
        ),
        "ai-build": (set(), {"request"}),
    }
    for slug, (required, optional) in expected.items():
        tokens = re.findall(r"<([^>]+)>|\[([^\]]+)\]", workflows[slug]["argument_hint"])
        assert {value.strip().lower() for pair in tokens for value in pair if value} == required | optional
        assert {value.strip().lower() for _required, value in tokens if value} == optional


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


def _frontmatter(text):
    import yaml
    # Parse only the leading frontmatter block, bounded by its newline-delimited
    # '---' fences, so a body or value containing '---' cannot corrupt the parse.
    assert text.startswith("---\n")
    fm, _, _body = text[len("---\n"):].partition("\n---\n")
    return yaml.safe_load(fm)


def test_emit_writes_both_skill_surfaces_and_no_prompt_files(tmp_path):
    # VS Code's Local harness lists a prompt file and a skill of the same name as
    # two /ai-* entries; skills alone reach every harness (P1.1 finding 1).
    gi = _load_module()
    reg = _write_registry(tmp_path, harness="claude")
    reg["workflows"][0]["harnesses"] = ["claude", "codex", "copilot"]
    manifest = gi.emit(reg, tmp_path)
    claude = tmp_path / ".claude" / "skills" / "ai-debug" / "SKILL.md"
    agents = tmp_path / ".agents" / "skills" / "ai-debug" / "SKILL.md"
    assert set(manifest) == {claude, agents}
    assert not (tmp_path / ".github" / "prompts").exists()


def test_copilot_alone_still_gets_the_agents_skill(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path, harness="copilot")
    assert gi.emit(reg, tmp_path) == [tmp_path / ".agents" / "skills" / "ai-debug" / "SKILL.md"]


def test_cleanup_deletes_a_previously_generated_prompt_file(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    stale = tmp_path / ".github" / "prompts" / "ai-debug.prompt.md"
    stale.parent.mkdir(parents=True)
    stale.write_text(f"<!-- {gi.MARKER} -->\nstale\n")
    mine = tmp_path / ".github" / "prompts" / "mine.prompt.md"
    mine.write_text("hand written, no marker\n")

    removed = gi.cleanup_stale(tmp_path, gi.emit(reg, tmp_path))

    assert removed == [stale]
    assert mine.exists()


def test_emitted_artifacts_point_at_source_and_carry_marker(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    reg["workflows"][0]["harnesses"] = ["claude", "codex", "copilot"]
    gi.emit(reg, tmp_path)
    claude = (tmp_path / ".claude" / "skills" / "ai-debug" / "SKILL.md").read_text()
    claude_fm = _frontmatter(claude)
    assert claude_fm["name"] == "ai-debug"
    assert claude_fm["description"] == "Diagnose a failure."
    assert claude_fm["argument-hint"] == "<error>"
    assert "docs/ai/task-packs/core/debug.md" in claude
    assert gi.MARKER in claude
    codex = (tmp_path / ".agents" / "skills" / "ai-debug" / "SKILL.md").read_text()
    codex_fm = _frontmatter(codex)
    assert codex_fm == {"name": "ai-debug", "description": "Diagnose a failure."}
    assert "../../../docs/ai/task-packs/core/debug.md" in codex
    assert "From the current project root" in codex
    assert "docs/ai/PROJECT-CONTEXT.md" in codex


def test_every_harness_gets_the_same_missing_context_rule(tmp_path):
    # Copilot prompt files once shipped with no absent-file fallback while both
    # skills had one, so the same repository got different behavior per harness.
    gi = _load_module()
    reg = _write_registry(tmp_path)
    reg["workflows"][0]["harnesses"] = ["claude", "codex", "copilot"]
    for artifact in gi.emit(reg, tmp_path):
        text = artifact.read_text()
        assert "safety-rules.md) when present." in text or "safety-rules.md` when present." in text
        assert gi.MISSING_CONTEXT_RULE in text, artifact


def _gaps_paragraph(gi):
    return next(p for p in gi.MISSING_CONTEXT_RULE.split("\n\n") if "`Context gaps:`" in p)


def test_the_context_gaps_line_does_not_depend_on_a_file_being_absent():
    # It once followed "Where any is absent, ...", so a run that found all three
    # files could read it as not applying.
    gaps = _gaps_paragraph(_load_module())
    assert "Where any is absent" not in gaps
    assert gaps.startswith("Whether or not those files are present")


def test_the_context_gaps_line_sits_above_the_workflow_format():
    # Making it unconditional was not enough. Live runs of claude-haiku-4.5 still
    # followed a pack's fixed sections exactly and dropped a line the pack omits.
    gaps = _gaps_paragraph(_load_module())
    assert "open your answer with one `Context gaps:` line" in gaps
    assert "above the workflow's own output format" in gaps


def test_an_unfilled_section_and_an_empty_list_leave_data_sensitivity_unknown():
    # A file holding only its prompt looks supplied, and the explain pack asks for
    # sections 1-2 only, so without this a literal reader finds no gap to state. The
    # required wording of the line stops a run reporting "confirmed as none".
    gaps = _gaps_paragraph(_load_module())
    for phrase in [
        "Every workflow needs the project's data sensitivity",
        "`Fill in:`",
        "`sensitive_paths: []`",
        'neither means "none"',
        "`PROJECT-CONTEXT.md` section 7",
        "the guidance used in its place",
        "says none exists",
        "the line must say data sensitivity is unknown, never that none apply",
    ]:
        assert phrase in gaps, phrase


def test_code_inspection_cannot_classify_runtime_inputs_as_not_sensitive():
    gaps = _gaps_paragraph(_load_module())
    assert "This includes claims about the reviewed function or diff" in gaps
    assert "code inspection alone cannot classify runtime inputs" in gaps


def test_record_context_routing_does_not_drop_the_chat_opening_line():
    gaps = _gaps_paragraph(_load_module())
    assert "the chat answer still opens with the line" in gaps


def test_the_unreviewed_entry_must_be_copied_verbatim():
    gaps = _gaps_paragraph(_load_module())
    assert "Copy that entry verbatim, including its semicolon; do not paraphrase it" in gaps


def test_the_unreviewed_prefix_is_a_literal_final_response_template():
    rule = _load_module().MISSING_CONTEXT_RULE
    assert "\nContext gaps: project data sensitivity unreviewed; kit safeguards apply\n" in rule
    assert "Tool narration and intermediate messages do not satisfy this requirement" in rule
    assert "report-save summary" in rule


def test_the_workflow_source_is_read_after_the_context_rules(tmp_path):
    # Named first, it was skipped in live runs once the rules below it grew, and the
    # answer lost the pack's format. Naming it last keeps it the next step.
    gi = _load_module()
    reg = _write_registry(tmp_path)
    reg["workflows"][0]["harnesses"] = ["claude", "codex", "copilot"]
    for artifact in gi.emit(reg, tmp_path):
        text = artifact.read_text()
        assert text.index("`Context gaps:`") < text.index("[the workflow source]"), artifact
        assert "and follow it exactly, below that line." in text, artifact


def test_the_placeholder_the_rule_names_stays_in_the_section_7_templates():
    # The rule recognises an unanswered section by this prompt, so rewording it in a
    # template would turn the check off without failing anything else.
    for template, heading in [
        (STARTER / "docs" / "ai" / "PROJECT-CONTEXT.md", "## 7. Data sensitivity"),
        (STARTER / ".github" / "copilot-instructions.md", "## Data sensitivity"),
    ]:
        section = template.read_text().partition(heading)[2].partition("\n## ")[0]
        assert "**Fill in:**" in section, template


def test_the_section_7_prompt_cannot_be_read_back_as_an_answer():
    # The prompt once said `state "none."` beside `sensitive_paths: []`. On a project
    # with every section unfilled, runs reported "Data sensitivity is confirmed as none".
    text = (STARTER / "docs" / "ai" / "PROJECT-CONTEXT.md").read_text()
    section = text.partition("## 7. Data sensitivity")[2].partition("\n## ")[0]
    prompt = section[section.index("**Fill in:**"):]
    assert "none" not in prompt.lower()
    assert "`sensitive_paths`" in prompt
    for template, heading in SECTION_7_TEMPLATES:
        whole = template.read_text().partition(heading)[2].partition("\n## ")[0]
        assert "none" not in whole.lower(), template


SECTION_7_TEMPLATES = [
    (STARTER / "docs" / "ai" / "PROJECT-CONTEXT.md", "## 7. Data sensitivity"),
    (STARTER / ".github" / "copilot-instructions.md", "## Data sensitivity"),
]

SECTION_7_VISIBLE_BODY = {
    "PROJECT-CONTEXT.md": [
        "Sensitivity status: unreviewed",
        "> **Fill in:** What regulated or client data exists? Where does it live?",
        "> What must AI tools never access or reproduce?",
        "> Then list the matching paths in `docs/ai/ai-kit.yaml` `sensitive_paths`, or write "
        "here that this",
        "> project holds no such data.",
        "> Which AI policy applies to this project? Link it, or write here that the project "
        "has no",
        "> organization AI policy.",
        "> When this section is answered, delete the status line above and this prompt.",
    ],
    "copilot-instructions.md": [
        "Sensitivity status: unreviewed",
        "> **Fill in:** (copy/condense from PROJECT-CONTEXT.md section 7)",
        "> When this section is answered, delete the status line above and this prompt.",
    ],
}


def _load_renderer():
    path = STARTER / "tools" / "render_report.py"
    spec = importlib.util.spec_from_file_location("render_report_for_templates", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_report_for_templates"] = mod  # dataclasses look the module up
    spec.loader.exec_module(mod)
    return mod


def _installed(tmp_path, template):
    relative = template.relative_to(STARTER)
    target = tmp_path / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(template.read_text(), encoding="utf-8")
    return relative.as_posix()


def test_both_shipped_templates_read_as_unreviewed(tmp_path):
    rr = _load_renderer()
    for template, heading in SECTION_7_TEMPLATES:
        relative = _installed(tmp_path, template)
        assert rr._sensitivity_section_state(tmp_path, relative, heading, []) == "unreviewed"


def test_the_visible_body_of_shipped_section_7_is_the_status_line_and_the_prompt():
    for template, heading in SECTION_7_TEMPLATES:
        text = re.sub(r"<!--.*?-->", "", template.read_text(), flags=re.S)
        section = text.partition(heading)[2].partition("\n## ")[0]
        lines = [x for x in section.splitlines() if x.strip() and x.strip() != "---"]
        assert lines == SECTION_7_VISIBLE_BODY[template.name], template


def test_deleting_from_the_shipped_section_never_answers_it(tmp_path):
    rr = _load_renderer()
    for template, heading in SECTION_7_TEMPLATES:
        lines = template.read_text().splitlines()
        no_status = [x for x in lines if x != "Sensitivity status: unreviewed"]
        no_quotes = [x for x in no_status if not x.startswith(">")]
        for variant in (no_status, no_quotes):
            relative = template.relative_to(STARTER)
            (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / relative).write_text("\n".join(variant) + "\n", encoding="utf-8")
            state = rr._sensitivity_section_state(tmp_path, relative.as_posix(), heading, [])
            assert state == "unanswered", (template, len(variant))


def test_only_claude_skills_carry_the_arguments_placeholder(tmp_path):
    # Claude Code substitutes $ARGUMENTS. Codex and the Copilot CLI, which read
    # .agents/skills, passed "Inputs: $ARGUMENTS" to the model literally (P1.1).
    gi = _load_module()
    reg = _write_registry(tmp_path)
    reg["workflows"][0]["harnesses"] = ["claude", "codex", "copilot"]
    gi.emit(reg, tmp_path)
    claude = (tmp_path / ".claude" / "skills" / "ai-debug" / "SKILL.md").read_text()
    assert claude.endswith("Inputs: $ARGUMENTS\n")
    codex = (tmp_path / ".agents" / "skills" / "ai-debug" / "SKILL.md").read_text()
    assert "$ARGUMENTS" not in codex


def test_cleanup_removes_orphan_marker_files_and_empty_dirs(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    reg["workflows"][0]["harnesses"] = ["claude"]
    gi.emit(reg, tmp_path)
    # Simulate a removed workflow: an orphan skill carrying the marker.
    orphan = tmp_path / ".claude" / "skills" / "ai-old" / "SKILL.md"
    orphan.parent.mkdir(parents=True)
    orphan.write_text(f"<!-- {gi.MARKER} -->\nstale\n")
    # A hand-written file WITHOUT the marker must be preserved.
    keep = tmp_path / ".claude" / "skills" / "ai-mine" / "SKILL.md"
    keep.parent.mkdir(parents=True)
    keep.write_text("hand written, no marker\n")

    manifest = gi.emit(reg, tmp_path)
    removed = gi.cleanup_stale(tmp_path, manifest)

    assert not orphan.exists()
    assert not orphan.parent.exists()       # empty dir pruned
    assert keep.exists()                     # marker-less file preserved
    assert orphan in removed


def test_inject_index_is_idempotent(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    target = tmp_path / ".github" / "copilot-instructions.md"
    target.parent.mkdir(parents=True)
    target.write_text("# Copilot Instructions\n\nExisting content.\n")
    gi.inject_index(reg, tmp_path)
    gi.inject_index(reg, tmp_path)  # second run must not duplicate
    text = target.read_text()
    assert text.count(gi.INDEX_BEGIN) == 1
    assert text.count(gi.INDEX_END) == 1
    assert "/ai-debug" in text
    assert "Existing content." in text


def _copy_starter(tmp_path):
    dst = tmp_path / "starter"
    shutil.copytree(STARTER, dst)
    return dst


def test_full_pipeline_and_idempotent_in_tmp(tmp_path):
    gi = _load_module()
    root = _copy_starter(tmp_path)            # real registry + real source packs, isolated copy
    reg = gi.load_registry(root / "docs" / "ai" / "invocations.yaml")
    gi.validate(reg, root)
    manifest = gi.emit(reg, root)
    gi.cleanup_stale(root, manifest)
    gi.inject_index(reg, root)

    assert len(manifest) == 22                # 11 workflows x 2 skill roots
    assert (root / ".claude" / "skills" / "ai-build" / "SKILL.md").is_file()
    assert (root / ".agents" / "skills" / "ai-build" / "SKILL.md").is_file()
    assert (root / ".claude" / "skills" / "ai-review" / "SKILL.md").is_file()
    assert (root / ".agents" / "skills" / "ai-debug" / "SKILL.md").is_file()
    assert (root / ".agents" / "skills" / "ai-close-merged-work" / "SKILL.md").is_file()
    assert not any((root / ".github" / "prompts").glob("*"))

    snap ={p: p.read_bytes() for p in manifest}
    manifest2 = gi.emit(reg, root)            # second run: byte-identical
    gi.inject_index(reg, root)
    assert set(manifest) == set(manifest2)
    for p, b in snap.items():
        assert p.read_bytes() == b, f"{p} not idempotent"
    idx = (root / ".github" / "copilot-instructions.md").read_text()
    assert idx.count(gi.INDEX_BEGIN) == 1     # index not duplicated across runs


def test_inject_index_raises_on_corrupt_markers(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    target = tmp_path / ".github" / "copilot-instructions.md"
    target.parent.mkdir(parents=True)
    # A dangling BEGIN with no END is a corrupt state.
    target.write_text(f"# Copilot Instructions\n\n{gi.INDEX_BEGIN}\norphan\n")
    import pytest
    with pytest.raises(ValueError, match="markers"):
        gi.inject_index(reg, tmp_path)


def test_committed_artifacts_match_the_registry():
    # The drift guard. Every other test here runs in tmp_path, so a registry
    # edit committed without rerunning the generator leaves them all green.
    gi = _load_module()
    reg = gi.load_registry(REGISTRY)
    assert gi.check(reg) == 0, "run tools/generate_invocations.py and commit the result"


def test_check_catches_a_missing_copilot_index_target(tmp_path, monkeypatch, capsys):
    gi = _load_module()
    starter = _copy_starter(tmp_path)
    (starter / gi.INDEX_TARGET).unlink()
    monkeypatch.setattr(gi, "STARTER", starter)
    reg = gi.load_registry(starter / "docs" / "ai" / "invocations.yaml")

    assert gi.check(reg) == 1
    err = capsys.readouterr().err
    assert "missing, add it" in err
    assert str(gi.INDEX_TARGET) in err


def test_check_catches_a_registry_edit_that_was_never_regenerated(capsys):
    gi = _load_module()
    reg = gi.load_registry(REGISTRY)
    reg["workflows"][0]["description"] = "Edited in the registry, never regenerated."
    assert gi.check(reg) == 1
    err = capsys.readouterr().err
    assert "out of date" in err
    assert "generate_invocations.py" in err


def test_check_catches_an_artifact_with_no_registry_entry(capsys):
    gi = _load_module()
    reg = gi.load_registry(REGISTRY)
    dropped = reg["workflows"].pop()          # workflow removed from the registry...
    assert gi.check(reg) == 1                 # ...but its artifacts are still committed.
    err = capsys.readouterr().err
    assert "stale, delete it" in err
    assert dropped["slug"] in err


def test_validate_rejects_missing_description(tmp_path):
    gi = _load_module()
    reg = _write_registry(tmp_path)
    del reg["workflows"][0]["description"]
    import pytest
    with pytest.raises(ValueError, match="description"):
        gi.validate(reg, tmp_path)


def test_an_unreviewed_section_is_stated_and_never_read_as_clear():
    # The shipped section 7 holds a status line; the line must carry a fixed entry
    # and keep every phrase that stops "none" claims.
    gaps = _gaps_paragraph(_load_module())
    assert "`Sensitivity status: unreviewed`" in gaps
    assert "`project data sensitivity unreviewed; kit safeguards apply`" in gaps
    for phrase in [
        "Every workflow needs the project's data sensitivity",
        "the guidance used in its place",
        "the line must say data sensitivity is unknown, never that none apply",
        # A kept status line beats any answer beside it, as in the renderer.
        "A section that still holds that status line is unreviewed, whatever else it says, "
        "and does not count as an answer",
        "the line carries, for data sensitivity, the entry",
        "Never say or imply that no sensitive data exists in a project whose section 7, or "
        "the guidance used in its place, does not answer it",
        "If either file, section 7 or the guidance used in its place, answers data "
        "sensitivity, add no data-sensitivity entry",
        "A status line beside an empty `sensitive_paths` settles nothing: data sensitivity "
        "is unknown",
    ]:
        assert phrase in gaps, phrase


def test_the_unreviewed_entry_needs_a_populated_list():
    # A status line beside `sensitive_paths: []` ships no safeguards, so it falls
    # through to unknown.
    gaps = _gaps_paragraph(_load_module())
    assert "and `sensitive_paths` is not empty" in gaps
