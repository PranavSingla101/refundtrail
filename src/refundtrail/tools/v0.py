"""v0 tools: the video's four tools, rebuilt on our store, with its weaknesses kept on purpose.

No code here checks a policy rule. The ticket trusts whatever amount the LLM passes
(docs/reference-notes.md flaw #2) and the calculator only sums unit prices. The prompt alone
enforces the policy (D-027); v1 (T-041) moves the rules into code, and T-042 compares the two.
The date tool keeps the video's fake `user` argument (flaw #4, removed in T-040).
"""

from __future__ import annotations

import logging
import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from langchain.tools import tool
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from refundtrail import clock
from refundtrail.contracts import Customer, OrderLine, money
from refundtrail.store import get_customer

logger = logging.getLogger(__name__)

# The video's exact wording; prompts and goldens key on it.
NO_USER = {"status": "there was no username found"}


class PurchaseItem(BaseModel):
    """One item the customer wants refunded."""

    name: str = Field(description="The item name, as the customer says it (e.g. 'book').")


def _line_view(line: OrderLine) -> dict[str, Any]:
    return {
        "name": line.name,
        "category": str(line.category),
        "unit_price": money(line.unit_price_cents),
        "quantity": line.quantity,
        "units_already_refunded": line.units_refunded,
        "final_sale": line.final_sale,
    }


def _norm(name: str) -> str:
    # Case and surrounding spaces only: "Book " finds "book". No fuzzy matching.
    return name.strip().lower()


def _first_line(customer: Customer, name: str) -> OrderLine | None:
    wanted = _norm(name)
    for order in customer.orders:
        for line in order.lines:
            if line.name == wanted:
                return line
    return None


def _item_name(item: PurchaseItem | dict[str, Any] | str) -> str:
    # LangChain normally passes PurchaseItem objects; accept dicts and strings so a malformed
    # call can never crash the tool (flaw #9).
    if isinstance(item, PurchaseItem):
        return item.name
    if isinstance(item, dict):
        return str(item.get("name", ""))
    return str(item)


@tool
def get_user_purchase_history(user: str) -> dict:
    """Return the user's orders and items, given their username. Call this first."""
    logger.info("using get_user_purchase_history on user: %s", user)
    customer = get_customer(user)
    if customer is None:
        return dict(NO_USER)
    return {
        "user": customer.username,
        "orders": [
            {
                "order_id": order.order_id,
                "order_date": order.order_date.isoformat(),
                "items": [_line_view(line) for line in order.lines],
            }
            for order in customer.orders
        ],
    }


@tool
def get_today_date(user: str) -> str:
    """Return today's date (YYYY-MM-DD). Call it after get_user_purchase_history for this user."""
    logger.info("using get_today_date on user: %s", user)
    return clock.today().isoformat()


@tool
def calculate_right_refund(user: str, items: list[PurchaseItem]) -> str | dict:
    """Return the refund value in dollars for the user's items. Pass only eligible items."""
    names = [_item_name(i) for i in items]
    logger.info("using calculate_right_refund on user: %s, items: %s", user, names)
    customer = get_customer(user)
    if customer is None:
        return dict(NO_USER)
    total_cents = 0
    for name in names:
        line = _first_line(customer, name)
        if line is not None:  # unknown names are skipped, as in the video
            total_cents += line.unit_price_cents
    return f"the value of the refund is: {money(total_cents)}"


def _dollars_to_cents(amount: float) -> int | None:
    if not math.isfinite(amount):
        return None
    return int(Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)


@tool
def issue_refund_ticket(user: str, refund_amount: float) -> str:
    """Issue a refund ticket for the user. refund_amount is in dollars (e.g. 30.0)."""
    logger.info("using issue_refund_ticket on user: %s, amount: %s", user, refund_amount)
    # Deliberately unvalidated (flaw #2): any user, any amount. Rounding is for display only.
    cents = _dollars_to_cents(refund_amount)
    shown = money(cents) if cents is not None else f"${refund_amount}"
    return f"a refund ticket has been issued successfully with the amount of {shown}"


V0_TOOLS: list[BaseTool] = [
    get_user_purchase_history,
    get_today_date,
    calculate_right_refund,
    issue_refund_ticket,
]
