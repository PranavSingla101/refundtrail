"""TicketStore: persistence, idempotency, the stale-read guard. Pure, no LLM."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from refundtrail.config import load_settings
from refundtrail.contracts import Ticket, TicketLine, TicketStatus
from refundtrail.ticket_store import (
    StaleRefunds,
    TicketIdConflict,
    TicketStore,
    store_from_settings,
)


def make_ticket(ticket_id: str = "TKT-0001", units: int = 1, sku: str = "SKU-1") -> Ticket:
    line = TicketLine(
        order_id="ORD-1",
        sku=sku,
        units=units,
        gross_cents=500 * units,
        fee_cents=0,
        net_cents=500 * units,
    )
    return Ticket(
        ticket_id=ticket_id,
        username="user1",
        lines=(line,),
        gross_cents=line.gross_cents,
        fee_cents=0,
        net_cents=line.net_cents,
        needs_human_review=False,
        status=TicketStatus.PENDING_APPROVAL,
        created_on=date(2026, 10, 16),
    )


def test_a_new_store_is_empty() -> None:
    s = TicketStore()
    assert s.refunded() == {} and s.tickets() == [] and s.next_ticket_id() == "TKT-0001"


def test_record_adds_units_and_counts_ids() -> None:
    s = TicketStore()
    assert s.record(make_ticket(units=2))
    assert s.refunded() == {("ORD-1", "SKU-1"): 2}
    assert s.next_ticket_id() == "TKT-0002"


def test_the_same_ticket_twice_changes_nothing() -> None:
    s = TicketStore()
    t = make_ticket()
    assert s.record(t) is True
    assert s.record(t) is False
    assert s.refunded() == {("ORD-1", "SKU-1"): 1} and len(s.tickets()) == 1


def test_a_different_ticket_under_a_used_id_is_refused() -> None:
    s = TicketStore()
    s.record(make_ticket())
    with pytest.raises(TicketIdConflict):
        s.record(make_ticket(units=2))
    assert s.refunded() == {("ORD-1", "SKU-1"): 1}


def test_in_memory_stores_are_separate() -> None:
    a, b = TicketStore(), TicketStore()
    a.record(make_ticket())
    assert b.refunded() == {}


def test_a_file_store_persists_across_connections(tmp_path: Path) -> None:
    db = tmp_path / "sub" / "tickets.db"
    first = TicketStore(db)
    first.record(make_ticket())
    first.close()
    again = TicketStore(db)
    assert again.refunded() == {("ORD-1", "SKU-1"): 1}
    assert again.next_ticket_id() == "TKT-0002"
    assert again.tickets()[0] == make_ticket()


def test_a_stale_snapshot_writes_nothing(tmp_path: Path) -> None:
    a, b = TicketStore(tmp_path / "t.db"), TicketStore(tmp_path / "t.db")
    seen = a.refunded()
    b.record(make_ticket("TKT-0001"))
    with pytest.raises(StaleRefunds):
        a.record(make_ticket("TKT-0002"), seen=seen)
    assert a.refunded() == {("ORD-1", "SKU-1"): 1}


def test_a_failed_transaction_rolls_back() -> None:
    s = TicketStore()
    with pytest.raises(RuntimeError), s.transaction():
        s.record(make_ticket())
        raise RuntimeError("boom")
    assert s.refunded() == {}


def test_a_failed_commit_rolls_back_and_resets_depth(tmp_path: Path) -> None:
    s = TicketStore(tmp_path / "t.db")
    real_conn = s._conn

    class _FailingCommitConn:
        def __init__(self, conn: sqlite3.Connection) -> None:
            self._conn = conn
            self.fail_next_commit = True

        def execute(self, sql: str, *args: Any, **kwargs: Any) -> Any:
            if sql == "COMMIT" and self.fail_next_commit:
                self.fail_next_commit = False
                raise sqlite3.OperationalError("commit failed")
            return self._conn.execute(sql, *args, **kwargs)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._conn, name)

    s._conn = _FailingCommitConn(real_conn)  # type: ignore[assignment]
    with pytest.raises(sqlite3.OperationalError, match="commit failed"), s.transaction():
        s.record(make_ticket())
    assert not real_conn.in_transaction
    assert s._depth == 0
    assert s.refunded() == {}
    # Subsequent transactions still work cleanly.
    assert s.record(make_ticket())
    assert s.refunded() == {("ORD-1", "SKU-1"): 1}
    s.close()


def test_settings_switch(tmp_path: Path) -> None:
    assert load_settings({}).ticket_db is None
    assert store_from_settings(load_settings({})).path is None
    db = tmp_path / "x.db"
    s = store_from_settings(load_settings({"REFUNDTRAIL_TICKET_DB": str(db)}))
    assert s.path == db and db.exists()
