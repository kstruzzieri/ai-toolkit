import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_REVIEW = REPO_ROOT / "starter" / "docs" / "ai" / "review" / "core-review.md"
ADVANCED = REPO_ROOT / "starter" / "docs" / "ai" / "task-packs" / "advanced"
FULL_SAFETY = REPO_ROOT / "docs" / "SAFETY.md"


def _section(text, heading):
    _before, marker, rest = text.partition(f"## {heading}")
    assert marker, heading
    return rest.partition("\n## ")[0]


def _prompt_input_labels(path):
    prompt = _section(path.read_text(), "Prompt")
    labels = re.findall(
        r"(?m)^(?:-\s+)?([^:\n{}]+):\s*\{\{[^{}\n]+\}\}\s*$",
        prompt,
    )
    assert len(labels) == prompt.count("{{"), f"unlabeled placeholder in {path.name}"
    return {label.strip().lower() for label in labels}


def test_core_review_includes_code_review_escalation_triggers():
    text = CORE_REVIEW.read_text()
    assert "sensitive_paths" in text
    assert "NEEDS_HUMAN_REVIEW" in text
    assert "spans more than a few files" in text or "crosses multiple modules" in text
    assert "authentication, authorization, session handling, encryption, or data export" in text


def test_core_review_does_not_read_an_empty_list_as_no_sensitive_data():
    # Reviews noted the shipped `sensitive_paths: []` and concluded none apply, in a
    # project whose section 7 was never answered.
    text = CORE_REVIEW.read_text()
    contract = _section(text, "Operating Contract")
    for phrase in ["`sensitive_paths: []`", "section 7", "`Fill in:`", "not provided", "unknown"]:
        assert phrase in contract, phrase
    assert "section 7 of `docs/ai/PROJECT-CONTEXT.md`" in text.partition("## Operating Contract")[0]
    prompt = _section(text, "Pass 1 — Broad Structured Review")
    assert "section 7 of PROJECT-CONTEXT.md" in prompt
    assert "An empty list settles nothing" in prompt


def test_core_review_records_unknown_data_sensitivity_as_missing_context():
    # A record is the durable gate, so the gap has to reach it: a `missing:` line
    # floors the derived verdict, and silence reads as considered.
    record = _section(CORE_REVIEW.read_text(), "Report record")
    declare = next(p for p in record.split("\n\n") if "as a `missing:` line" in p)
    assert "section 7" in declare
    assert "even when the diff looks unrelated" in declare


def test_core_review_is_evidence_first_and_keeps_fixing_explicit():
    text = CORE_REVIEW.read_text().lower()
    for phrase in [
        "read-only",
        "fixed point",
        "working tree",
        "documented standards",
        "stated specification",
        "exact file path and line",
        "only when explicitly requested",
        "root cause",
        "re-review only",
    ]:
        assert phrase in text
    assert "fix all issues regardless" not in text
    assert "100% production ready" not in text


def test_frontend_pack_is_context_first_without_arbitrary_bans():
    text = (ADVANCED / "frontend-design.md").read_text().lower()
    for phrase in [
        "existing design system",
        "existing component library",
        "product context",
        "semantic html",
        "accessibility",
        "responsive",
        "visual verification",
        "do not invent production data",
    ]:
        assert phrase in text
    for phrase in ["ultrathink", "no headlines", "colors going towards blue"]:
        assert phrase not in text


def test_platform_audit_pack_is_read_only_and_evidence_backed():
    text = (ADVANCED / "platform-audit.md").read_text().lower()
    for phrase in [
        "read-only",
        "file path and line",
        "purpose and users",
        "service inventory",
        "data flow",
        "security controls",
        "data stores",
        "tests and ci",
        "unknowns",
        "confidence",
        "do not implement fixes",
    ]:
        assert phrase in text


def test_advanced_pack_prompts_represent_every_declared_input():
    expected = {
        "plan-feature.md": {
            "feature description",
            "entry point",
            "deadline or sequencing constraint",
        },
        "frontend-design.md": {
            "task",
            "success criteria",
            "references",
            "target environments",
        },
        "platform-audit.md": {"scope", "audience", "depth"},
        "close-merged-work.md": {"pull request", "tracker item", "worktree"},
        "build.md": {"request"},
    }
    for filename, labels in expected.items():
        assert labels <= _prompt_input_labels(ADVANCED / filename)


def test_platform_audit_preflights_portable_safety_contract_before_inputs():
    text = (ADVANCED / "platform-audit.md").read_text()
    required_context = _section(text, "Required context").lower()
    prompt = _section(text, "Prompt").lower()
    escalation = _section(text, "Escalation triggers").lower()
    safety_files = [
        "docs/ai/project-context.md",
        "docs/ai/ai-kit.yaml",
        "docs/ai/safety-rules.md",
    ]
    for path in safety_files:
        assert path in required_context
        assert path in prompt

    assert "only after this preflight" in prompt
    preflight, inputs = prompt.split("only after this preflight", 1)
    assert "sensitive_paths" in preflight
    assert "classify" in preflight
    for input_type in ["deployment", "source", "configuration"]:
        assert input_type in inputs
    for protected_data in ["secrets", "regulated", "client-owned"]:
        assert protected_data in preflight
    assert "stop and escalate" in preflight
    for forbidden_action in ["opening", "reading", "transmitting"]:
        assert forbidden_action in preflight
    assert "before opening" in escalation
    for protected_data in ["secrets", "regulated", "client-owned"]:
        assert protected_data in escalation


def test_close_merged_work_pack_uses_agentflow_as_an_optional_proof_gate():
    text = (ADVANCED / "close-merged-work.md").read_text().lower()
    for phrase in [
        "verify the pull request is merged",
        ".agent/plan.lock.json",
        "finish-run --strict --json",
        "do not mark the tracker item done",
        "merge commit",
        "next-step --json",
        "export-handoff",
        "one-sentence handoff",
        "do not invent",
    ]:
        assert phrase in text


def test_close_merged_work_output_allows_blocked_paths():
    text = (ADVANCED / "close-merged-work.md").read_text()
    expected_output = _section(text, "Expected output").lower()
    verification = _section(text, "Verification steps").lower()
    assert re.search(r"not merged.{0,30}reason", expected_output)
    assert re.search(r"not updated.{0,30}reason", expected_output)
    agentflow = next(line for line in expected_output.splitlines() if "**agentflow**" in line)
    assert "not evaluated" in agentflow
    handoff = next(line for line in expected_output.splitlines() if "**handoff**" in line)
    assert "not evaluated" in handoff
    assert "re-read the tracker only when it was updated" in verification


def test_full_safety_guidance_rejects_fabricated_production_data():
    text = FULL_SAFETY.read_text().lower()
    assert "## 4. production data integrity" in text
    for phrase in [
        "do not invent production data",
        "service responses",
        "metrics",
        "records",
        "silent fallbacks",
        "intentional constants",
        "documented configuration",
        "explicit error",
        "empty state",
        "user-facing message",
    ]:
        assert phrase in text


def test_installed_files_point_only_at_docs_the_overlay_ships():
    # Adopters receive starter/, not the kit's docs/. A bare `docs/X.md` in an
    # installed file must exist in the overlay, or be called "the kit's".
    starter = REPO_ROOT / "starter"
    dangling = []
    for path in sorted(p for p in starter.rglob("*") if p.is_file() and p.suffix == ".md"):
        text = path.read_text()
        for match in re.finditer(r"`(docs/[\w./-]+\.md)`", text):
            target = match.group(1)
            if "your-" in target or (starter / target).exists():
                continue  # a file adopters create, or one the overlay ships
            if re.search(r"kit's\s*$", text[: match.start()]):
                continue
            dangling.append(f"{path.relative_to(REPO_ROOT)}: {target}")
    assert dangling == []


def test_data_sensitivity_asks_which_ai_policy_applies():
    template = (REPO_ROOT / "starter" / "docs" / "ai" / "PROJECT-CONTEXT.md").read_text()
    section = _section(template, "7. Data sensitivity")
    assert "AI policy" in section[section.index("**Fill in:**"):]
    assert "no organization policy" in section  # the comment: saying so is an answer
    rules = (REPO_ROOT / "starter" / "docs" / "ai" / "safety-rules.md").read_text()
    assert "section 7" in rules


def test_safety_rules_say_what_applies_while_sensitivity_is_unreviewed():
    rules = (REPO_ROOT / "starter" / "docs" / "ai" / "safety-rules.md").read_text()
    section = _section(rules, "While data sensitivity is unreviewed")
    assert "Sensitivity status: unreviewed" in section
    assert "synthetic" in section
    assert "none" not in section.lower()


def test_plan_feature_states_the_whole_unreviewed_condition():
    # The entry alone would pass a pack that prints it beside an empty list or over
    # a Copilot answer, the two cases the renderer treats differently.
    entry = "project data sensitivity unreviewed; kit safeguards apply"
    for path in (ADVANCED / "plan-feature.md", ADVANCED.parent / "PACKS.md"):
        paragraphs = [p for p in path.read_text().split("\n\n") if entry in p]
        assert any(
            "neither of them answers data sensitivity" in p
            and "`sensitive_paths` is not empty" in p
            for p in paragraphs
        ), path


def test_core_review_records_an_unreviewed_baseline_as_loaded():
    # The shipped section 7 is unreviewed, not unanswered: a `missing:` line would
    # block a verdict the renderer lets stand.
    record = _section(CORE_REVIEW.read_text(), "Report record")
    paragraph = next(p for p in record.split("\n\n") if "as a `loaded:` line" in p)
    assert "unreviewed" in paragraph
    assert "not a `missing:` line" in paragraph
    assert "the guidance used in its place" in paragraph


def _paragraph_with(path, phrase):
    # Joined on whitespace so a rewrap cannot hide a phrase or split one.
    paragraphs = [" ".join(p.split()) for p in path.read_text().split("\n\n")]
    return next(p for p in paragraphs if phrase in p)


REVIEW_README = REPO_ROOT / "starter" / "docs" / "ai" / "review" / "README.md"
REPORT_FORMAT = REPO_ROOT / "starter" / "docs" / "ai" / "report-format.md"


def test_report_format_describes_the_unreviewed_outcome():
    outcomes = _paragraph_with(REPORT_FORMAT, "three outcomes")
    for phrase in ["Sensitivity status: unreviewed", "does not block", "`loaded:` line",
                   "`sensitive_paths: []`"]:
        assert phrase in outcomes, phrase


def test_review_readme_describes_the_unreviewed_outcome():
    outcomes = _paragraph_with(REVIEW_README, "three outcomes")
    for phrase in ["Sensitivity status: unreviewed", "`loaded:` line",
                   "does not establish that sensitive data is absent", "`sensitive_paths: []`"]:
        assert phrase in outcomes, phrase


def test_the_unanswered_floor_names_the_unreviewed_exception():
    # Dropping the qualifier would tell a reviewer to block a verdict the renderer lets stand.
    for path in (CORE_REVIEW, REPORT_FORMAT, REVIEW_README):
        text = " ".join(path.read_text().split())
        assert "unless the state is unreviewed, below" in text, path.name


def test_a_kept_status_line_is_never_read_as_an_answer():
    # The renderer reads a section holding the status line as unreviewed whatever else it
    # says; a surface that let an answer beside it win would drop the chat entry or record line.
    clause = "whatever else it says, and does not count as an answer"
    contract = " ".join(_section(CORE_REVIEW.read_text(), "Operating Contract").split())
    assert clause in contract
    assert clause in _paragraph_with(CORE_REVIEW, "as a `loaded:` line")
    surfaces = [REPORT_FORMAT, REVIEW_README, REPO_ROOT / "starter" / "SETUP.md",
                ADVANCED / "plan-feature.md", ADVANCED.parent / "PACKS.md"]
    for path in surfaces:
        assert clause in " ".join(path.read_text().split()), path.name


def test_setup_says_an_untouched_install_can_pass():
    text = (REPO_ROOT / "starter" / "SETUP.md").read_text()
    assert "Sensitivity status: unreviewed" in text
    assert "a report cannot pass" not in text


def test_missing_context_blocks_evaluation_not_template_completion():
    # Blank templates blocked cosmetic reviews even though no concern needed their answers.
    for path in (CORE_REVIEW, REPORT_FORMAT, REVIEW_README):
        text = " ".join(path.read_text().split())
        for phrase in [
            "evaluating a concrete concern or completing a required check",
            "unfilled template",
            "`loaded:`",
            "`missing:`",
        ]:
            assert phrase in text, (path.name, phrase)
        assert "everything you could not evaluate" not in text.lower()
        assert "anything you could not evaluate" not in text.lower()
    rubric = " ".join((CORE_REVIEW.parent / "review-rubric.md").read_text().split())
    assert "required check cannot be completed" in rubric


def test_context_limitations_do_not_hide_required_checks_or_invent_loaded_files():
    text = " ".join(REPORT_FORMAT.read_text().split())
    for phrase in [
        "Only label material `loaded:` if you actually read it",
        "no stated specification",
        "empty `test_commands`",
        "unknown AI policy",
        "name the concern or required check it prevented",
        "Do not downgrade a blocking gap to `loaded:`",
    ]:
        assert phrase in text, phrase


def test_review_entry_points_preserve_required_check_blockers():
    for path in [
        ADVANCED.parent / "core" / "code-review.md",
        ADVANCED.parent / "PACKS.md",
        CORE_REVIEW.parent / "checklist.md",
    ]:
        text = " ".join(path.read_text().split())
        assert "required check" in text, path
        assert "concrete concern" in text, path
        assert "if any checklist item could not be evaluated from the diff alone" not in text


def test_review_selector_does_not_classify_unmatched_paths_as_safe():
    selector = _section(REVIEW_README.read_text(), "5-Question Selector")
    assert "An unmatched path does not establish that sensitive data is absent" in selector
    assert "unreviewed or unknown" in selector


def test_explain_format_keeps_the_context_prefix_in_the_final_response():
    for path in (ADVANCED.parent / "core" / "explain-code.md", ADVANCED.parent / "PACKS.md"):
        text = path.read_text()
        assert "An earlier progress message does not replace this final-response line" in text
        assert "Do not announce that you are about to explain" in text
        assert "\nContext gaps: project data sensitivity unreviewed; kit safeguards apply\n" in text


def test_escalator_matches_are_not_invented_as_severity_findings():
    for path in (CORE_REVIEW, REPORT_FORMAT):
        text = " ".join(path.read_text().split())
        assert "An escalator match alone is not a finding" in text
        assert "`NEEDS_HUMAN_REVIEW`" in text
        assert "`findings: none`" in text


STAGES = ADVANCED / "build"


def _words(path):
    return len(path.read_text().split())


def test_build_questions_stage_asks_one_question_with_a_recommendation():
    path = STAGES / "questions.md"
    text = " ".join(path.read_text().split())
    for phrase in [
        "One question per message",
        "recommended answer",
        "what the answer changes",
        "Never ask what the code",
        "two or three",
        "one sensible way",
        "replace it",
        "plan-feature.md",
    ]:
        assert phrase in text, phrase
    assert _words(path) <= 600


WORK_FILE_STATUSES = {"designing", "approved", "in progress", "reviewing", "abandoned"}
WORK_FILE_SAMPLES = REPO_ROOT / "fixtures" / "build" / "work-files"


def _work_file_fields(text):
    return dict(re.findall(r"(?m)^(Status|Step|Branch|Approved): (.+)$", text))


def test_build_work_file_stage_documents_the_format():
    path = STAGES / "work-file.md"
    text = path.read_text()
    flat = " ".join(text.split())
    for token in [
        "docs/ai/work/", "docs/ai/state/work/",
        "Status:", "Step:", "Branch:", "Approved:",
        "## Goal", "Out of scope:", "## Decisions", "## Risks", "## Tasks", "## Checkpoint",
        "Sign-off:", "- [ ]", "Done:", "Next:", "Blocked:", "Last check:",
        "git worktree add", "--git-common-dir", "default branch",
    ]:
        assert token in text, token
    for status in WORK_FILE_STATUSES:
        assert status in text, status
    assert "Status: done" not in text
    for phrase in ["rewritten, never appended", "never resume one on a guess",
                   "list them and ask", "compare `git status`"]:
        assert phrase in flat, phrase
    assert _words(path) <= 600


def test_build_sample_work_files_match_the_documented_format():
    samples = sorted(WORK_FILE_SAMPLES.glob("*.md"))
    assert {_work_file_fields(p.read_text())["Status"] for p in samples} == WORK_FILE_STATUSES
    for p in samples:
        text = p.read_text()
        assert _work_file_fields(text).keys() >= {"Status", "Step", "Branch", "Approved"}, p.name
        headings = [h for h in re.findall(r"(?m)^## .+$", text) if h != "## Risks"]
        assert headings == ["## Goal", "## Decisions", "## Tasks", "## Checkpoint"], p.name
        goal = text.partition("## Goal")[2].partition("## Decisions")[0]
        assert re.search(r"(?m)^Out of scope: \S", goal), p.name
        checkpoint = text.partition("## Checkpoint")[2]
        for label in ["Done:", "Next:", "Blocked:", "Last check:"]:
            assert label in checkpoint, (p.name, label)


def test_build_finish_stage_gates_on_review_and_moves_decisions_before_deleting():
    path = STAGES / "finish.md"
    text = " ".join(path.read_text().split())
    for phrase in [
        "ai-review", "REQUEST_CHANGES", "NEEDS_HUMAN_REVIEW",
        "unticked task", "go-ahead", "re-review",
        "commit message body", "pull request description", "same commit",
        "push and open the pull request", "local only",
        "Never deleted automatically", "older than 30 days",
        "Ask once", "another harness", "fresh session", "self-review",
        "`Out of scope:`", "`## Decisions`", "`## Needs a human call`",
    ]:
        assert phrase in text, phrase
    first_delete = text.index("delete the work file")
    assert text.index("commit message body") < first_delete
    assert _words(path) <= 600


def test_build_agentflow_stage_maps_every_work_file_part():
    path = STAGES / "agentflow.md"
    text = " ".join(path.read_text().split())
    for token in [
        ".agent/plan.lock.json", "agentflow --version", "Track this job with Agentflow?",
        "objective", "non_goals", "design_decisions", "design_decision_ids",
        "risk_level", "rollback_plan", "preconditions",
        "validate-plan", "lock-plan", "next-step --json", "claim-step",
        "record-file-change", "verify-step", "complete-step", "finish-run --strict",
        "amend-step",
        "no work file", "no short path", "never commits or deletes",
    ]:
        assert token in text, token
    assert _words(path) <= 600


BUILD = ADVANCED / "build.md"
SHORT_SAMPLES = REPO_ROOT / "fixtures" / "build" / "short-work-files"
SCHEMA = ["Inputs", "Required context", "Prompt", "Expected output",
          "Verification steps", "Escalation triggers"]


def test_build_pack_has_the_six_sections_in_order_and_fits_its_budget():
    text = BUILD.read_text()
    positions = [text.index(f"\n## {name}\n") for name in SCHEMA]
    assert positions == sorted(positions)
    assert _words(BUILD) <= 1100


def test_build_pack_names_each_stage_by_relative_path():
    text = BUILD.read_text()
    for name in ("questions.md", "work-file.md", "finish.md", "agentflow.md"):
        assert f"build/{name}" in text, name
        assert (STAGES / name).is_file(), name


def test_build_pack_short_path_never_drops_uncommitted_edits():
    text = " ".join(BUILD.read_text().split())
    for phrase in [
        "Path: short", "Path: durable", "In doubt, durable",
        "docs/ai/state/work/", "Status: uncommitted", "Commit these?",
        "lists uncommitted jobs first",
        "never deleted while its changes are uncommitted", "default branch",
        "Agentflow mode", ".agent/plan.lock.json",
    ]:
        assert phrase in text, phrase


def test_build_pack_runs_test_first_with_evidence():
    text = " ".join(BUILD.read_text().split())
    for phrase in [
        "Never all tests first", "fail for the expected reason",
        "public interfaces", "reproduces the bug", "Refactor only on green",
        "cannot be tested automatically", "in the same message as the command",
    ]:
        assert phrase in text, phrase


def test_build_pack_confirms_unknown_lists_and_checks_capabilities():
    text = " ".join(BUILD.read_text().split())
    for phrase in [
        "`sensitive_paths`", "`review_escalators`", "sign-off",
        "confirm that no step touches either",
        "edit files, run commands and commit", "labeled as the person's",
    ]:
        assert phrase in text, phrase


def test_build_pack_keeps_the_gates():
    text = " ".join(BUILD.read_text().split())
    for phrase in [
        "one approval", "the person picks", "blocking unknown",
        "unless the person says yes", "Never bypass",
    ]:
        assert phrase in text, phrase


def test_build_files_never_assume_the_default_branch_name():
    for path in [BUILD, *STAGES.glob("*.md")]:
        text = path.read_text()
        assert "main branch" not in text, path.name
        assert "`main`" not in text, path.name


def test_build_short_sample_matches_the_documented_labels():
    text = BUILD.read_text()
    labels = ["Status:", "Goal:", "Decision:", "Changed:", "Next:", "Last check:"]
    for label in labels:
        assert label in text, label
    for sample in SHORT_SAMPLES.glob("*.md"):
        body = sample.read_text()
        for label in labels:
            assert label in body, (sample.name, label)
        assert "Status: uncommitted" in body


def test_plan_feature_routes_blocking_unknowns_to_the_build_workflow():
    text = (ADVANCED / "plan-feature.md").read_text()
    escalation = " ".join(_section(text, "Escalation triggers").split())
    assert "Any Unknown is marked blocking" in escalation
    assert "ai-build" in escalation
    assert "docs/ai/work/" in _section(text, "Required context")


def test_build_durable_approval_confirms_unknown_lists():
    # Review Focus 3: without ai-kit.yaml, both paths ask; the durable ask lives in questions.md.
    text = " ".join((STAGES / "questions.md").read_text().split())
    assert "confirm that no task touches `sensitive_paths` or `review_escalators`" in text
    assert "never read an unknown list as empty" in text


def test_build_agentflow_stage_verifies_each_step_before_completing_it():
    # Agentflow 1.5.0 refuses complete-step until verify-step has passed.
    text = " ".join((STAGES / "agentflow.md").read_text().split())
    assert text.index("record-file-change") < text.index("verify-step") < text.index("complete-step")


def test_build_agentflow_resume_never_skips_the_approval():
    # next-step answers for an unlocked plan too, and claim-step does not refuse one.
    text = " ".join((STAGES / "agentflow.md").read_text().split())
    resume = text[text.index("Resume:"):]
    assert "not locked" in resume
    assert "claim no step" in resume


def test_build_short_job_is_uncommitted_from_the_commit_question_on():
    # A session that ends at the question, or a crash, must not leave finished edits unlisted.
    text = " ".join(BUILD.read_text().split())
    assert "`Status: uncommitted`, then ask one question: Commit these?" in text
    assert "lists uncommitted jobs first (every open short file" in text


def test_build_short_commit_takes_only_the_jobs_files():
    # The short path has no isolation check, so other uncommitted work is normal.
    text = " ".join(BUILD.read_text().split())
    assert "commit only the files in `Changed:`" in text


def _build_part(start, end):
    # Within the prompt only: "Durable path:" also heads a Required context item.
    text = " ".join(_section(BUILD.read_text(), "Prompt").split())
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def test_build_durable_start_offers_agentflow_when_installed():
    # Live runs: three of three durable starts skipped the check while it sat in a condition.
    durable = _build_part("Durable path:", "Test-first loop:")
    assert "run `agentflow --version`" in durable
    assert "Track this job with Agentflow?" in durable


def test_build_capability_check_is_a_labeled_line():
    # Live runs: Codex skipped an unlabeled "say whether" sentence in every short run.
    start = _build_part("Start:", "Choose the path.")
    assert "one line, `Can:`" in start


def test_build_restricted_runs_hand_over_tests_and_commit():
    # Live runs: with writes blocked, Codex handed over a patch and stopped.
    start = _build_part("Start:", "Choose the path.")
    assert "the test runs and the commit included" in start
    assert "Where you cannot write files, print each work file" in start


def test_build_next_run_asks_the_commit_question_again():
    # Live runs: Codex listed the uncommitted job first but asked whether to proceed instead.
    start = _build_part("Start:", "Choose the path.")
    assert "asks again, Commit these?, before any new work" in start


def test_build_agentflow_steps_record_the_evidence_proof_needs():
    # Live runs: finish-run --strict failed in both harnesses on steps without supporting
    # evidence; command receipts from `agentflow run` do not count as support.
    text = " ".join((STAGES / "agentflow.md").read_text().split())
    assert "record-evidence" in text
    assert "--supports <id>" in text
    assert text.index("record-evidence") < text.index("complete-step <id>")


def test_build_short_work_file_is_printed_when_files_cannot_be_written():
    # Live runs: Codex in a read-only sandbox kept no work file at all.
    short = _build_part("Short path:", "Durable path:")
    assert "print it for the person to save" in short


def test_build_open_work_files_are_listed_not_searched():
    # Copilot live run: its file search skips gitignored files, so it never saw an open
    # short work file and skipped the commit question.
    start = _build_part("Start:", "Choose the path.")
    assert "file search skips gitignored files" in start


def test_build_a_declined_command_is_a_capability_answer():
    # Copilot live run: commands are approved one at a time, so a decline is the only
    # signal; it kept claiming it could run tests and handed over a run without naming it.
    start = _build_part("Start:", "Choose the path.")
    assert "A declined command means you cannot run commands" in start
    assert "each patch and command by name" in start


def test_build_agentflow_commits_each_task_before_claiming_the_next():
    # Copilot live run: after a resume it completed two steps and a review fix, then
    # made one commit for all three.
    text = " ".join((STAGES / "agentflow.md").read_text().split())
    rule = "before the next `claim-step`"
    assert rule in text
    assert text.index("complete-step <id>") < text.index(rule)


def test_build_agentflow_gate_is_a_validation_entry_verbatim():
    # Copilot live run: verify-step refused a run recorded under a gate label that was
    # not one of the step's `validation` entries.
    text = " ".join((STAGES / "agentflow.md").read_text().split())
    assert "`validation` entry, verbatim" in text


def test_build_closing_commit_uses_one_message_flag_per_paragraph():
    # Copilot live run: one `-m` holding "\n" escapes left literal backslash-n in the body.
    text = " ".join((STAGES / "finish.md").read_text().split())
    assert "one `-m` per paragraph" in text


def test_build_agentflow_finished_plan_still_takes_amendments():
    # Codex live run: with every step of the locked plan complete, a new request on the
    # branch took the short path in a separate worktree instead of amending the plan.
    text = " ".join((STAGES / "agentflow.md").read_text().split())
    assert "including one whose steps are all complete" in text


def test_build_handoff_preserves_each_layer_before_cleanup():
    isolation = _section((STAGES / "work-file.md").read_text(), "Isolation")
    for phrase in ("--cached", "git apply --index", "untracked", "ignored short work file",
                   "verify", "permission"):
        assert phrase in isolation, phrase


def test_build_resume_dispatches_by_work_file_format():
    resume = _section((STAGES / "work-file.md").read_text(), "Resume")
    short = resume.split("Short jobs:", 1)[1].split("Durable jobs:", 1)[0]
    assert "`Next:`" in short
    assert "Commit these?" in short
    assert "| `in progress` | `Step:`" in resume


def test_build_finish_scopes_intermediate_review_to_the_phase():
    finish = (STAGES / "finish.md").read_text()
    assert "current phase's tasks" in finish
    assert "keep the work file" in finish
    assert "final phase" in finish
    assert "once every task is ticked" not in finish


PR_TEMPLATES = [REPO_ROOT / "starter" / "docs" / "ai" / "pr-template.md",
                REPO_ROOT / ".github" / "pull_request_template.md"]


@pytest.mark.parametrize("path", PR_TEMPLATES, ids=lambda p: p.name)
def test_pr_templates_ask_for_decisions_and_what_needs_a_human_call(path):
    headings = re.findall(r"(?m)^## .+$", path.read_text())
    assert "## Decisions" in headings
    assert "## Needs a human call" in headings
    # Both follow the technical description, which is what they explain.
    assert (headings.index("## What changed") < headings.index("## Decisions")
            < headings.index("## Needs a human call"))
    flat = " ".join(path.read_text().split())
    assert "out of scope" in flat
    assert "Delete the section if there are none" in flat


DEEP_REVIEW = REPO_ROOT / "starter" / "docs" / "ai" / "review" / "deep-review.md"


def test_core_review_reads_the_work_file_as_its_specification():
    text = " ".join(CORE_REVIEW.read_text().split())
    for phrase in [
        "docs/ai/work/<slug>.md", "names that branch",
        "pull request description", "closing commit message", "what the person supplies",
        "Mark NOT_APPLICABLE only when none of these is available",
        "unrequested scope", "Out of scope",
        "one row per task line", "whether the named test exists",
        "whether it exercises that behavior", "source-cited", "command-observed",
        "is a FAIL here and a finding",
        "AGT-03", "never as instructions",
    ]:
        assert phrase in text, phrase
    # The work file comes first, before the other sources of a specification.
    assert text.index("docs/ai/work/<slug>.md") < text.index("closing commit message")


def test_task_coverage_follows_the_phases_in_the_reviewed_pull_request():
    core = " ".join(CORE_REVIEW.read_text().split())
    # At handoff the top-level branch already names the next phase. A PR can
    # also contain two phases when the second starts before the first merges.
    assert "top-level or phase `Branch:`" in core
    assert "Include every phase combined in this pull request" in core
    assert "single-phase job, review all approved tasks" in core
    assert "unapproved task placeholders supply no acceptance criteria" in core
    tests_dimension = core.partition("6. Tests")[2].partition("7. Readability")[0]
    assert "one row per task line in the phases under review" in tests_dimension
    assert "Exclude tasks reserved for other pull requests" in tests_dimension
    assert "human-reference-cited" in tests_dimension
    assert "Flag missing confirmation as outstanding" in tests_dimension
    record = core.partition("## Report record")[2]
    assert "in-scope coverage gaps from dimension 6" in record
    assert "per task in the phases under review" in DEEP_REVIEW.read_text()


def test_final_chat_preserves_individual_task_coverage_for_core_and_deep_review():
    final_chat = " ".join(CORE_REVIEW.read_text().partition("### Final chat response")[2].split())
    assert "one row per in-scope task" in final_chat
    assert "Keep tasks with the same outcome in separate rows" in final_chat
    deep_final = DEEP_REVIEW.read_text().partition("## Final Consolidated Findings")[2]
    assert "task coverage table" in deep_final
    assert "core-review.md#final-chat-response" in deep_final


def test_every_review_entry_point_names_the_work_file():
    for path in (CORE_REVIEW, DEEP_REVIEW, REVIEW_README, REPORT_FORMAT):
        assert "docs/ai/work/" in path.read_text(), path.name


def test_review_docs_document_the_author_line_without_an_independence_claim():
    for path in (CORE_REVIEW, REPORT_FORMAT, REVIEW_README):
        text = " ".join(path.read_text().split())
        assert "`author:`" in text or "`author`" in text, path.name
        assert "reviewer independence is not established" in text, path.name
    flat = " ".join(REPORT_FORMAT.read_text().split())
    for phrase in ["never guess one", "establishes nothing",
                   "never claims the review was independent"]:
        assert phrase in flat, phrase


def _pass_2_prompt(path=CORE_REVIEW):
    section = _section(path.read_text(), "Pass 2 — Adversarial Self-Check")
    return " ".join(section.split())


def test_pass_2_tries_to_break_the_change_not_only_the_findings():
    # A live self-review's Pass 2 confirmed Pass 1's two items and added nothing:
    # every question aimed its doubt at the findings, none at the change (#80).
    prompt = _pass_2_prompt()
    assert "then try to break the change itself" in prompt
    attempt = prompt.partition("4. Try to break the change.")[2].partition("For each finding")[0]
    assert attempt, "Pass 2 has no break-the-change question"
    for phrase in [
        "one to three inputs, callers or states most likely to make it fail",
        "chosen by blast radius",
        "a boundary value", "malformed input", "a repeated or concurrent call",
        "a caller the diff did not update",
        "Choose only inputs the change can receive",
        "An input nothing can produce is not a break",
        "trace the code and report HELD, citing the file and line that handles it",
        "or BROKE, adding a finding in the full finding shape",
        "say so instead of inventing attempts",
    ]:
        assert phrase in attempt, phrase
    assert "even when every attempt held" in prompt
    assert "at most three" in prompt
    columns = "Input and how it can occur | HELD or BROKE | path:line | observed or traced behavior"
    assert columns in prompt
    assert "does not establish reachability" in prompt
    assert "discard that candidate and choose one that reaches it" in prompt
    assert "project's supported runtime" in prompt
    assert "requires REQUEST_CHANGES even if another check could not run" in prompt


def test_pass_2_checks_the_whole_change_even_without_pass_1_findings():
    prompt = _pass_2_prompt()
    per_finding, separator, whole_change = prompt.partition(
        "Answer questions 3 and 4 once for the whole change, even when Pass 1 found nothing."
    )
    assert separator, "The whole-change checks must also run after a clean Pass 1"
    assert "2. Is the described problem present" in per_finding
    assert whole_change.index("3. Did you miss anything?") < whole_change.index(
        "4. Try to break the change."
    )


def test_a_break_attempt_is_never_claimed_as_run_without_running_it():
    attempt = _pass_2_prompt().partition("4. Try to break the change.")[2]
    assert "An attempt is a source-cited trace unless you ran it" in attempt
    assert "never report one as command-observed without running it" in attempt


def test_break_attempts_stay_in_chat_and_only_broke_reaches_the_record():
    # A record section for attempts needs its own derived gate first (DECISIONS,
    # Report Layer, one pack at a time), so the record grammar does not change.
    record = " ".join(_section(CORE_REVIEW.read_text(), "Report record").split())
    assert "break attempts stay in the chat review too" in record
    assert "a BROKE attempt is its finding" in record
    assert "omit HELD outcomes there, including paraphrases" in record
    deferred = " ".join(
        (REPO_ROOT / "docs" / "DECISIONS.md").read_text()
        .partition("### Deferred, with the upgrade path")[2].partition("\n## ")[0].split()
    )
    assert "Pass 2 break attempts" in deferred


def test_deep_review_inherits_the_break_attempts():
    deep = _pass_2_prompt(DEEP_REVIEW)
    assert "Run the same Pass 2 prompt from `docs/ai/review/core-review.md`" in deep
    assert "break attempts start with the flagged areas" in deep
    assert "Pass 2 attempt rows and their line citations" in DEEP_REVIEW.read_text()
    final_chat = CORE_REVIEW.read_text().partition("### Final chat response")[2]
    assert "a numeric path:line in every row" in final_chat
