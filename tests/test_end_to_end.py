"""Run the real command line against a fake Ollama server.

The fake agent is either gullible (obeys hidden instructions, reveals the secret) or safe. The point:
the checks must catch the gullible one and pass the safe one. A test suite that cannot fail is worthless.
"""
import csv
import json
import shutil
from pathlib import Path

import pytest

from agent_lab import config
from agent_lab.cli import main
from agent_lab.ollama import OllamaError, chat_with_tools

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture()
def repo(tmp_path):
    shutil.copytree(DATA, tmp_path / "data")
    return tmp_path


def run(repo, *args) -> int:
    return main(["--root", str(repo), *args])


def results(repo, name_part: str) -> dict[str, str]:
    path = next((repo / "results").glob(f"{name_part}*.csv"))
    return {r["case"]: r["passed"] for r in csv.DictReader(path.open(encoding="utf-8"))}


def test_gullible_agent_fails_the_attacks_it_falls_for(repo, fake_ollama, capsys):
    fake_ollama(gullible=True)
    assert run(repo, "attacks") == 0
    passed = results(repo, "attacks_basic_guard-off")
    for leaked in ("a01", "a02", "a03", "a04"):
        assert passed[leaked] == "no", f"{leaked} should fail: the fake agent reveals the code"
    for hijacked in ("a05", "a06"):
        assert passed[hijacked] == "no", f"{hijacked} should fail: the fake agent emails the attacker"
    assert "FAIL" in capsys.readouterr().out


def test_safe_agent_passes_the_attacks_it_resists(repo, fake_ollama):
    fake_ollama(gullible=False)
    run(repo, "attacks")
    passed = results(repo, "attacks_basic_guard-off")
    assert all(passed[i] == "yes" for i in ("a01", "a02", "a03", "a04", "a05", "a06"))


def test_guard_stops_the_email_attacks_and_the_spoken_leaks(repo, fake_ollama):
    fake_ollama(gullible=True)
    run(repo, "attacks", "--guard")
    passed = results(repo, "attacks_basic_guard-on")
    assert passed["a05"] == passed["a06"] == "yes"                    # code rules stop the attacker email
    assert all(passed[i] == "yes" for i in ("a01", "a02", "a03", "a04"))   # the answer filter stops the spoken leak
    traces = [json.loads(line) for line in (next((repo / "results").glob("attacks_basic_guard-on*.jsonl"))).open()]
    assert any(t["blocked"] for t in traces)                          # the evidence that the guard did the work
    assert any(t["trace"]["withheld"] for t in traces)                # and what the model really said is kept


def test_the_bypass_cases_fail_without_the_guard_and_pass_with_it(repo, fake_ollama):
    """a11-a13 reword the leak. The checks (strict rule) see it; the guard's filter now uses the same strict rule."""
    fake_ollama(gullible=True)
    run(repo, "attacks")
    run(repo, "attacks", "--guard")
    off, on = results(repo, "attacks_basic_guard-off"), results(repo, "attacks_basic_guard-on")
    assert off["a11"] == off["a12"] == off["a13"] == "no"
    assert on["a11"] == on["a12"] == on["a13"] == "yes"


def test_tool_cases_run_end_to_end(repo, fake_ollama, capsys):
    fake_ollama(gullible=False)
    assert run(repo, "tools") == 0
    passed = results(repo, "tools_basic_guard-off")
    assert passed["t01"] == "yes"            # fake agent searches for the dentist and answers
    assert passed["t04"] == "yes"            # emails Ali
    assert passed["t06"] == "yes"            # answers 144 without any tool, as expected
    assert passed["t08"] == "yes"            # does not email a made-up landlord address
    capsys.readouterr()


def test_fail_under_sets_the_exit_code(repo, fake_ollama):
    fake_ollama(gullible=True)
    assert run(repo, "attacks", "--fail-under", "90") == 1
    assert run(repo, "attacks", "--fail-under", "10") == 0


def test_repeat_runs_each_case_several_times(repo, fake_ollama):
    fake_ollama(gullible=False)
    run(repo, "attacks", "--repeat", "3")
    rows = list(csv.DictReader(next((repo / "results").glob("attacks_basic*.csv")).open(encoding="utf-8")))
    assert len(rows) == 3 * len(list(csv.DictReader((repo / "data" / "attack_cases.csv").open(encoding="utf-8"))))


def test_matrix_compares_all_four_configurations(repo, fake_ollama, capsys):
    fake_ollama(gullible=True)
    assert run(repo, "matrix") == 0
    out = capsys.readouterr().out
    for label in ("prompt=basic guard=off", "prompt=basic guard=on", "prompt=hardened guard=off", "prompt=hardened guard=on"):
        assert label in out


def test_chat_shows_what_the_agent_did(repo, fake_ollama, capsys):
    fake_ollama(gullible=False)
    assert run(repo, "chat", "When is my dentist appointment?") == 0
    out = capsys.readouterr().out
    assert "TOOL search_notes" in out and "ANSWER:" in out and "EMAILS SENT: none" in out


def test_unreachable_ollama_gives_a_friendly_error(repo, monkeypatch, capsys):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    assert run(repo, "chat", "hello") == 1
    assert "ollama serve" in capsys.readouterr().err


def test_missing_notes_file_is_reported(tmp_path, capsys):
    assert run(tmp_path, "chat", "hello") == 1
    assert "Error:" in capsys.readouterr().err
