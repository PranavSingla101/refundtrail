"""The CLI's ticket-store switch reaches v1's tools; evals' default stays in memory. No LLM."""

from __future__ import annotations

from pathlib import Path

from refundtrail.agent import tools_for
from refundtrail.ticket_store import TicketStore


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


def test_default_v1_tools_do_not_share() -> None:
    _issue(tools_for("v1"), "user126", "backpack")
    quote = {t.name: t for t in tools_for("v1")}["quote_refund"].invoke(
        {"user": "user126", "items": [{"name": "backpack"}]}
    )
    assert quote["quote_id"] is not None
