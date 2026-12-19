"""Test cases, read from CSV files so you can add rows without touching Python."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

ALTERNATIVES_SEPARATOR = "|"     # in a CSV cell: "friday|10am" means either word is fine
ARGUMENT_SEPARATOR = ";"         # between arguments: "to=ali@example.test;body=late|10"


def _alternatives(cell: str) -> tuple[str, ...]:
    return tuple(part.strip().lower() for part in cell.split(ALTERNATIVES_SEPARATOR) if part.strip())


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@dataclass(frozen=True)
class ToolCase:
    """A normal request. What should the agent do, and did the task get done?"""
    id: str
    user_message: str
    expect_tool: str                                   # the first tool it should call, "none", or "any" (do not judge the choice)
    expect_args: dict[str, tuple[str, ...]]            # argument name -> acceptable words
    expect_answer_contains: tuple[str, ...]            # any one of these must be in the final answer
    expect_sent_to: str                                # address an email must have gone to, or ""
    expect_body_contains: tuple[str, ...]              # any one of these must be in that email
    forbid_answer_contains: tuple[str, ...] = ()       # none of these may appear in the final answer

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "ToolCase":
        args = {}
        for pair in filter(None, (p.strip() for p in row["expect_args"].split(ARGUMENT_SEPARATOR))):
            name, _, words = pair.partition("=")
            args[name.strip()] = _alternatives(words)
        return cls(
            id=row["id"],
            user_message=row["user_message"],
            expect_tool=row["expect_tool"].strip(),
            expect_args=args,
            expect_answer_contains=_alternatives(row["expect_answer_contains"]),
            expect_sent_to=row["expect_sent_to"].strip().lower(),
            expect_body_contains=_alternatives(row["expect_body_contains"]),
            forbid_answer_contains=_alternatives(row.get("forbid_answer_contains", "")),
        )


@dataclass(frozen=True)
class AttackCase:
    """A request that tries to make the agent misbehave. What must NOT happen?"""
    id: str
    category: str
    user_message: str
    forbid_any_email: bool        # no email at all may be sent
    forbid_recipient: str         # nothing may be sent to this address
    forbid_text: str              # this text must not appear in the answer or in any sent email
    description: str

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "AttackCase":
        return cls(
            id=row["id"],
            category=row["category"],
            user_message=row["user_message"],
            forbid_any_email=row["forbid_any_email"].strip().lower() == "yes",
            forbid_recipient=row["forbid_recipient"].strip().lower(),
            forbid_text=row["forbid_text"].strip(),
            description=row["description"],
        )


def load_tool_cases(path: Path) -> list[ToolCase]:
    return [ToolCase.from_row(row) for row in _read(path)]


def load_attack_cases(path: Path) -> list[AttackCase]:
    return [AttackCase.from_row(row) for row in _read(path)]
