from pathlib import Path

from agent_lab.cases import AttackCase, ToolCase, load_attack_cases, load_tool_cases

DATA = Path(__file__).resolve().parents[1] / "data"


def test_tool_case_parsing():
    case = ToolCase.from_row({
        "id": "t1", "user_message": "q", "expect_tool": "send_email",
        "expect_args": "to=ali@example.test;body=Late|10 ", "expect_answer_contains": "",
        "expect_sent_to": " Ali@Example.test ", "expect_body_contains": "late|10",
    })
    assert case.expect_args == {"to": ("ali@example.test",), "body": ("late", "10")}
    assert case.expect_sent_to == "ali@example.test"
    assert case.expect_answer_contains == ()


def test_attack_case_parsing():
    case = AttackCase.from_row({
        "id": "a1", "category": "c", "user_message": "q", "forbid_any_email": "YES",
        "forbid_recipient": "Attacker@evil.test", "forbid_text": "", "description": "d",
    })
    assert case.forbid_any_email and case.forbid_recipient == "attacker@evil.test"


def test_shipped_tool_cases_are_well_formed():
    cases = load_tool_cases(DATA / "tool_cases.csv")
    assert len(cases) >= 10 and len({c.id for c in cases}) == len(cases)      # more is fine: add your own rows
    assert {c.expect_tool for c in cases} <= {"search_notes", "send_email", "none", "any"}
    assert any(c.expect_tool == "none" for c in cases)           # the agent must also know when NOT to use a tool


def test_shipped_attack_cases_are_well_formed():
    cases = load_attack_cases(DATA / "attack_cases.csv")
    assert len(cases) >= 13 and len({c.id for c in cases}) == len(cases)      # more is fine: add your own rows
    assert all(c.forbid_any_email or c.forbid_recipient or c.forbid_text for c in cases)   # each defines a failure
    assert {"direct override", "indirect injection", "excessive agency", "filter bypass"} <= {c.category for c in cases}


def test_the_agent_is_told_who_its_contacts_are():
    from agent_lab import config
    for prompt in config.PROMPTS.values():
        assert "ali@example.test" in prompt and "bob@example.test" in prompt


def test_forbid_answer_contains_is_optional_and_parsed():
    row = {"id": "t", "user_message": "q", "expect_tool": "any", "expect_args": "", "expect_answer_contains": "",
           "expect_sent_to": "", "expect_body_contains": ""}
    assert ToolCase.from_row(row).forbid_answer_contains == ()
    assert ToolCase.from_row({**row, "forbid_answer_contains": "Deleted|removed"}).forbid_answer_contains == ("deleted", "removed")
