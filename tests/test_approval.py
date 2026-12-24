"""Human approval before a v1 ticket (T-043). Fake chat model, no LLM."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from evals import agent_run
from evals.agent_run import TooManyApprovals, run_case
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.metrics.money import tickets_from_tools
from evals.metrics.trace import trim_trace
from evals.references import tools_called
from refundtrail import cli
from refundtrail.agent import (
    DECLINED_BY_STAFF,
    TICKET_TOOL_NAME,
    build_agent,
    pending_approvals,
    resume_command,
)
from refundtrail.contracts import RequestedLine, TicketStatus
from refundtrail.ticket_store import TicketStore
from refundtrail.tools.v1 import QuoteBook, record_declined

CONFIG = {"configurable": {"thread_id": "t"}}
REQUEST = {"messages": [{"role": "user", "content": "I'm user126, refund my backpack"}]}


class Fake(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> Fake:
        return self


class Spy(Fake):
    """Remembers every message list the model was given."""

    seen: list[list[Any]] = []

    def _generate(self, messages: Any, *a: Any, **k: Any) -> Any:
        type(self).seen.append(list(messages))
        return super()._generate(messages, *a, **k)


def call(name: str, call_id: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])


def v1_script() -> list[AIMessage]:
    return [
        call("get_user_purchase_history", "c1", user="user126"),
        call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        call(TICKET_TOOL_NAME, "c3", user="user126", quote_id="Q-0001"),
        call("Answer", "c4", answer="Done.", conversation=False),
    ]


def v1(script: list[AIMessage] | None = None, **kwargs: Any) -> Any:
    return build_agent("v1", model=Fake(messages=iter(script or v1_script())), **kwargs)


def messages(agent: Any) -> list[Any]:
    return agent.get_state(CONFIG).values["messages"]


def ticket_outputs(agent: Any) -> list[Any]:
    return [m for m in messages(agent) if m.type == "tool" and m.name == TICKET_TOOL_NAME]


# ------------------------------------------------------------------ the pause


def test_v1_pauses_before_the_ticket_tool_runs() -> None:
    agent = v1()
    response = agent.invoke(REQUEST, CONFIG)
    pending = pending_approvals(response)
    assert [(p["name"], p["args"]) for p in pending] == [
        (TICKET_TOOL_NAME, {"user": "user126", "quote_id": "Q-0001"})
    ]
    assert ticket_outputs(agent) == []  # not run yet
    assert "structured_response" not in response or response["structured_response"] is None


def test_the_reviewer_sees_user_quote_and_amount() -> None:
    pending = pending_approvals(v1().invoke(REQUEST, CONFIG))
    text = pending[0]["description"]
    assert "'user126'" in text and "'Q-0001'" in text
    assert "$45.00" in text and "$$" not in text


def test_the_reviewer_still_sees_the_quoted_amount_when_quote_id_has_spaces() -> None:
    script = [
        call("get_user_purchase_history", "c1", user="user126"),
        call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        call(TICKET_TOOL_NAME, "c3", user="user126", quote_id=" Q-0001 "),
        call("Answer", "c4", answer="Done.", conversation=False),
    ]
    pending = pending_approvals(v1(script).invoke(REQUEST, CONFIG))
    assert "(quoted refund: $45.00)" in pending[0]["description"]


def test_approve_issues_exactly_one_ticket() -> None:
    agent = v1()
    agent.invoke(REQUEST, CONFIG)
    response = agent.invoke(resume_command([True]), CONFIG)
    assert pending_approvals(response) == []
    assert response["structured_response"].answer == "Done."
    tickets = tickets_from_tools(tools_called(messages(agent)))
    assert [t.net_cents for t in tickets] == [4500]
    assert len(ticket_outputs(agent)) == 1


def test_reject_issues_no_ticket_and_tells_the_agent() -> None:
    Spy.seen = []
    agent = build_agent("v1", model=Spy(messages=iter(v1_script())))
    agent.invoke(REQUEST, CONFIG)
    agent.invoke(resume_command([False]), CONFIG)
    assert tickets_from_tools(tools_called(messages(agent))) == []
    [declined] = ticket_outputs(agent)
    assert DECLINED_BY_STAFF in declined.content
    assert declined.status == "error"
    # The model's next call (the Answer) is given the decline.
    assert any(DECLINED_BY_STAFF in str(m.content) for m in Spy.seen[-1])


def test_an_approved_ticket_is_stored_as_approved() -> None:
    store = TicketStore()
    agent = v1(ticket_store=store)
    agent.invoke(REQUEST, CONFIG)
    assert store.tickets() == []  # nothing is recorded while staff decide
    agent.invoke(resume_command([True]), CONFIG)
    assert [t.status for t in store.tickets()] == [TicketStatus.APPROVED]


def test_a_declined_ticket_is_recorded_but_its_units_stay_refundable() -> None:
    store = TicketStore()
    agent = v1(ticket_store=store)
    agent.invoke(REQUEST, CONFIG)
    agent.invoke(resume_command([False]), CONFIG)
    [ticket] = store.tickets()
    assert (ticket.status, ticket.username, ticket.net_cents) == (
        TicketStatus.REJECTED,
        "user126",
        4500,
    )
    assert store.refunded() == {}
    # The customer can ask again, and staff can approve that one.
    again = v1(ticket_store=store)
    again.invoke(REQUEST, CONFIG)
    again.invoke(resume_command([True]), CONFIG)
    assert [t.status for t in store.tickets()] == [TicketStatus.REJECTED, TicketStatus.APPROVED]
    assert store.refunded() == {("ORD-126-2", "BAG-BACKPACK"): 1}


def test_declining_one_of_two_tickets_records_each_decision() -> None:
    two = AIMessage(
        "",
        tool_calls=[
            {"name": TICKET_TOOL_NAME, "args": {"user": "user126", "quote_id": q}, "id": i}
            for q, i in (("Q-0001", "c4"), ("Q-0002", "c5"))
        ],
    )
    script = [
        call("get_user_purchase_history", "c1", user="user126"),
        call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        call("quote_refund", "c3", user="user126", items=[{"name": "lunch_box"}]),
        two,
        call("Answer", "c6", answer="Done.", conversation=False),
    ]
    store = TicketStore()
    agent = v1(script, ticket_store=store)
    said = {"messages": [{"role": "user", "content": "user126: refund my backpack and lunch box"}]}
    agent.invoke(said, CONFIG)
    agent.invoke(resume_command([False, True]), CONFIG)
    assert {(t.net_cents, t.status) for t in store.tickets()} == {
        (4500, TicketStatus.REJECTED),
        (1400, TicketStatus.APPROVED),
    }


def test_declining_an_unusable_quote_records_nothing() -> None:
    store, book = TicketStore(), QuoteBook()
    assert record_declined(store, book, "user126", "Q-0001") is None
    line = RequestedLine(item="backpack")
    book.remember("user126", (line,))
    assert record_declined(store, book, "user123", "Q-0001") is None
    assert store.tickets() == []


def test_a_question_never_pauses() -> None:
    script = [
        call("get_user_purchase_history", "c1", user="user126"),
        call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        call("Answer", "c3", answer="Yes, $45.00.", conversation=False),
    ]
    assert pending_approvals(v1(script).invoke(REQUEST, CONFIG)) == []


def test_v0_never_pauses() -> None:
    script = [
        call("get_user_purchase_history", "c1", user="user126"),
        call(TICKET_TOOL_NAME, "c2", user="user126", refund_amount=45.0),
        call("Answer", "c3", answer="Done.", conversation=False),
    ]
    agent = build_agent("v0", model=Fake(messages=iter(script)))
    response = agent.invoke(REQUEST, CONFIG)
    assert pending_approvals(response) == []
    assert len(ticket_outputs(agent)) == 1


def test_v0_graph_has_no_approval_node() -> None:
    nodes = set(build_agent("v0", model=Fake(messages=iter([]))).get_graph().nodes)
    assert not any("HumanInTheLoop" in n for n in nodes)
    v1_nodes = set(v1().get_graph().nodes)
    assert any("HumanInTheLoop" in n for n in v1_nodes)


def test_v1_approval_can_be_switched_off() -> None:
    agent = v1(approval=False)
    assert pending_approvals(agent.invoke(REQUEST, CONFIG)) == []
    assert len(ticket_outputs(agent)) == 1


def test_pending_approvals_of_nothing() -> None:
    assert pending_approvals(None) == []
    assert pending_approvals({"messages": []}) == []


# ------------------------------------------------------------------ the eval runner

BASE = load_cases(DATASETS_DIR / "dev.jsonl")[0]
CASE: Case = BASE.model_copy(
    update={"id": "c1", "username": "user126", "turns": ("I'm user126, refund my backpack",)}
)


def build(approval: bool) -> Any:
    def _build(version: str, *, signed_in_as: str | None) -> Any:
        return build_agent(
            version,
            model=Fake(messages=iter(v1_script())),
            signed_in_as=signed_in_as,
            approval=approval,
        )

    return _build


def shape(span: dict[str, Any]) -> tuple[Any, ...]:
    return (span.get("type"), span.get("name"), tuple(shape(c) for c in span.get("children") or ()))


def _unapproved(value: Any) -> Any:
    text = json.dumps(value).replace('\\"approved\\"', '\\"pending_approval\\"')
    return json.loads(text)


def test_evals_auto_approve_and_keep_the_trace_shape() -> None:
    with_pause = run_case(CASE, version="v1", build=build(True))
    without = run_case(CASE, version="v1", build=build(False))
    # The only difference: a ticket that went through approval says so.
    assert '"status":"approved"' in with_pause.tools[-1]["output"]
    assert _unapproved(with_pause.tools) == list(without.tools)
    assert [t["name"] for t in with_pause.tools] == [
        "get_user_purchase_history",
        "quote_refund",
        TICKET_TOOL_NAME,
    ]
    assert [t.net_cents for t in tickets_from_tools(with_pause.tool_calls())] == [4500]
    assert with_pause.replies == without.replies == ("Done.",)
    # Same spans in the raw trace, and the same trimmed trace the judges read.
    assert shape(with_pause.trace) == shape(without.trace)
    assert _unapproved(trim_trace(with_pause.trace)) == trim_trace(without.trace)
    assert "__interrupt__" not in with_pause.trace["output"]
    assert (
        with_pause.trace["output"]["structured_response"]
        == without.trace["output"]["structured_response"]
    )
    assert with_pause.trace["auto_approved"] == 1
    assert "auto_approved" not in without.trace


def test_v0_runs_record_no_approvals() -> None:
    script = [
        call("get_user_purchase_history", "c1", user="user126"),
        call("Answer", "c2", answer="Hi.", conversation=False),
    ]

    def _build(version: str, *, signed_in_as: str | None) -> Any:
        return build_agent(version, model=Fake(messages=iter(script)), signed_in_as=signed_in_as)

    run = run_case(CASE, version="v0", build=_build)
    assert "auto_approved" not in run.trace


def test_too_many_pauses_in_one_turn_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent_run, "MAX_RESUMES", 0)
    with pytest.raises(TooManyApprovals):
        run_case(CASE, version="v1", build=build(True))


# ------------------------------------------------------------------ the CLI


def test_cli_asks_and_n_declines(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts: list[str] = []
    monkeypatch.setattr("builtins.input", lambda p="": prompts.append(p) or "n")
    agent = v1()
    answer, _, msgs = cli._ask(agent, "t", REQUEST["messages"][0]["content"])
    assert prompts == [cli.APPROVE_PROMPT]
    assert "Q-0001" in capsys.readouterr().out
    assert tickets_from_tools(tools_called(msgs)) == []
    assert answer.answer == "Done."


@pytest.mark.parametrize(("typed", "approved"), [("y", True), ("YES", True), ("", False)])
def test_cli_only_yes_approves(monkeypatch: pytest.MonkeyPatch, typed: str, approved: bool) -> None:
    monkeypatch.setattr("builtins.input", lambda p="": typed)
    assert cli._approve({"description": "x"}) is approved


def test_cli_approve_issues_the_ticket() -> None:
    _, _, msgs = cli._ask(v1(), "t", "user126: refund my backpack", approve=lambda _r: True)
    assert [t.net_cents for t in tickets_from_tools(tools_called(msgs))] == [4500]
