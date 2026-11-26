"""v1 tools: the policy engine decides, the LLM only says what the customer asked for.

The differences from v0 (docs/reference-notes.md):
- `quote_refund` returns the engine's decision and per-line reasons; it never issues anything.
- `issue_refund_ticket` takes the *items*, not an amount. It re-runs the engine, issues a
  `Ticket` for the refundable lines only, and records them in a per-conversation ledger, so the
  same units can't be ticketed twice (rule 11). The LLM can't name a price (flaw #2).
- `get_today_date` has no fake `user` argument (flaw #4).

Tools come from a factory, `make_v1_tools()`, so each agent (one conversation) gets a fresh
ledger. The ledger lives in memory only; tickets across sessions need the store of T-044.
"""

from __future__ import annotations

import json
import logging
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
from refundtrail.store import get_customer
from refundtrail.tools.v0 import NO_USER, get_user_purchase_history

logger = logging.getLogger(__name__)

NOTHING_ISSUED = "No ticket was issued: nothing in this request can be refunded."
QUOTE_ONLY = "This is a quote only. No ticket has been issued."
BAD_ARGUMENTS = (
    "Invalid arguments, so nothing was done: {error}. Pass user (the username) and items "
    "(a list of objects with name, and optionally order_id, units and claims_damage)."
)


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


@dataclass
class Ledger:
    """Units ticketed in this conversation, by (order_id, sku), and a ticket counter."""

    refunded: dict[tuple[str, str], int] = field(default_factory=dict)
    issued: int = 0

    def record(self, ticket: Ticket) -> None:
        self.issued += 1
        for line in ticket.lines:
            key = (line.order_id, line.sku)
            self.refunded[key] = self.refunded.get(key, 0) + line.units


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


def _ticket(result: RefundQuote, ledger: Ledger) -> Ticket:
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
        ticket_id=f"TKT-{ledger.issued + 1:04d}",
        username=result.username,
        lines=lines,
        gross_cents=sum(t.gross_cents for t in lines),
        fee_cents=sum(t.fee_cents for t in lines),
        net_cents=sum(t.net_cents for t in lines),
        # Only a refunded line's damage claim needs a human here; a refused future-dated line
        # is flagged in the reply, but there's no money on the ticket for it.
        needs_human_review=any(line.damage_exception for line in refunded),
        status=TicketStatus.PENDING_APPROVAL,
        created_on=clock.today(),
    )


def _bad_arguments(error: ValidationError) -> str:
    problems = "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}" for e in error.errors()
    )
    return BAD_ARGUMENTS.format(error=problems)


def make_v1_tools() -> list[BaseTool]:
    """The four v1 tools, sharing one fresh ledger: call it once per conversation."""
    ledger = Ledger()

    @tool
    def get_today_date() -> str:
        """Return today's date (YYYY-MM-DD). Refund decisions already use it; you rarely need it."""
        logger.info("using get_today_date")
        return clock.today().isoformat()

    @tool
    def quote_refund(user: str, items: list[RefundItem]) -> dict:
        """Decide, under the store policy, what the user's items would refund. Issues nothing.

        Call it for every refund request or question, after get_user_purchase_history. Each line
        gets a decision, a reason and an amount; they are final, so don't recompute them.
        """
        logger.info("using quote_refund on user: %s", user)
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
            refunded=ledger.refunded,
        )
        return _quote_view(result, QUOTE_ONLY)

    @tool
    def issue_refund_ticket(user: str, items: list[RefundItem]) -> str:
        """Issue a refund ticket for the user's items. Only after an explicit refund request.

        Pass the same items as in quote_refund. The amount is computed by the store policy, never
        by you; only refundable lines are put on the ticket. It returns the ticket (amounts in
        cents: net_cents 3150 is $31.50), or the reasons nothing was issued.
        """
        logger.info("using issue_refund_ticket on user: %s", user)
        try:
            requested = _requested(items)
        except ValidationError as e:
            return _bad_arguments(e)
        customer = get_customer(user)
        if customer is None:
            return json.dumps(NO_USER)
        result = quote(
            user,
            customer,
            requested,
            today=clock.today(),
            explicit_request=True,
            refunded=ledger.refunded,
        )
        if not result.ticket_required:
            return json.dumps(_quote_view(result, NOTHING_ISSUED))
        ticket = _ticket(result, ledger)
        ledger.record(ticket)
        return ticket.model_dump_json()

    for t in (quote_refund, issue_refund_ticket):
        # A malformed call (a non-number or zero `units`, a missing field) gets a message back,
        # never an exception that ends the conversation.
        t.handle_validation_error = _bad_arguments  # type: ignore[assignment]
    return [get_user_purchase_history, get_today_date, quote_refund, issue_refund_ticket]
