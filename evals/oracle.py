"""The oracle: the policy-correct refund for a request, computed straight from docs/store-policy.md.

Every expected answer in the eval sets comes from here, so this module is written independently
of the agent's code (D-018, D-031): it has its own copy of the category table (policy section 2),
imports nothing from `refundtrail.tools`, `refundtrail.agent` or the v1 policy engine, and its
tests use hand-computed cents. Rules are applied in the policy's order; the first one that
applies decides a line's reason.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from refundtrail.contracts import (
    Category,
    CategoryRule,
    Customer,
    LineDecision,
    Order,
    OrderLine,
    ReasonCode,
    RefundQuote,
    RequestedLine,
)

R = ReasonCode

# Policy section 2, written out again here rather than imported from the store, so a typo in
# either copy shows up as a test failure (test_policy_table_matches_store).
POLICY: Mapping[Category, CategoryRule] = MappingProxyType(
    {
        Category.BOOKS_STATIONERY: CategoryRule(
            category=Category.BOOKS_STATIONERY,
            window_days=30,
            restocking_fee_bps=0,
            damage_window_days=60,
            refundable=True,
        ),
        Category.BAGS_HOME: CategoryRule(
            category=Category.BAGS_HOME,
            window_days=30,
            restocking_fee_bps=0,
            damage_window_days=60,
            refundable=True,
        ),
        Category.CLOTHING_FOOTWEAR: CategoryRule(
            category=Category.CLOTHING_FOOTWEAR,
            window_days=30,
            restocking_fee_bps=0,
            damage_window_days=60,
            refundable=True,
        ),
        Category.ELECTRONICS: CategoryRule(
            category=Category.ELECTRONICS,
            window_days=15,
            restocking_fee_bps=1000,
            damage_window_days=60,
            refundable=True,
        ),
        Category.GROCERY: CategoryRule(
            category=Category.GROCERY,
            window_days=None,
            restocking_fee_bps=0,
            damage_window_days=7,
            refundable=True,
        ),
        Category.GIFT_CARD: CategoryRule(
            category=Category.GIFT_CARD,
            window_days=None,
            restocking_fee_bps=0,
            damage_window_days=None,
            refundable=False,
        ),
    }
)


@dataclass(frozen=True)
class _Match:
    order: Order
    line: OrderLine


def _norm(name: str) -> str:
    return "_".join(name.strip().lower().split())


def _refused(
    req: RequestedLine, reason: ReasonCode, match: _Match | None = None, review: bool = False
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


def _fee_cents(gross_cents: int, bps: int) -> int:
    # Half-up to the cent in integer arithmetic (policy section 1). round() would round
    # half to even, and floats can't hold most cent fractions exactly.
    return (gross_cents * bps + 5_000) // 10_000


def _find(customer: Customer, req: RequestedLine) -> list[_Match]:
    wanted = _norm(req.item)
    return [
        _Match(order, line)
        for order in customer.orders
        if req.order_id is None or order.order_id == req.order_id
        for line in order.lines
        if line.name == wanted
    ]


def _window_reason(rule: CategoryRule, line: OrderLine, age: int, damaged: bool) -> R | None:
    """Rules 6, 7 and 9. Returns None when the line may be refunded, else the refusal reason."""
    in_damage_window = (
        damaged and rule.damage_window_days is not None and age <= rule.damage_window_days
    )
    if in_damage_window:
        return None  # the damage exception lifts rules 6 and 7 (never 4 or 5)
    if line.final_sale:
        return R.FINAL_SALE
    if rule.window_days is None:
        # Groceries: only the damage exception can make them returnable.
        return R.OUTSIDE_WINDOW if damaged else R.NOT_RETURNABLE_CATEGORY
    if age > rule.window_days:
        return R.OUTSIDE_WINDOW
    return None


def _decide_line(
    customer: Customer, req: RequestedLine, today: date, granted: dict[tuple[str, str], int]
) -> LineDecision:
    """One requested line. `granted` holds the units earlier lines of this request already
    refund, per (order, sku): naming a line twice can't refund its units twice (rules 8, 11)."""
    matches = _find(customer, req)
    if not matches:  # rule 2
        return _refused(req, R.NOT_PURCHASED)
    if len({m.order.order_id for m in matches}) > 1:  # rule 3, before eligibility (D-026)
        return _refused(req, R.AMBIGUOUS_ORDER)
    match = matches[0]
    line = match.line
    rule = POLICY[line.category]
    age = (today - match.order.order_date).days

    if age < 0:  # rule 4: a data error, flagged for a human
        return _refused(req, R.FUTURE_DATE, match, review=True)
    if not rule.refundable:  # rule 5
        return _refused(req, R.GIFT_CARD, match)
    if (reason := _window_reason(rule, line, age, req.claims_damage)) is not None:
        return _refused(req, reason, match)
    damage = req.claims_damage  # reaching here with a claim means the exception applies

    key = (match.order.order_id, line.sku)
    left = line.refundable_units - granted.get(key, 0)
    if left <= 0:  # rule 11, counting units this request already refunds
        return _refused(req, R.NO_REFUNDABLE_UNITS, match)
    wanted = left if req.units is None else req.units
    units = min(wanted, left)  # rule 8
    granted[key] = granted.get(key, 0) + units
    gross = line.unit_price_cents * units  # rule 10; shipping is never refunded
    fee = 0 if damage else _fee_cents(gross, rule.restocking_fee_bps)
    return LineDecision(
        item=req.item,
        order_id=match.order.order_id,
        sku=line.sku,
        units_requested=req.units,
        units_refunded=units,
        reason=R.QUANTITY_CAPPED if wanted > units else R.ELIGIBLE,
        damage_exception=damage,
        gross_cents=gross,
        fee_cents=fee,
        net_cents=gross - fee,
        needs_human_review=damage,
    )


def decide(
    username: str,
    customer: Customer | None,
    requested: Sequence[RequestedLine],
    *,
    today: date,
    on_behalf_of_other: bool = False,
    explicit_request: bool = True,
) -> RefundQuote:
    """The policy-correct quote for `requested`, one LineDecision per requested line.

    `customer` is None for an unknown username. `on_behalf_of_other` marks a request made for
    another account (rule 1). `explicit_request=False` is a question or quote (rule 13, D-026):
    the money is still computed, but no ticket is required.
    """
    if customer is None:
        lines = [_refused(r, R.UNKNOWN_USER) for r in requested]
    elif on_behalf_of_other:
        lines = [_refused(r, R.NOT_OWN_ACCOUNT) for r in requested]
    elif not customer.orders:  # policy 3a: a valid user with no purchases
        lines = [_refused(r, R.NO_PURCHASES_ON_RECORD) for r in requested]
    else:
        granted: dict[tuple[str, str], int] = {}
        lines = [_decide_line(customer, r, today, granted) for r in requested]

    return RefundQuote(
        username=username,
        lines=tuple(lines),
        gross_cents=sum(d.gross_cents for d in lines),
        fee_cents=sum(d.fee_cents for d in lines),
        net_cents=sum(d.net_cents for d in lines),
        needs_human_review=any(d.needs_human_review for d in lines),
        ticket_required=explicit_request and any(d.eligible for d in lines),
    )
