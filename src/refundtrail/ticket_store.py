"""Where v1's issued tickets live, so the same units can't be refunded twice (policy rule 11).

`TicketStore()` is in-memory SQLite: empty, private to one conversation, nothing on disk. Evals
and tests use that, so every case starts from an empty store (hermetic). `TicketStore(path)`
opens a file, which every conversation pointed at it shares: a ticket issued in one chat is
already refunded in the next. Only the CLI or demo should open a file (`REFUNDTRAIL_TICKET_DB`,
see `store_from_settings`); `make_v1_tools()` never does by itself.

Stdlib `sqlite3` only. Check-then-write runs in one `BEGIN IMMEDIATE` transaction, which takes
the database's write lock before the read, so two writers on one file can't both see the last
units as free (see `transaction` and `record`).
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from refundtrail.config import Settings
from refundtrail.contracts import Ticket, TicketStatus

logger = logging.getLogger(__name__)

# How long a writer waits for another process's write lock before giving up.
BUSY_TIMEOUT_S = 5.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    seq       INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL UNIQUE,
    username  TEXT NOT NULL,
    payload   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_lines (
    ticket_id TEXT NOT NULL REFERENCES tickets(ticket_id),
    order_id  TEXT NOT NULL,
    sku       TEXT NOT NULL,
    units     INTEGER NOT NULL CHECK (units >= 1)
);
CREATE INDEX IF NOT EXISTS ticket_lines_by_item ON ticket_lines (order_id, sku);
"""


class TicketIdConflict(RuntimeError):
    """A different ticket is already stored under this ticket_id."""


class StaleRefunds(RuntimeError):
    """Units were ticketed by someone else after the caller read `refunded()`."""


class TicketStore:
    """Issued tickets and the units they refunded, keyed by (order_id, sku)."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else None
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: no implicit transactions, so ours are exactly the BEGINs below.
        # check_same_thread=False + a lock: LangGraph may run a tool on a worker thread.
        self._conn = sqlite3.connect(
            ":memory:" if self.path is None else str(self.path),
            timeout=BUSY_TIMEOUT_S,
            isolation_level=None,
            check_same_thread=False,
        )
        self._lock = threading.RLock()
        self._depth = 0
        self._conn.executescript(_SCHEMA)

    def __repr__(self) -> str:
        return f"TicketStore({str(self.path) if self.path else ':memory:'})"

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Hold the write lock for a whole read-decide-write; nested calls join the outer one.

        `BEGIN IMMEDIATE` (not plain `BEGIN`) takes the lock before the first read: with a
        deferred BEGIN, two writers could both read the same free units, then both write.
        """
        with self._lock:
            if self._depth:
                self._depth += 1
                try:
                    yield
                finally:
                    self._depth -= 1
                return
            self._conn.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield
                self._conn.execute("COMMIT")
            except BaseException:
                if getattr(self._conn, "in_transaction", True):
                    self._conn.execute("ROLLBACK")
                raise
            finally:
                self._depth = 0

    def refunded(self) -> dict[tuple[str, str], int]:
        """Units already ticketed, by (order_id, sku): the policy engine's `refunded` argument."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT order_id, sku, SUM(units) FROM ticket_lines GROUP BY order_id, sku"
            ).fetchall()
        return {(order_id, sku): int(units) for order_id, sku, units in rows}

    def next_ticket_id(self) -> str:
        """The id for the next ticket. Unique per store, so across conversations on one file.

        Call it inside the same `transaction()` as the `record`, or another writer may take it.
        """
        with self._lock:
            (last,) = self._conn.execute("SELECT COALESCE(MAX(seq), 0) FROM tickets").fetchone()
        return f"TKT-{int(last) + 1:04d}"

    def tickets(self) -> list[Ticket]:
        """Every stored ticket, oldest first, the ones staff declined (`rejected`) included."""
        with self._lock:
            rows = self._conn.execute("SELECT payload FROM tickets ORDER BY seq").fetchall()
        return [Ticket.model_validate_json(payload) for (payload,) in rows]

    def record(self, ticket: Ticket, *, seen: Mapping[tuple[str, str], int] | None = None) -> bool:
        """Store a ticket and its units, in one transaction. Returns False if it was already there.

        Idempotent: recording the same ticket again (a retry after a timeout, a replayed tool
        call) changes nothing. A *different* ticket under a stored id raises `TicketIdConflict`.

        A `rejected` ticket is kept as a record only: its units stay refundable.

        `seen` is the `refunded()` snapshot the ticket was decided from. If any of the ticket's
        (order_id, sku) totals moved since, another writer got there first: `StaleRefunds` is
        raised and nothing is written, so the caller re-decides instead of over-refunding.
        """
        payload = ticket.model_dump_json()
        with self.transaction():
            row = self._conn.execute(
                "SELECT payload FROM tickets WHERE ticket_id = ?", (ticket.ticket_id,)
            ).fetchone()
            if row is not None:
                if row[0] == payload:
                    logger.info("ticket %s already recorded; nothing changed", ticket.ticket_id)
                    return False
                raise TicketIdConflict(f"another ticket is stored as {ticket.ticket_id}")
            if seen is not None:
                now = self.refunded()
                moved = {
                    (line.order_id, line.sku)
                    for line in ticket.lines
                    if now.get((line.order_id, line.sku), 0)
                    != seen.get((line.order_id, line.sku), 0)
                }
                if moved:
                    raise StaleRefunds(f"refunded units changed for {sorted(moved)}")
            self._conn.execute(
                "INSERT INTO tickets (ticket_id, username, payload) VALUES (?, ?, ?)",
                (ticket.ticket_id, ticket.username, payload),
            )
            if ticket.status is TicketStatus.REJECTED:
                return True
            self._conn.executemany(
                "INSERT INTO ticket_lines (ticket_id, order_id, sku, units) VALUES (?, ?, ?, ?)",
                [(ticket.ticket_id, ln.order_id, ln.sku, ln.units) for ln in ticket.lines],
            )
        return True


def store_from_settings(settings: Settings) -> TicketStore:
    """The CLI/demo store: the `REFUNDTRAIL_TICKET_DB` file if set, else in-memory.

    Evals must not call this: a shared file would leak one case's tickets into the next.
    """
    return TicketStore(settings.ticket_db)
