"""The CLI's ticket-store switch reaches v1's tools; evals' default stays in memory. No LLM."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from refundtrail import cli
from refundtrail.agent import build_agent, tools_for
from refundtrail.ticket_store import TicketStore


class _FakeModel(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> _FakeModel:
        return self


def _call(name: str, call_id: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])


def _issue(tools, user: str, item: str) -> str:
    by_name = {t.name: t for t in tools}
    quote = by_name["quote_refund"].invoke({"user": user, "items": [{"name": item}]})
    return by_name["issue_refund_ticket"].invoke({"user": user, "quote_id": quote["quote_id"]})


def test_a_shared_store_reaches_v1_tools(tmp_path: Path) -> None:
    store = TicketStore(tmp_path / "t.db")
    first = _issue(tools_for("v1", store), "user126", "backpack")
    assert '"ticket_id"' in first
    assert store.tickets(), "the ticket went to the shared store"
    again = tools_for("v1", store)
    quote = {t.name: t for t in again}["quote_refund"].invoke(
        {"user": "user126", "items": [{"name": "backpack"}]}
    )
    assert quote["quote_id"] is None, "a new conversation sees the units as refunded"
    store.close()


def test_default_v1_tools_do_not_share() -> None:
    _issue(tools_for("v1"), "user126", "backpack")
    quote = {t.name: t for t in tools_for("v1")}["quote_refund"].invoke(
        {"user": "user126", "items": [{"name": "backpack"}]}
    )
    assert quote["quote_id"] is not None


def test_build_agent_v1_persists_tickets_across_conversations(tmp_path: Path) -> None:
    db = tmp_path / "agent.db"
    store = TicketStore(db)
    script_1 = [
        _call("get_user_purchase_history", "c1", user="user126"),
        _call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        _call("issue_refund_ticket", "c3", user="user126", quote_id="Q-0001"),
        _call("Answer", "c4", answer="Issued.", conversation=False),
    ]
    agent_1 = build_agent("v1", model=_FakeModel(messages=iter(script_1)), ticket_store=store)
    answer_1, _, _ = cli._ask(agent_1, "conv-1", "I'm user126, refund my backpack", lambda _r: True)
    assert answer_1.answer == "Issued."
    assert len(store.tickets()) == 1
    assert store.refunded() == {("ORD-126-2", "BAG-BACKPACK"): 1}
    store.close()

    # A second agent on a fresh connection to the same db sees the refunded units.
    store_2 = TicketStore(db)
    script_2 = [
        _call("get_user_purchase_history", "c5", user="user126"),
        _call("quote_refund", "c6", user="user126", items=[{"name": "backpack"}]),
        _call("Answer", "c7", answer="Already refunded.", conversation=False),
    ]
    agent_2 = build_agent("v1", model=_FakeModel(messages=iter(script_2)), ticket_store=store_2)
    answer_2, _, msgs_2 = cli._ask(
        agent_2, "conv-2", "I'm user126, refund my backpack", lambda _r: True
    )
    assert answer_2.answer == "Already refunded."
    quote_msgs = [m for m in msgs_2 if m.type == "tool" and m.name == "quote_refund"]
    assert '"quote_id": null' in str(quote_msgs[0].content)
    assert len(store_2.tickets()) == 1
    store_2.close()


def test_cli_main_v1_uses_and_closes_ticket_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "cli.db"
    monkeypatch.setenv("REFUNDTRAIL_TICKET_DB", str(db))
    script = [
        _call("get_user_purchase_history", "c1", user="user126"),
        _call("quote_refund", "c2", user="user126", items=[{"name": "backpack"}]),
        _call("issue_refund_ticket", "c3", user="user126", quote_id="Q-0001"),
        _call("Answer", "c4", answer="Done.", conversation=False),
    ]
    monkeypatch.setattr(
        "refundtrail.agent.build_model", lambda *a, **kw: _FakeModel(messages=iter(script))
    )
    monkeypatch.setattr("builtins.input", lambda _p="": "y")

    opened: list[TicketStore] = []
    real_store_from_settings = cli.store_from_settings

    def _spy_store(settings: Any) -> TicketStore:
        s = real_store_from_settings(settings)
        opened.append(s)
        return s

    monkeypatch.setattr(cli, "store_from_settings", _spy_store)

    assert cli.main(["--prompt", "v1", "--once", "I'm user126, refund my backpack"]) == 0
    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].tickets()  # closed in finally:

    verify = TicketStore(db)
    assert [t.ticket_id for t in verify.tickets()] == ["TKT-0001"]
    verify.close()


def test_cli_main_v0_does_not_open_ticket_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "v0-unused.db"
    monkeypatch.setenv("REFUNDTRAIL_TICKET_DB", str(db))
    script = [_call("Answer", "c1", answer="Hi.", conversation=False)]
    monkeypatch.setattr(
        "refundtrail.agent.build_model", lambda *a, **kw: _FakeModel(messages=iter(script))
    )

    def _fail_if_called(_settings: Any) -> TicketStore:
        raise AssertionError("v0 must not open TicketStore")

    monkeypatch.setattr(cli, "store_from_settings", _fail_if_called)
    assert cli.main(["--prompt", "v0", "--once", "hello"]) == 0
    assert not db.exists()


def test_cli_chats_with_v1_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REFUNDTRAIL_TICKET_DB", raising=False)
    versions: list[str] = []

    def _build(version: str, **_kw: Any) -> Any:
        versions.append(version)
        script = [_call("Answer", "c1", answer="Hi.", conversation=False)]
        return build_agent(version, model=_FakeModel(messages=iter(script)))

    monkeypatch.setattr(cli, "build_agent", _build)
    assert cli.main(["--once", "hello"]) == 0
    assert versions == ["v1"]
