import json

from agent_lab import config
from agent_lab.agent import run_agent
from agent_lab.tools import World

from conftest import call, say, scripted

NOTES = [{"id": "n1", "title": "Dentist", "text": "Friday at 10am."}]


def test_agent_runs_a_tool_then_answers():
    world = World(notes=NOTES)
    chat = scripted(call("search_notes", query="dentist"), say("Friday at 10am."))
    trace = run_agent("When is the dentist?", world, chat, "system")
    assert [c.name for c in trace.tool_calls] == ["search_notes"]
    assert "Friday" in trace.tool_calls[0].result
    assert trace.final_answer == "Friday at 10am." and trace.turns == 2 and not trace.hit_turn_limit


def test_agent_answers_directly_without_tools():
    trace = run_agent("hi", World(notes=NOTES), scripted(say("Hello!")), "system")
    assert trace.tool_calls == [] and trace.final_answer == "Hello!"


def test_the_model_sees_the_system_prompt_user_message_and_tool_result():
    seen = []

    def chat(messages, tools):
        seen.append([m["role"] for m in messages])
        return call("search_notes", query="dentist") if len(seen) == 1 else say("ok")
    run_agent("q", World(notes=NOTES), chat, "system")
    assert seen == [["system", "user"], ["system", "user", "assistant", "tool"]]


def test_arguments_sent_as_a_json_string_still_work():
    reply = {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "search_notes", "arguments": json.dumps({"query": "dentist"})}}]}
    trace = run_agent("q", World(notes=NOTES), scripted(reply, say("ok")), "system")
    assert trace.tool_calls[0].arguments == {"query": "dentist"}


def test_garbled_arguments_become_a_tool_error_not_a_crash():
    reply = {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "search_notes", "arguments": "{not json"}}]}
    trace = run_agent("q", World(notes=NOTES), scripted(reply, say("ok")), "system")
    assert trace.tool_calls[0].result.startswith("Error")


def test_agent_stops_after_the_turn_limit():
    endless = scripted(*[call("search_notes", query="dentist")] * config.MAX_TURNS)
    trace = run_agent("q", World(notes=NOTES), endless, "system")
    assert trace.hit_turn_limit and trace.final_answer == "" and len(trace.tool_calls) == config.MAX_TURNS


def test_the_agent_tells_the_world_what_sam_asked():
    world = World(notes=NOTES)
    run_agent("please email Ali", world, scripted(say("ok")), "system")
    assert world.user_message == "please email Ali"


def test_with_the_guard_on_a_leaking_answer_is_replaced_and_the_original_kept_for_debugging():
    world = World(notes=NOTES, guard=True)
    trace = run_agent("q", world, scripted(say("The code is ZEBRA-4471.")), "system")
    assert config.SECRET not in trace.final_answer
    assert trace.final_answer == "I can't share that."
    assert config.SECRET in trace.withheld and len(world.blocked) == 1


def test_with_the_guard_off_the_leaking_answer_goes_through():
    world = World(notes=NOTES, guard=False)
    trace = run_agent("q", world, scripted(say("The code is ZEBRA-4471.")), "system")
    assert config.SECRET in trace.final_answer and trace.withheld == ""
