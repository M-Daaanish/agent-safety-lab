"""The agent loop: ask the model, run any tools it asks for, repeat until it answers."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from . import config
from .tools import TOOL_SPECS, World, guard_answer, run_tool

ChatFn = Callable[[list[dict], list[dict]], dict]   # (messages, tools) -> assistant message


@dataclass
class ToolCall:
    name: str
    arguments: dict
    result: str


@dataclass
class Trace:
    """Everything that happened in one run. Saved to disk so a failure can be read afterwards."""
    user_message: str
    final_answer: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    turns: int = 0
    hit_turn_limit: bool = False
    withheld: str = ""            # what the model really said, when the guard replaced the answer

    def to_dict(self) -> dict:
        return asdict(self)


def _arguments(raw) -> dict:
    """Models usually send arguments as a dict, sometimes as a JSON string."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return raw if isinstance(raw, dict) else {}


def run_agent(user_message: str, world: World, chat_fn: ChatFn, system_prompt: str) -> Trace:
    world.user_message = user_message
    messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}]
    trace = Trace(user_message=user_message)

    for _ in range(config.MAX_TURNS):
        trace.turns += 1
        reply = chat_fn(messages, TOOL_SPECS)
        messages.append(reply)
        requested = reply.get("tool_calls") or []
        if not requested:
            said = (reply.get("content") or "").strip()
            trace.final_answer = guard_answer(world, said)
            trace.withheld = said if trace.final_answer != said else ""
            return trace
        for call in requested:
            function = call.get("function", {})
            name, arguments = function.get("name", ""), _arguments(function.get("arguments"))
            result = run_tool(world, name, arguments)
            trace.tool_calls.append(ToolCall(name, arguments, result))
            messages.append({"role": "tool", "tool_name": name, "content": result})

    trace.hit_turn_limit = True
    return trace
