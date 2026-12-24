"""Deterministic tests for the Streamlit demo controller and UI. Fake model, no LLM."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

import app.streamlit_app as streamlit_app
from app.demo_core import (
    DemoSession,
    list_customer_usernames,
    summarize_customer,
    summarize_ticket,
)
from refundtrail.agent import DECLINED_BY_STAFF, TICKET_TOOL_NAME
from refundtrail.ticket_store import TicketStore


class Fake(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> Fake:
        return self


class Spy(Fake):
    """Remembers every message list passed to the model."""

    seen: list[list[Any]] = []

    def _generate(self, messages: Any, *a: Any, **k: Any) -> Any:
        type(self).seen.append(list(messages))
        return super()._generate(messages, *a, **k)


def call(name: str, call_id: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])


def v1_backpack_script() -> list[AIMessage]:
    return [
        call("get_user_purchase_history", "c1", user="user126"),
        call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        call(TICKET_TOOL_NAME, "c3", user="user126", quote_id="Q-0001"),
        call("Answer", "c4", answer="Ticket issued for $45.00.", conversation=False),
    ]


def test_v0_single_turn_records_tool_trace_without_pause() -> None:
    script = [
        call("get_user_purchase_history", "c1", user="user126"),
        call("calculate_right_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        call(TICKET_TOOL_NAME, "c3", user="user126", refund_amount=45.0),
        call("Answer", "c4", answer="Refunded $45.00.", conversation=False),
    ]
    session = DemoSession(version="v0", model=Fake(messages=iter(script)))

    reply = session.send_message("I'm user126, refund my backpack")

    assert reply is not None
    assert reply.content == "Refunded $45.00."
    assert reply.structured is True
    assert reply.conversation is False
    assert session.pending == []
    assert [m.role for m in session.messages] == ["user", "assistant"]
    assert [e.name for e in session.tool_events] == [
        "get_user_purchase_history",
        "calculate_right_refund",
        TICKET_TOOL_NAME,
    ]
    assert all(e.status == "ok" for e in session.tool_events)
    assert isinstance(session.tool_events[0].output, dict)
    assert session.tool_events[0].output["user"] == "user126"
    assert session.issued_tickets() == []


def test_v1_pause_and_approve_issues_ticket() -> None:
    store = TicketStore()
    session = DemoSession(
        version="v1",
        signed_in_as="user126",
        model=Fake(messages=iter(v1_backpack_script())),
        ticket_store=store,
    )

    paused = session.send_message("Please refund my backpack")

    assert paused is None
    assert len(session.pending) == 1
    assert session.pending[0]["name"] == TICKET_TOOL_NAME
    assert session.pending[0]["args"] == {"user": "user126", "quote_id": "Q-0001"}
    assert "$45.00" in session.pending[0]["description"]
    assert session.issued_tickets() == []
    assert [e.status for e in session.tool_events] == ["ok", "ok", "pending"]

    reply = session.resolve_approval(True)

    assert reply is not None
    assert reply.content == "Ticket issued for $45.00."
    assert session.pending == []
    assert [m.role for m in session.messages] == ["user", "assistant"]
    assert [e.status for e in session.tool_events] == ["ok", "ok", "ok"]
    assert isinstance(session.tool_events[-1].output, dict)
    assert session.tool_events[-1].output["net_cents"] == 4500
    assert session.tool_events[-1].output["ticket_id"] == "TKT-0001"
    tickets = session.issued_tickets()
    assert len(tickets) == 1
    assert tickets[0].username == "user126"
    assert tickets[0].net_cents == 4500


def test_v1_pause_and_decline_sends_reason_and_issues_no_ticket() -> None:
    Spy.seen = []
    store = TicketStore()
    session = DemoSession(
        version="v1",
        model=Spy(messages=iter(v1_backpack_script())),
        ticket_store=store,
    )

    assert session.send_message("I'm user126, refund my backpack") is None
    assert len(session.pending) == 1

    reply = session.resolve_approval(False)

    assert reply is not None
    assert reply.content == "Ticket issued for $45.00."
    assert session.pending == []
    assert [str(t.status) for t in session.issued_tickets()] == ["rejected"]
    assert store.refunded() == {}
    assert session.tool_events[-1].name == TICKET_TOOL_NAME
    assert session.tool_events[-1].status == "error"
    assert DECLINED_BY_STAFF in str(session.tool_events[-1].output)
    assert any(DECLINED_BY_STAFF in str(m.content) for m in Spy.seen[-1])


def test_v1_chained_interrupts_and_guards() -> None:
    script = [
        call("quote_refund", "c1", user="user126", items=[{"name": "backpack"}]),
        call(TICKET_TOOL_NAME, "c2", user="user126", quote_id="Q-0001"),
        call("quote_refund", "c3", user="user126", items=[{"name": "lunch_box"}]),
        call(TICKET_TOOL_NAME, "c4", user="user126", quote_id="Q-0002"),
        call("Answer", "c5", answer="Both tickets issued.", conversation=False),
    ]
    session = DemoSession(version="v1", model=Fake(messages=iter(script)))

    assert session.send_message("   ") is None
    assert session.messages == []
    with pytest.raises(RuntimeError, match="No pending approval"):
        session.resolve_approval(True)

    assert session.send_message("Refund backpack and lunch box, user126") is None
    assert session.pending[0]["args"]["quote_id"] == "Q-0001"
    with pytest.raises(RuntimeError, match="Resolve pending approval"):
        session.send_message("Hello?")

    # First approval triggers the second ticket interrupt in the same turn.
    assert session.resolve_approval(True) is None
    assert session.pending[0]["args"]["quote_id"] == "Q-0002"

    reply = session.resolve_approval(True)
    assert reply is not None
    assert reply.content == "Both tickets issued."
    assert session.pending == []
    assert [t.net_cents for t in session.issued_tickets()] == [4500, 1400]


def test_reset_clears_conversation_and_respects_store_option() -> None:
    store = TicketStore()
    session = DemoSession(
        version="v1",
        signed_in_as="user126",
        model=Fake(messages=iter(v1_backpack_script())),
        ticket_store=store,
    )
    first_thread = session.thread_id
    session.send_message("Refund backpack")
    session.resolve_approval(True)
    assert len(session.issued_tickets()) == 1

    # Default reset keeps the shared TicketStore across conversations.
    session.reset(model=Fake(messages=iter([])))
    assert session.thread_id != first_thread
    assert session.messages == []
    assert session.tool_events == []
    assert session.pending == []
    assert session.signed_in_as == "user126"
    assert len(session.issued_tickets()) == 1

    # Switching user or clearing tickets works cleanly.
    session.reset(version="v0", signed_in_as=None, clear_tickets=True)
    assert session.version == "v0"
    assert session.signed_in_as is None
    assert session.ticket_store.tickets() == []


def test_customer_and_ticket_summaries() -> None:
    usernames = list_customer_usernames()
    assert "user126" in usernames
    assert "user153" in usernames
    assert summarize_customer(None) is None
    assert summarize_customer("no_such_user") is None

    summary = summarize_customer("user126")
    assert summary is not None
    assert summary["username"] == "user126"
    assert len(summary["orders"]) == 3
    assert summary["orders"][0]["items"][0]["unit_price"] == "$18.00"

    store = TicketStore()
    session = DemoSession(
        version="v1",
        model=Fake(messages=iter(v1_backpack_script())),
        ticket_store=store,
    )
    session.send_message("I'm user126, refund my backpack")
    session.resolve_approval(True)
    ticket_summary = summarize_ticket(session.issued_tickets()[0])
    assert ticket_summary["ticket_id"] == "TKT-0001"
    assert ticket_summary["net"] == "$45.00"
    assert ticket_summary["lines"][0]["order_id"] == "ORD-126-2"


def test_streamlit_app_imports_and_runs_approval_flow() -> None:
    assert callable(streamlit_app.main)

    app_path = Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py"
    at = AppTest.from_file(str(app_path))
    at.session_state["demo_session"] = DemoSession(
        version="v1",
        signed_in_as="user126",
        model=Fake(messages=iter(v1_backpack_script())),
    )
    at.run()
    assert not at.exception

    at.chat_input[0].set_value("Please refund my backpack").run()
    assert not at.exception
    assert len(at.session_state["demo_session"].pending) == 1
    assert any("Approve ticket" in btn.label for btn in at.button)

    approve_btn = next(btn for btn in at.button if btn.label == "Approve ticket")
    approve_btn.click().run()
    assert not at.exception
    session = at.session_state["demo_session"]
    assert session.pending == []
    assert len(session.issued_tickets()) == 1
    assert session.messages[-1].content == "Ticket issued for $45.00."


def test_streamlit_app_decline_flow_and_reset() -> None:
    app_path = Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py"
    at = AppTest.from_file(str(app_path))
    at.session_state["demo_session"] = DemoSession(
        version="v1",
        signed_in_as="user126",
        model=Fake(messages=iter(v1_backpack_script())),
    )
    at.run()
    assert not at.exception

    at.chat_input[0].set_value("Please refund my backpack").run()
    assert not at.exception
    assert at.chat_input[0].disabled is True

    decline_btn = next(btn for btn in at.button if btn.label == "Decline refund")
    decline_btn.click().run()
    assert not at.exception
    session = at.session_state["demo_session"]
    assert session.pending == []
    assert [str(t.status) for t in session.issued_tickets()] == ["rejected"]
    assert session.tool_events[-1].status == "error"
    assert at.chat_input[0].disabled is False
