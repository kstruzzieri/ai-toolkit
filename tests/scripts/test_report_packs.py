from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT = REPO_ROOT / "starter" / "docs" / "ai" / "review" / "core-review.md"
PACKS = REPO_ROOT / "starter" / "docs" / "ai" / "task-packs"


def test_the_pilot_documents_the_report_record():
    text = PILOT.read_text(encoding="utf-8")
    assert "## Report record" in text
    assert "docs/ai/report-format.md" in text


def test_the_pilot_keeps_the_record_read_only_by_default():
    assert "only when asked" in PILOT.read_text(encoding="utf-8")


def test_the_pilot_states_that_the_verdict_is_not_accepted():
    assert "recorded and compared" in PILOT.read_text(encoding="utf-8")


def test_saved_records_are_validated_without_changing_the_review_to_pass():
    text = " ".join(PILOT.read_text().split())
    for phrase in [
        "When asked to save a record",
        "--validate",
        "before your final chat response",
        "correct the record syntax and rerun",
        "Do not remove real findings or blocking gaps",
        "Do not edit project files or configuration",
        "exit 1 with a printed derived verdict",
        "does not clear a required escalation",
        "Preserve and report verdict disagreements",
    ]:
        assert phrase in text, phrase


def test_saved_report_final_reply_repeats_the_literal_unreviewed_prefix():
    text = PILOT.read_text()
    final = text.partition("### Final chat response")[2]
    assert "After validation" in final
    assert "earlier review or progress message does not replace" in final
    assert "\nContext gaps: project data sensitivity unreviewed; kit safeguards apply\n" in final
    assert "<observed validation result and exit status>" in final


DEBUG_PACK = PACKS / "core" / "debug.md"
PLAN_PACK = PACKS / "advanced" / "plan-feature.md"
# A pack joins the report layer one at a time, deliberately, and by name. PACKS.md is the
# generated cheatsheet of every pack, so it carries each record pack's section too.
RECORD_PACKS = {DEBUG_PACK, PLAN_PACK, PACKS / "PACKS.md"}


def test_no_other_pack_was_touched():
    """Only ai-review, ai-debug and ai-plan-feature produce records. ai-debug and
    ai-plan-feature each have their own section and gate (report-format.md, Debug records
    and Plan records); every other pack still has no mapping to the record schema, so none
    documents one."""
    others = [p for p in PACKS.rglob("*.md")
              if "## Report record" in p.read_text(encoding="utf-8")
              and p not in RECORD_PACKS]
    assert others == [], f"report layer scope exceeded: {others}"


def test_the_debug_pack_documents_its_record():
    text = " ".join(DEBUG_PACK.read_text(encoding="utf-8").split())
    for phrase in [
        "## Report record",
        "docs/ai/report-format.md",
        "Debug records",
        "only when asked",
        "recorded and compared",
        "RULED OUT",
        "Never drop",
        "command-observed",
        "--validate",
        "Do not remove real findings or blocking gaps",
    ]:
        assert phrase in text, phrase


def test_the_plan_pack_documents_its_record():
    text = " ".join(PLAN_PACK.read_text(encoding="utf-8").split())
    for phrase in [
        "## Report record",
        "docs/ai/report-format.md",
        "Plan records",
        "only when asked",
        "recorded and compared",
        "`- blocking:` or `- non-blocking:`",
        "Never drop an Unknown",
        "never mark a blocking one non-blocking",
        "`unknowns: none`",
        "`- asserted:` line under `## Escalation`",
        "--validate",
        "Do not remove real findings or blocking gaps",
    ]:
        assert phrase in text, phrase


def test_every_record_workflow_says_what_a_command_line_holds():
    """In live plan runs `- command:` held prose about searches and results, which reads as
    a check that ran and cannot be copied and run. Runs often read only their own section
    of the guide, so each place a record workflow reads states the rule."""
    rule = ("A `- command:` line under `## Verification` holds exactly one command a reader "
            "can copy and run, and nothing else.")
    guide = (REPO_ROOT / "starter" / "docs" / "ai" / "report-format.md").read_text(encoding="utf-8")
    places = {
        "guide, Grammar": guide.split("## Grammar", 1)[1].split("\n## ", 1)[0],
        "guide, Debug records": guide.split("## Debug records", 1)[1].split("```text", 1)[0],
        "guide, Plan records": guide.split("## Plan records", 1)[1].split("```text", 1)[0],
        "review": PILOT.read_text(encoding="utf-8").split("## Report record", 1)[1],
        "debug pack": DEBUG_PACK.read_text(encoding="utf-8").split("## Report record", 1)[1],
        "plan pack": PLAN_PACK.read_text(encoding="utf-8").split("## Report record", 1)[1],
    }
    for name, text in places.items():
        assert rule in " ".join(text.split()), name
