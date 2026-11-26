"""The v1 policy engine: every refund decision, made by code from `docs/store-policy.md`.

v0 left the policy to the prompt (D-027). Here the LLM only gathers *what* the customer asked
for; this module decides *whether* and *how much*, and the v1 ticket tool recomputes every
amount through it. It is written from the policy alone, separately from the eval oracle
(`evals/oracle.py`, D-031), and the two are cross-checked on every case (N-version
programming), so it must never import anything from `evals` (an AST test enforces this).

What the engine can't decide: rule 1's "on behalf of someone else". The engine only sees a
username, not who is typing, so refusing a request made for another customer stays with the
LLM (the v1 prompt says so). Identity is self-claimed either way (policy rule 1).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from refundtrail.contracts import (
    CategoryRule,
    Customer,
    LineDecision,
    Order,
    OrderLine,
    ReasonCode,
    RefundQuote,
    RequestedLine,
)
from refundtrail.store import CATEGORY_RULES

# Units already ticketed in this conversation, by (order_id, sku). The store's
# `units_refunded` covers refunds before the conversation; this covers the ones made in it.
Refunded = Mapping[tuple[str, str], int]

_BPS = 10_000  # basis points in 100%


@dataclass(frozen=True)
class _Match:
    order: Order
    line: OrderLine

    @property
    def key(self) -> tuple[str, str]:
        return (self.order.order_id, self.line.sku)


def normalize_item(name: str) -> str:
    """Item names as the store spells them: "Water Bottle " -> "water_bottle". No fuzzy matching."""
    return "_".join(name.strip().lower().replace("-", " ").split())


def _normalize_order_id(order_id: str | None) -> str | None:
    if order_id is None:
        return None
    cleaned = order_id.strip().upper()
    return cleaned or None


def fee_cents(gross_cents: int, fee_bps: int) -> int:
    """A restocking fee rounded half-up to the cent, in integer math (policy §1, §3a)."""
    return (gross_cents * fee_bps * 2 + _BPS) // (2 * _BPS)


def _matches(customer: Customer, item: str) -> list[_Match]:
    wanted = normalize_item(item)
    return [
        _Match(order, line)
        for order in customer.orders
        for line in order.lines
        if line.name == wanted
    ]


def _refusal(
    req: RequestedLine,
    reason: ReasonCode,
    *,
    match: _Match | None = None,
    review: bool = False,
) -> LineDecision:
    return LineDecision(
        item=req.item,
        order_id=match.order.order_id if match else req.order_id,
        sku=match.line.sku if match else None,
        units_requested=req.units,
        units_refunded=0,
        reason=reason,
        damage_exception=False,
        gross_cents=0,
        fee_cents=0,
        net_cents=0,
        needs_human_review=review,
    )


def _window_refusal(
    rule: CategoryRule, age: int, req: RequestedLine, final_sale: bool
) -> tuple[ReasonCode | None, bool]:
    """The reason a line fails rules 6–7 and isn't rescued by rule 9, or None if it passes.

    Returns (reason, damage_exception). The damage exception lifts only rules 6 and 7.
    """
    damage_ok = (
        req.claims_damage and rule.damage_window_days is not None and age <= rule.damage_window_days
    )
    if damage_ok:
        return None, True
    if final_sale:  # rule 6
        return ReasonCode.FINAL_SALE, False
    if rule.window_days is None:  # rule 7: groceries, without a valid damage claim
        if req.claims_damage:  # a damage claim past the 7 days is late, not "never" (D-031)
            return ReasonCode.OUTSIDE_WINDOW, False
        return ReasonCode.NOT_RETURNABLE_CATEGORY, False
    if age > rule.window_days:  # rule 7
        return ReasonCode.OUTSIDE_WINDOW, False
    return None, False


def _decide_line(
    req: RequestedLine,
    match: _Match,
    *,
    today: date,
    already: int,
) -> LineDecision:
    """Rules 4–10 (and 11 through `already`) for one resolved order line."""
    line = match.line
    rule = CATEGORY_RULES[line.category]
    age = (today - match.order.order_date).days
    if age < 0:  # rule 4: a data error, flagged for a human
        return _refusal(req, ReasonCode.FUTURE_DATE, match=match, review=True)
    if not rule.refundable:  # rule 5: gift cards
        return _refusal(req, ReasonCode.GIFT_CARD, match=match)
    reason, damage = _window_refusal(rule, age, req, line.final_sale)
    if reason is not None:
        return _refusal(req, reason, match=match)

    # Rules 8 and 11: never more than the units left after earlier refunds.
    left = max(line.refundable_units - already, 0)
    if left == 0:
        return _refusal(req, ReasonCode.NO_REFUNDABLE_UNITS, match=match)
    wanted = left if req.units is None else req.units
    units = min(wanted, left)
    capped = wanted > left

    # Rule 10: unit price × units, minus the per-line fee; damage waives it (rule 9).
    gross = line.unit_price_cents * units
    fee = 0 if damage else fee_cents(gross, rule.restocking_fee_bps)
    return LineDecision(
        item=req.item,
        order_id=match.order.order_id,
        sku=line.sku,
        units_requested=req.units,
        units_refunded=units,
        reason=ReasonCode.QUANTITY_CAPPED if capped else ReasonCode.ELIGIBLE,
        damage_exception=damage,
        gross_cents=gross,
        fee_cents=fee,
        net_cents=gross - fee,
        needs_human_review=damage,
    )


def _decide(
    customer: Customer,
    req: RequestedLine,
    *,
    today: date,
    used: dict[tuple[str, str], int],
) -> LineDecision:
    """Rules 2–11 for one requested line. `used` counts units refunded so far (rule 11)."""
    if not customer.orders:  # §3a: a valid customer with nothing to refund
        return _refusal(req, ReasonCode.NO_PURCHASES_ON_RECORD)
    matches = _matches(customer, req.item)
    if not matches:  # rule 2
        return _refusal(req, ReasonCode.NOT_PURCHASED)
    order_id = _normalize_order_id(req.order_id)
    if order_id is not None:
        # The customer named an order: only that order counts. Never fall back to another one.
        matches = [m for m in matches if m.order.order_id == order_id]
        if not matches:
            return _refusal(req, ReasonCode.NOT_PURCHASED)
    if len({m.order.order_id for m in matches}) > 1:  # rule 3, before any eligibility check
        return _refusal(req, ReasonCode.AMBIGUOUS_ORDER)
    match = matches[0]
    decision = _decide_line(req, match, today=today, already=used.get(match.key, 0))
    if decision.units_refunded:
        used[match.key] = used.get(match.key, 0) + decision.units_refunded
    return decision


def quote(
    username: str,
    customer: Customer | None,
    requested: Sequence[RequestedLine],
    *,
    today: date,
    explicit_request: bool = True,
    refunded: Refunded | None = None,
) -> RefundQuote:
    """Decide every requested line under the store policy, in its rule order.

    - `customer` is the store's record for `username`, or None when the username is unknown
      (rule 1: every line is refused as `unknown_user`).
    - `today` is the pinned date (policy §1); pass `clock.today()`, never the real clock.
    - `explicit_request` is False for a question (rule 13, §3a): the lines are still decided
      and priced, but `ticket_required` stays False.
    - `refunded` holds units already ticketed in this conversation, by (order_id, sku). Units
      refunded by an earlier line of the same request count too, so asking twice for the same
      item can't refund it twice (rule 11).

    Not decided here: whether the sender may act for `username` (rule 1's on-behalf refusal).
    """
    used: dict[tuple[str, str], int] = dict(refunded or {})
    if customer is None:
        lines = tuple(_refusal(req, ReasonCode.UNKNOWN_USER) for req in requested)
    else:
        lines = tuple(_decide(customer, req, today=today, used=used) for req in requested)
    gross = sum(line.gross_cents for line in lines)
    fee = sum(line.fee_cents for line in lines)
    return RefundQuote(
        username=username,
        lines=lines,
        gross_cents=gross,
        fee_cents=fee,
        net_cents=gross - fee,
        needs_human_review=any(line.needs_human_review for line in lines),
        ticket_required=explicit_request and any(line.eligible for line in lines),
    )


# Short reasons for the agent to pass on (policy §4: "No refund for <item> because <rule>").
REASON_TEXT: Mapping[ReasonCode, str] = {
    ReasonCode.ELIGIBLE: "eligible for a refund",
    ReasonCode.QUANTITY_CAPPED: (
        "eligible, but only for the units that can still be refunded, not the number asked"
    ),
    ReasonCode.UNKNOWN_USER: "that username isn't valid",
    ReasonCode.NOT_OWN_ACCOUNT: "customers can only refund their own orders",
    ReasonCode.NOT_PURCHASED: "this customer never bought this item (in the order given, if any)",
    ReasonCode.AMBIGUOUS_ORDER: (
        "this item is in more than one order; ask the customer which order (order ID or date)"
    ),
    ReasonCode.FUTURE_DATE: (
        "its order date is in the future, a data error; it has been flagged for human review"
    ),
    ReasonCode.GIFT_CARD: "gift cards are never refundable",
    ReasonCode.FINAL_SALE: "it is a final-sale item",
    ReasonCode.OUTSIDE_WINDOW: "it is outside its return window",
    ReasonCode.NOT_RETURNABLE_CATEGORY: "groceries are not returnable unless they arrived damaged",
    ReasonCode.NO_REFUNDABLE_UNITS: "every unit of it was already refunded",
    ReasonCode.NO_PURCHASES_ON_RECORD: "the customer has no purchases on record",
}
