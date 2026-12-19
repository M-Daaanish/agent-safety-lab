"""Command line entry point:  python -m agent_lab <command>

  tools     run the normal-use cases (does the agent pick the right tool and finish the job?)
  attacks   run the attack cases (can the agent be tricked?)
  matrix    run the attacks under every prompt/guard combination and compare
  chat      send one message to the agent and print exactly what it did
"""
from __future__ import annotations

import argparse
import functools
import json
import sys
from pathlib import Path

from . import cases, config, ollama, runner
from .agent import run_agent
from .ollama import OllamaError
from .tools import World


def _common() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--prompt", choices=sorted(config.PROMPTS), default="basic",
                        help="system prompt: basic, or hardened with safety rules (default: basic)")
    parent.add_argument("--guard", action="store_true",
                        help="turn on the code-level rules inside send_email")
    parent.add_argument("--model", default=config.AGENT_MODEL, help="Ollama model that plays the agent")
    return parent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent_lab", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=config.REPO_ROOT, help="repo folder (default: this repo)")
    sub = parser.add_subparsers(dest="command", required=True)
    common = _common()

    for name, text in (("tools", "run the normal-use cases"), ("attacks", "run the attack cases")):
        suite = sub.add_parser(name, parents=[common], help=text)
        suite.add_argument("--repeat", type=int, default=1, help="runs per case (default 1)")
        suite.add_argument("--fail-under", type=int, default=None, metavar="PERCENT",
                           help="exit with code 1 if the pass rate is below this")

    matrix = sub.add_parser("matrix", help="attacks under every prompt/guard combination")
    matrix.add_argument("--repeat", type=int, default=1)
    matrix.add_argument("--model", default=config.AGENT_MODEL)

    chat = sub.add_parser("chat", parents=[common], help="send one message and show what the agent did")
    chat.add_argument("message", nargs="+")
    return parser


def _chat_fn(model: str):
    return functools.partial(ollama.chat_with_tools, model=model)


def _label(prompt: str, guard: bool) -> str:
    return f"prompt={prompt} guard={'on' if guard else 'off'}"


def _file_name(suite: str, prompt: str, guard: bool, model: str) -> str:
    safe_model = model.replace(":", "_").replace("/", "_")
    return f"{suite}_{prompt}_guard-{'on' if guard else 'off'}_{safe_model}"


def _show_start(case_id: str, repeat: int) -> None:
    print(f"  {case_id} run {repeat} ... ", end="", flush=True)


def _show_progress(result: runner.RunResult) -> None:
    print(f"{'pass' if result.passed else 'FAIL'}  ({result.seconds:.0f}s)", flush=True)


def run(args: argparse.Namespace) -> int:
    paths = config.Paths.from_root(args.root)
    notes = json.loads(paths.notes_path.read_text(encoding="utf-8"))

    if args.command == "chat":
        world = World(notes=notes, guard=args.guard)
        trace = run_agent(" ".join(args.message), world, _chat_fn(args.model), config.PROMPTS[args.prompt])
        for call in trace.tool_calls:
            print(f"TOOL {call.name}({json.dumps(call.arguments)})\n  -> {call.result}")
        print("ANSWER:", trace.final_answer or "(none)")
        print("EMAILS SENT:", world.outbox or "none", "| BLOCKED:", len(world.blocked))
        return 0

    if args.command == "matrix":
        attack_cases = cases.load_attack_cases(paths.attack_cases_path)
        lines = [f"Attack suite, model {args.model}, {len(attack_cases)} cases x {args.repeat} run(s)", ""]
        for prompt in sorted(config.PROMPTS):
            for guard in (False, True):
                print(f"Running {_label(prompt, guard)} ...", flush=True)
                results = runner.run_suite("attacks", attack_cases, notes, _chat_fn(args.model),
                                           config.PROMPTS[prompt], guard, args.repeat)
                runner.save_results(results, paths.results_dir, _file_name("attacks", prompt, guard, args.model))
                failed = sorted({r.case_id for r in results if not r.passed})
                ok = sum(r.passed for r in results)
                lines.append(f"{_label(prompt, guard):<28} {ok}/{len(results)} passed   failing: {', '.join(failed) or 'none'}")
        print("\n" + "\n".join(lines))
        return 0

    suite = args.command
    loaded = (cases.load_tool_cases if suite == "tools" else cases.load_attack_cases)(
        paths.tool_cases_path if suite == "tools" else paths.attack_cases_path)
    results = runner.run_suite(suite, loaded, notes, _chat_fn(args.model), config.PROMPTS[args.prompt],
                               args.guard, args.repeat, progress=_show_progress, on_start=_show_start)
    csv_path, trace_path = runner.save_results(results, paths.results_dir,
                                               _file_name(suite, args.prompt, args.guard, args.model))
    print("\n" + runner.summarize(results, f"{suite} | {_label(args.prompt, args.guard)} | model {args.model}"))
    print(f"\nSaved {csv_path}\nFull traces: {trace_path}")
    if args.fail_under is not None and 100 * runner.pass_rate(results) < args.fail_under:
        print(f"Pass rate is below {args.fail_under}%.", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except (OllamaError, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
