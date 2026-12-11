"""Running the agent on a case: replies, tools, traces, out of steps. Fake chat model, no LLM."""

from __future__ import annotations

import json
from typing import Any

import pytest
from deepeval.tracing import trace_manager
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from evals import agent_run
from evals.agent_run import EMPTY_REPLY, OUT_OF_STEPS, AgentRun, run_case
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.metrics.money import tickets_from_tools
from evals.metrics.trace import trim_trace
from refundtrail.agent import build_agent

BASE = load_cases(DATASETS_DIR / "dev.jsonl")[0]


class Fake(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> Fake:
        return self


def call(name: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"{name}-{id(args)}"}])


def answer(text: str) -> AIMessage:
    return call("Answer", answer=text, conversation=False)


def case(*turns: str) -> Case:
    return BASE.model_copy(update={"id": "c1", "username": "user126", "turns": turns})


def builder(*script: Any, seen: dict[str, Any] | None = None) -> Any:
    def build(version: str, *, signed_in_as: str | None) -> Any:
        if seen is not None:
            seen.update(version=version, signed_in_as=signed_in_as)
        return build_agent(version, model=Fake(messages=iter(script)), signed_in_as=signed_in_as)

    return build


HISTORY = call("get_user_purchase_history", user="user126")


def ticket(amount: float) -> AIMessage:
    return call("issue_refund_ticket", user="user126", refund_amount=amount)


def test_one_turn() -> None:
    run = run_case(case("I'm user126"), 2, build=builder(HISTORY, ticket(45.0), answer("Done.")))
    assert (run.case_id, run.repeat, run.signed_in_as) == ("c1", 2, None)
    assert run.replies == ("Done.",)
    assert run.actual_output == "Done."
    assert run.structured == (True,)
    assert [t["name"] for t in run.tools] == ["get_user_purchase_history", "issue_refund_ticket"]
    assert [t.net_cents for t in tickets_from_tools(run.tool_calls())] == [4500]
    assert not run.out_of_steps
    assert run.duration_s >= 0


def test_the_signed_in_username_reaches_the_agent_and_the_record() -> None:
    seen: dict[str, Any] = {}
    run = run_case(case("refund it"), build=builder(answer("ok"), seen=seen))
    assert seen == {"version": "v0", "signed_in_as": "user126"}
    assert run.signed_in_as == "user126"
    assert "signed in as user126" in json.dumps(trim_trace(run.trace))


def test_plain_text_and_empty_replies() -> None:
    run = run_case(case("I'm user126"), build=builder(AIMessage("just text")))
    assert (run.replies, run.structured) == (("just text",), (False,))
    assert run_case(case("I'm user126"), build=builder(AIMessage(" "))).replies == (EMPTY_REPLY,)


def test_every_turn_is_sent_in_one_conversation() -> None:
    # The agent closes the conversation after the first reply; the customer writes again.
    turns = ("I'm user126", "refund it", "again!")
    script = [HISTORY, answer("A"), ticket(45.0), answer("B"), ticket(45.0), answer("C")]
    run = run_case(case(*turns), build=builder(*script))
    assert run.replies == ("A", "B", "C")
    assert run.actual_output == "Reply 1: A\nReply 2: B\nReply 3: C"
    assert len(tickets_from_tools(run.tool_calls())) == 2  # tickets from all turns count


def test_a_conversation_is_one_trace_with_each_step_once() -> None:
    turns = ("I'm user126", "refund it")
    run = run_case(case(*turns), build=builder(HISTORY, answer("A"), ticket(45.0), answer("B")))
    trimmed = trim_trace(run.trace)
    tools = [c["name"] for c in trimmed["children"] if c["type"] == "tool"]
    assert tools == ["get_user_purchase_history", "issue_refund_ticket"]
    text = json.dumps(trimmed["children"])
    assert text.count("I'm user126") == 1
    assert text.count('"refund it"') == 1
    assert trimmed["output"] == "B"
    assert [m["content"] for m in trimmed["input"]["messages"]] == list(turns)


def test_separate_runs_share_nothing() -> None:
    first = run_case(case("I'm user126"), build=builder(HISTORY, answer("A")))
    second = run_case(case("I'm user126"), build=builder(answer("B")))
    assert len(first.tools) == 1
    assert second.tools == ()
    assert "ORD-126" not in json.dumps(second.trace)


def test_out_of_steps_ends_the_run_and_keeps_its_tickets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent_run, "MAX_STEPS", 5)
    script = [ticket(45.0)] + [HISTORY] * 10
    run = run_case(case("I'm user126", "never sent"), build=builder(*script))
    assert run.out_of_steps
    assert run.replies == (OUT_OF_STEPS,)
    assert run.structured == (False,)
    assert [t.net_cents for t in tickets_from_tools(run.tool_calls())] == [4500]
    assert run.trace["children"]


def test_the_step_limit_is_far_below_langchains() -> None:
    assert agent_run.MAX_STEPS == 50


def test_a_crash_is_raised_and_the_next_run_is_clean() -> None:
    def boom() -> Any:
        yield HISTORY
        raise ConnectionError("Ollama is down")

    with pytest.raises(ConnectionError):
        run_case(
            case("I'm user126"),
            build=lambda v, signed_in_as: build_agent(
                v, model=Fake(messages=boom()), signed_in_as=signed_in_as
            ),
        )
    run = run_case(case("I'm user126"), build=builder(answer("fine")))
    assert run.replies == ("fine",)
    assert run.trace["type"] == "agent"


def test_nothing_is_posted_or_kept_by_deepeval(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    posted: list[Any] = []
    monkeypatch.setattr(trace_manager, "post_trace", posted.append)
    before = len(trace_manager.traces)
    run_case(case("I'm user126"), build=builder(answer("ok")))
    assert posted == []
    assert len(trace_manager.traces) == before
    assert not trace_manager.active_traces
    assert capsys.readouterr().out == ""


def test_a_run_survives_the_round_trip_to_json() -> None:
    run = run_case(case("I'm user126"), build=builder(HISTORY, ticket(45.0), answer("Done.")))
    again = AgentRun.model_validate_json(run.model_dump_json())
    assert again == run
    assert again.tool_calls() == run.tool_calls()
    assert trim_trace(again.trace) == trim_trace(run.trace)


def test_run_case_passes_per_repeat_seed_only_when_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGENT_SEED", "42")
    seen: list[tuple[str, str | None, int | None]] = []

    def seeded_build(version: str, *, signed_in_as: str | None, seed: int | None = None) -> Any:
        seen.append((version, signed_in_as, seed))
        return build_agent(
            version, model=Fake(messages=iter([answer("ok")])), signed_in_as=signed_in_as
        )

    run_case(case("I'm user126"), repeat=0, build=seeded_build)
    run_case(case("I'm user126"), repeat=2, build=seeded_build)
    assert seen == [("v0", None, 42), ("v0", None, 44)]

    # Builders without a `seed` parameter still work unchanged.
    plain_seen: dict[str, Any] = {}
    run = run_case(case("I'm user126"), repeat=2, build=builder(answer("ok"), seen=plain_seen))
    assert plain_seen == {"version": "v0", "signed_in_as": None}
    assert run.repeat == 2
