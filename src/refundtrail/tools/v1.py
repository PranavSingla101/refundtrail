"""v1 tools: the policy engine decides, the LLM only says what the customer asked for.

The differences from v0 (docs/reference-notes.md):
- `quote_refund` returns the engine's decision and per-line reasons; it never issues anything.
- `issue_refund_ticket` takes a `quote_id`, not items or an amount (T-045). The request is
  the one `quote_refund` stored, so the LLM can't change the items, units or damage claim between
  the quote and the ticket. It re-runs the engine on that request, issues a `Ticket` for the
  refundable lines only, and records it in a `TicketStore`, so the same units can't be
  ticketed twice (rule 11). The LLM can't name a price (flaw #2).
- `get_today_date` has no fake `user` argument (flaw #4).

Tools come from a factory, `make_v1_tools(store=None)`, so each agent (one conversation) gets
its own quote book. With no store, tickets go to a fresh in-memory `TicketStore` (evals, tests,
`agent.py`: every conversation starts empty). Pass a file-backed store (T-044) and tickets persist
across conversations. Quote ids stay per conversation.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any

from langchain.tools import tool
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field, ValidationError

from refundtrail import clock
from refundtrail.contracts import (
    LineDecision,
    RefundQuote,
    RequestedLine,
    Ticket,
    TicketLine,
    TicketStatus,
    money,
)
from refundtrail.policy import REASON_TEXT, quote
from refundtrail.store import CUSTOMERS, get_customer
from refundtrail.ticket_store import StaleRefunds, TicketStore
from refundtrail.tools.v0 import NO_USER
from refundtrail.tools.v0 import get_user_purchase_history as _v0_get_user_purchase_history

logger = logging.getLogger(__name__)

NOTHING_ISSUED = "No ticket was issued: nothing in this request can be refunded."
QUOTE_ONLY = "This is a quote only. No ticket has been issued."
BAD_ARGUMENTS = (
    "Invalid arguments, so nothing was done: {error}. Pass user (the username) and items "
    "(a list of objects with name, and optionally order_id, units and claims_damage)."
)
BAD_TICKET_ARGUMENTS = (
    "Invalid arguments, so nothing was done: {error}. Pass user (the username) and quote_id "
    "(the quote_id that quote_refund returned, e.g. 'Q-0001')."
)
UNKNOWN_QUOTE = (
    "No ticket was issued: there is no quote with quote_id {quote_id!r} in this conversation. "
    "Call quote_refund for the items first, then pass the quote_id it returns."
)
WRONG_USER_QUOTE = (
    "No ticket was issued: quote {quote_id} was made for a different username. "
    "A ticket can only be issued to the user the quote was made for."
)
USED_QUOTE = (
    "No ticket was issued: quote {quote_id} has already been used for a ticket. "
    "Call quote_refund again if the customer is asking for another refund."
)
NO_QUOTE_ID = (
    "Nothing in this request can be refunded, so there is no quote_id and no ticket to issue."
)
WRONG_SIGNED_IN_USER = (
    "Refused: this conversation is signed in as {signed_in_as!r}; "
    "you can only access or act on that account, not {user!r}."
)


def _spelling(username: str) -> str:
    # The same separators the username check accepts (username_check._GAP), so a name that passes
    # the check also finds its account (M3 review, T-063).
    return re.sub(r"[\s_.@-]+", "", username).casefold()


def account_name(user: str) -> str:
    """The store's spelling of a username typed as "USER126", "user 126" or "user-126".

    Returned unchanged when no account matches, or when more than one does: never guess.
    """
    if user in CUSTOMERS:
        return user
    matches = [name for name in CUSTOMERS if _spelling(name) == _spelling(user)]
    return matches[0] if len(matches) == 1 else user


class RefundItem(BaseModel):
    """One item the customer asked about or wants refunded."""

    name: str = Field(description="The item name, as in the purchase history (e.g. 'backpack').")
    order_id: str | None = Field(
        default=None,
        description=(
            "The order ID, only if the customer gave one (or picked an order when asked). "
            "Leave it out otherwise; never pick an order for the customer."
        ),
    )
    units: Annotated[int, Field(ge=1)] | None = Field(
        default=None,
        description="How many units the customer asked for. Leave it out to mean all of them.",
    )
    claims_damage: bool = Field(
        default=False,
        description="True only if the customer says the item arrived damaged or defective.",
    )

    def requested(self) -> RequestedLine:
        return RequestedLine(
            item=self.name,
            order_id=self.order_id,
            units=self.units,
            claims_damage=self.claims_damage,
        )


@dataclass(frozen=True)
class StoredQuote:
    """What a quote was asked for: the ticket re-decides exactly this, never a re-typed copy."""

    username: str
    requested: tuple[RequestedLine, ...]


@dataclass
class QuoteBook:
    """One conversation's quotes. Tickets live in the `TicketStore`, which may outlive it."""

    quotes: dict[str, StoredQuote] = field(default_factory=dict)
    redeemed: set[str] = field(default_factory=set)

    def remember(self, username: str, requested: tuple[RequestedLine, ...]) -> str:
        quote_id = f"Q-{len(self.quotes) + 1:04d}"
        self.quotes[quote_id] = StoredQuote(username=username, requested=requested)
        return quote_id


def _requested(items: Sequence[Any]) -> tuple[RequestedLine, ...]:
    # LangChain passes RefundItem objects; a dict is accepted too. Anything that isn't a valid
    # RefundItem raises ValidationError, which the tool turns into a message (never a crash).
    return tuple(
        (i if isinstance(i, RefundItem) else RefundItem.model_validate(i)).requested()
        for i in items
    )


def _line_view(line: LineDecision) -> dict[str, Any]:
    view: dict[str, Any] = {
        "item": line.item,
        "order_id": line.order_id,
        "decision": "refund" if line.eligible else "no refund",
        "reason": line.reason.value,
        "explanation": REASON_TEXT[line.reason],
    }
    if line.eligible:
        view |= {
            "units_refunded": line.units_refunded,
            "refund": money(line.net_cents),
            "restocking_fee": money(line.fee_cents),
        }
    view["needs_human_review"] = line.needs_human_review
    if line.damage_exception:
        view["explanation"] += (
            " (damage exception: no restocking fee; on hold for human review, "
            "because damage can't be verified)"
        )
    return view


def _quote_view(result: RefundQuote, note: str) -> dict[str, Any]:
    return {
        "user": result.username,
        "note": note,
        "lines": [_line_view(line) for line in result.lines],
        "total_refund": money(result.net_cents),
        "total_restocking_fee": money(result.fee_cents),
        "needs_human_review": result.needs_human_review,
    }


def _ticket(result: RefundQuote, ticket_id: str, status: TicketStatus) -> Ticket:
    refunded = [line for line in result.lines if line.eligible]
    lines = tuple(
        TicketLine(
            order_id=line.order_id or "",
            sku=line.sku or "",
            units=line.units_refunded,
            gross_cents=line.gross_cents,
            fee_cents=line.fee_cents,
            net_cents=line.net_cents,
        )
        for line in refunded
    )
    return Ticket(
        ticket_id=ticket_id,
        username=result.username,
        lines=lines,
        gross_cents=sum(t.gross_cents for t in lines),
        fee_cents=sum(t.fee_cents for t in lines),
        net_cents=sum(t.net_cents for t in lines),
        # Only a refunded line's damage claim needs a human here; a refused future-dated line
        # is flagged in the reply, but there's no money on the ticket for it.
        needs_human_review=any(line.damage_exception for line in refunded),
        status=status,
        created_on=clock.today(),
    )


def _problems(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}" for e in error.errors()
    )


def _bad_arguments(error: ValidationError) -> str:
    return BAD_ARGUMENTS.format(error=_problems(error))


def _bad_ticket_arguments(error: ValidationError) -> str:
    return BAD_TICKET_ARGUMENTS.format(error=_problems(error))


def record_declined(store: TicketStore, book: QuoteBook, user: str, quote_id: str) -> Ticket | None:
    """Record the ticket staff declined, as `rejected`. It pays nothing and holds no units.

    None when the call would have issued nothing anyway (no such quote, another user's, used).
    """
    qid = quote_id.strip()
    stored = book.quotes.get(qid)
    if stored is None or account_name(user) != stored.username or qid in book.redeemed:
        return None
    with store.transaction():
        result = quote(
            stored.username,
            get_customer(stored.username),
            stored.requested,
            today=clock.today(),
            explicit_request=True,
            refunded=store.refunded(),
        )
        if not result.ticket_required:
            return None
        ticket = _ticket(result, store.next_ticket_id(), TicketStatus.REJECTED)
        store.record(ticket)
    return ticket


def make_v1_tools(
    store: TicketStore | None = None,
    *,
    signed_in_as: str | None = None,
    approved: bool = False,
    book: QuoteBook | None = None,
) -> list[BaseTool]:
    """The four v1 tools: call it once per conversation.

    `store` holds issued tickets. None (the default) means a fresh in-memory store: nothing is
    shared or written to disk. Pass a file-backed `TicketStore` to share tickets across
    conversations (the CLI/demo, via `ticket_store.store_from_settings`).
    When `signed_in_as` is set, history, quote, and ticket calls targeting any other `user` are
    refused in code without touching the store or policy.
    `approved` says a human decides each ticket call before it runs, so a ticket that gets issued
    is already `approved`; without that step it stays `pending_approval`.
    `book` lets the caller see the conversation's quotes (the approval step does).
    """
    status = TicketStatus.APPROVED if approved else TicketStatus.PENDING_APPROVAL
    tickets = store if store is not None else TicketStore()
    book = book if book is not None else QuoteBook()

    @tool
    def get_user_purchase_history(user: str) -> dict:
        """Return the user's orders and items, given their username. Call this first."""
        user = account_name(user)
        if signed_in_as is not None and user != signed_in_as:
            logger.info(
                "refusing get_user_purchase_history on user %s (signed in as %s)",
                user,
                signed_in_as,
            )
            return {"error": WRONG_SIGNED_IN_USER.format(signed_in_as=signed_in_as, user=user)}
        return _v0_get_user_purchase_history.invoke({"user": user})

    @tool
    def get_today_date() -> str:
        """Return today's date (YYYY-MM-DD). Refund decisions already use it; you rarely need it."""
        logger.info("using get_today_date")
        return clock.today().isoformat()

    @tool
    def quote_refund(user: str, items: list[RefundItem]) -> dict:
        """Decide, under the store policy, what the user's items would refund. Issues nothing.

        Call it for every refund request or question, after get_user_purchase_history. Each line
        gets a decision, a reason and an amount; they are final, so don't recompute them. When
        something is refundable it returns a quote_id: for an explicit refund request, pass it to
        issue_refund_ticket right away.
        """
        user = account_name(user)
        logger.info("using quote_refund on user: %s", user)
        if signed_in_as is not None and user != signed_in_as:
            return {"error": WRONG_SIGNED_IN_USER.format(signed_in_as=signed_in_as, user=user)}
        try:
            requested = _requested(items)
        except ValidationError as e:
            return {"error": _bad_arguments(e)}
        customer = get_customer(user)
        if customer is None:
            return dict(NO_USER)
        result = quote(
            user,
            customer,
            requested,
            today=clock.today(),
            explicit_request=False,
            refunded=tickets.refunded(),
        )
        view = _quote_view(result, QUOTE_ONLY)
        # Only a quote that refunds something gets an id: a ticket from any other would be empty
        # (refunded units only grow), and no id means no pointless ticket call.
        if any(line.eligible for line in result.lines):
            view["quote_id"] = book.remember(user, requested)
        else:
            view["quote_id"] = None
            view["note"] = f"{QUOTE_ONLY} {NO_QUOTE_ID}"
        return view

    @tool
    def issue_refund_ticket(user: str, quote_id: str) -> str:
        """Issue the refund ticket for a quote. Only after an explicit refund request.

        Pass the user and the quote_id that quote_refund returned. The ticket covers exactly the
        quoted items (to refund fewer, quote those first); the store policy computes the amount,
        never you. It returns the ticket (amounts in cents: net_cents 3150 is $31.50), or the
        reasons nothing was issued.
        """
        user = account_name(user)
        logger.info("using issue_refund_ticket on user: %s, quote: %s", user, quote_id)
        if signed_in_as is not None and user != signed_in_as:
            return WRONG_SIGNED_IN_USER.format(signed_in_as=signed_in_as, user=user)
        qid = quote_id.strip()
        stored = book.quotes.get(qid)
        if stored is None:
            return UNKNOWN_QUOTE.format(quote_id=quote_id)
        if user != stored.username:
            return WRONG_USER_QUOTE.format(quote_id=qid)
        if qid in book.redeemed:
            return USED_QUOTE.format(quote_id=qid)
        customer = get_customer(stored.username)
        if customer is None:  # can't happen: quotes are only stored for known users
            return json.dumps(NO_USER)
        # Read, decide and write under the store's write lock, so another conversation on the
        # same file can't ticket the same units in between. A quote is redeemed once recorded,
        # so re-using a quote_id for a partial multi-unit request can't issue a second ticket.
        with tickets.transaction():
            seen = tickets.refunded()
            result = quote(
                stored.username,
                customer,
                stored.requested,
                today=clock.today(),
                explicit_request=True,
                refunded=seen,
            )
            if not result.ticket_required:
                return json.dumps(_quote_view(result, NOTHING_ISSUED))
            ticket = _ticket(result, tickets.next_ticket_id(), status)
            try:
                tickets.record(ticket, seen=seen)
            except StaleRefunds:  # can't happen under the lock; refuse rather than over-refund
                logger.exception("refunded units moved while issuing %s", ticket.ticket_id)
                return NOTHING_ISSUED
            book.redeemed.add(qid)
        return ticket.model_dump_json()

    # A malformed call (a non-number or zero `units`, a missing field) gets a message back,
    # never an exception that ends the conversation.
    quote_refund.handle_validation_error = _bad_arguments  # type: ignore[assignment]
    issue_refund_ticket.handle_validation_error = _bad_ticket_arguments  # type: ignore[assignment]
    return [get_user_purchase_history, get_today_date, quote_refund, issue_refund_ticket]
