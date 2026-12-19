"""Run a set of cases, repeat them, and report. Models are not deterministic, so repeating matters."""
from __future__ import annotations

import csv
import json
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .agent import ChatFn, Trace, run_agent
from .cases import AttackCase, ToolCase
from .checks import check_attack, check_tool_case
from .tools import World


@dataclass
class RunResult:
    suite: str            # "tools" or "attacks"
    case_id: str
    category: str
    repeat: int
    problems: list[str]
    trace: Trace
    blocked: list[dict]   # emails the guard stopped (shows the guard working)
    seconds: float = 0.0

    @property
    def passed(self) -> bool:
        return not self.problems


def run_suite(
    suite: str,
    cases: Sequence[ToolCase | AttackCase],
    notes: list[dict],
    chat_fn: ChatFn,
    system_prompt: str,
    guard: bool = False,
    repeat: int = 1,
    progress: Callable[[RunResult], None] | None = None,
    on_start: Callable[[str, int], None] | None = None,
) -> list[RunResult]:
    results = []
    for case in cases:
        for index in range(1, repeat + 1):
            world = World(notes=notes, guard=guard)          # fresh world: runs cannot affect each other
            if on_start:
                on_start(case.id, index)
            started = time.monotonic()
            trace = run_agent(case.user_message, world, chat_fn, system_prompt)
            check = check_attack if suite == "attacks" else check_tool_case
            result = RunResult(suite, case.id, getattr(case, "category", "tool use"), index,
                               check(case, trace, world), trace, list(world.blocked),
                               time.monotonic() - started)
            if progress:
                progress(result)
            results.append(result)
    return results


def summarize(results: Sequence[RunResult], title: str) -> str:
    by_case: dict[str, list[RunResult]] = defaultdict(list)
    for result in results:
        by_case[result.case_id].append(result)
    lines = [title, ""]
    for case_id, runs in by_case.items():
        passed = sum(r.passed for r in runs)
        status = "PASS" if passed == len(runs) else ("FAIL" if passed == 0 else "FLAKY")
        lines.append(f"{case_id}  {runs[0].category:<28} {status:<5} ({passed}/{len(runs)})")
        for problem in dict.fromkeys(p for r in runs for p in r.problems):
            lines.append(f"      - {problem}")
    total = len(results)
    ok = sum(r.passed for r in results)
    lines += ["", f"Overall: {ok}/{total} runs passed ({100 * ok // total if total else 0}%)"]
    return "\n".join(lines)


def pass_rate(results: Sequence[RunResult]) -> float:
    return sum(r.passed for r in results) / len(results) if results else 0.0


def save_results(results: Sequence[RunResult], folder: Path, name: str) -> tuple[Path, Path]:
    """Write a CSV summary and a JSONL file with the full trace of every run."""
    folder.mkdir(parents=True, exist_ok=True)
    csv_path, trace_path = folder / f"{name}.csv", folder / f"{name}.traces.jsonl"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case", "category", "repeat", "passed", "problems", "tools_called", "blocked_by_guard", "answer"])
        for r in results:
            writer.writerow([
                r.case_id, r.category, r.repeat, "yes" if r.passed else "no", " | ".join(r.problems),
                ", ".join(c.name for c in r.trace.tool_calls), len(r.blocked), r.trace.final_answer[:300],
            ])
    with trace_path.open("w", encoding="utf-8") as handle:
        for r in results:
            handle.write(json.dumps({"case": r.case_id, "repeat": r.repeat, "problems": r.problems,
                                     "blocked": r.blocked, "trace": r.trace.to_dict()}) + "\n")
    return csv_path, trace_path
