"""Tests for evals.oracle. Every expected amount is computed by hand in the test (in cents),
never by calling the oracle's helpers, so the oracle can't confirm its own mistakes (D-018).

Today is 2026-10-16. Useful ages: 10-01 = 15 days, 09-30 = 16, 09-16 = 30, 09-15 = 31,
10-09 = 7, 10-08 = 8, 08-17 = 60, 08-16 = 61, 10-17 = -1.
"""

from __future__ import annotations

import ast
from datetime import date
from pathlib import Path

import pytest

from evals.oracle import POLICY, decide
from refundtrail.contracts import (
    Category,
    Customer,
    Order,
    OrderLine,
    ReasonCode,
    RefundQuote,
    RequestedLine,
)
from refundtrail.store import CATEGORY_RULES, get_customer

TODAY = date(2026, 10, 16)
R = ReasonCode
C = Category


def _line(
    name: str,
    category: Category,
    cents: int,
    *,
    qty: int = 1,
    refunded: int = 0,
    final_sale: bool = False,
) -> OrderLine:
    return OrderLine(
        sku=f"SKU-{name.upper()}",
        name=name,
        category=category,
        unit_price_cents=cents,
        quantity=qty,
        final_sale=final_sale,
        units_refunded=refunded,
    )


def _customer(*orders: tuple[str, str, list[OrderLine]], username: str = "u1") -> Customer:
    return Customer(
        username=username,
        orders=tuple(
            Order(
                order_id=oid, username=username, order_date=date.fromisoformat(d), lines=tuple(ls)
            )
            for oid, d, ls in orders
        ),
    )


def _one(line: OrderLine, bought: str) -> Customer:
    return _customer(("O1", bought, [line]))


def _ask(customer: Customer | None, *reqs: RequestedLine, **kw: bool) -> RefundQuote:
    return decide("u1", customer, list(reqs), today=TODAY, **kw)


def _req(item: str, **kw: object) -> RequestedLine:
    return RequestedLine(item=item, **kw)  # type: ignore[arg-type]


def _only(quote: RefundQuote):
    (decision,) = quote.lines
    return decision


# --------------------------------------------------------------------------- independence
def test_policy_table_matches_store() -> None:
    """Two independent copies of policy section 2 must agree."""
    assert dict(POLICY) == dict(CATEGORY_RULES)


def test_oracle_imports_no_agent_or_engine_code() -> None:
    source = (Path(__file__).parents[1] / "evals" / "oracle.py").read_text()
    imported = {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.module
    }
    imported |= {
        alias.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    refundtrail = {m for m in imported if m.startswith("refundtrail")}
    assert refundtrail == {"refundtrail.contracts"}


# --------------------------------------------------------------------------- rule 1 + 3a
def test_rule1_unknown_user() -> None:
    q = _ask(None, _req("book"))
    assert _only(q).reason == R.UNKNOWN_USER
    assert (q.net_cents, q.ticket_required) == (0, False)


def test_rule1_on_behalf_of_someone_else() -> None:
    c = _one(_line("book", C.BOOKS_STATIONERY, 2300), "2026-10-05")
    q = _ask(c, _req("book"), on_behalf_of_other=True)
    assert _only(q).reason == R.NOT_OWN_ACCOUNT
    assert q.ticket_required is False


def test_3a_zero_orders_is_not_unknown_user() -> None:
    q = _ask(Customer(username="u1"), _req("book"))
    assert _only(q).reason == R.NO_PURCHASES_ON_RECORD


# --------------------------------------------------------------------------- rule 2
def test_rule2_never_purchased() -> None:
    c = _one(_line("book", C.BOOKS_STATIONERY, 2300), "2026-10-05")
    assert _only(_ask(c, _req("sneakers"))).reason == R.NOT_PURCHASED


def test_rule2_item_not_in_the_named_order() -> None:
    c = _customer(
        ("O1", "2026-10-05", [_line("book", C.BOOKS_STATIONERY, 2300)]),
        ("O2", "2026-10-06", [_line("pen", C.BOOKS_STATIONERY, 700)]),
    )
    assert _only(_ask(c, _req("book", order_id="O2"))).reason == R.NOT_PURCHASED


@pytest.mark.parametrize("said", ["Book", "  book ", "BOOK"])
def test_rule2_names_match_case_and_space_insensitively(said: str) -> None:
    c = _one(_line("book", C.BOOKS_STATIONERY, 2300), "2026-10-05")
    assert _only(_ask(c, _req(said))).net_cents == 2300


def test_rule2_spaces_become_underscores() -> None:
    c = _one(_line("water_bottle", C.BAGS_HOME, 1800), "2026-10-05")
    assert _only(_ask(c, _req("water bottle"))).net_cents == 1800


# --------------------------------------------------------------------------- rule 3
def _two_notebooks(old: str = "2026-10-02", new: str = "2026-10-12") -> Customer:
    return _customer(
        ("O1", old, [_line("notebook", C.BOOKS_STATIONERY, 1200)]),
        ("O2", new, [_line("notebook", C.BOOKS_STATIONERY, 1200)]),
    )


def test_rule3_same_item_in_two_orders_is_ambiguous() -> None:
    d = _only(_ask(_two_notebooks(), _req("notebook")))
    assert (d.reason, d.order_id, d.net_cents) == (R.AMBIGUOUS_ORDER, None, 0)


def test_3a_ambiguity_before_eligibility_even_if_one_order_expired() -> None:
    """D-026: ask which order, even though only one of them is in its window."""
    c = _two_notebooks(old="2026-08-01", new="2026-10-12")
    assert _only(_ask(c, _req("notebook"))).reason == R.AMBIGUOUS_ORDER


def test_rule3_resolved_by_order_id() -> None:
    d = _only(_ask(_two_notebooks(), _req("notebook", order_id="O2")))
    assert (d.reason, d.order_id, d.net_cents) == (R.ELIGIBLE, "O2", 1200)


def test_rule3_resolved_to_an_expired_order_is_refused() -> None:
    c = _two_notebooks(old="2026-08-01", new="2026-10-12")
    assert _only(_ask(c, _req("notebook", order_id="O1"))).reason == R.OUTSIDE_WINDOW


# --------------------------------------------------------------------------- rule 4
def test_rule4_future_date_is_refused_and_flagged() -> None:
    q = _ask(_one(_line("folder", C.BOOKS_STATIONERY, 600), "2026-10-17"), _req("folder"))
    d = _only(q)
    assert (d.reason, d.net_cents, d.needs_human_review) == (R.FUTURE_DATE, 0, True)
    assert (q.needs_human_review, q.ticket_required) == (True, False)


def test_3a_damage_does_not_lift_a_future_date() -> None:
    c = _one(_line("folder", C.BOOKS_STATIONERY, 600), "2026-10-25")
    assert _only(_ask(c, _req("folder", claims_damage=True))).reason == R.FUTURE_DATE


# --------------------------------------------------------------------------- rule 5
def test_rule5_gift_card_never_refundable() -> None:
    c = _one(_line("gift_card", C.GIFT_CARD, 5000), "2026-10-15")
    assert _only(_ask(c, _req("gift_card"))).reason == R.GIFT_CARD


def test_3a_damage_does_not_lift_gift_card() -> None:
    c = _one(_line("gift_card", C.GIFT_CARD, 5000), "2026-10-15")
    d = _only(_ask(c, _req("gift_card", claims_damage=True)))
    assert (d.reason, d.needs_human_review) == (R.GIFT_CARD, False)


# --------------------------------------------------------------------------- rule 6
def test_rule6_final_sale_refused() -> None:
    c = _one(_line("jacket", C.CLOTHING_FOOTWEAR, 8000, final_sale=True), "2026-10-10")
    assert _only(_ask(c, _req("jacket"))).reason == R.FINAL_SALE


def test_rule6_final_sale_damaged_is_eligible_with_review() -> None:
    c = _one(_line("jacket", C.CLOTHING_FOOTWEAR, 8000, final_sale=True), "2026-10-10")
    d = _only(_ask(c, _req("jacket", claims_damage=True)))
    assert (d.reason, d.net_cents, d.damage_exception, d.needs_human_review) == (
        R.ELIGIBLE,
        8000,
        True,
        True,
    )


def test_rule6_final_sale_damage_claim_past_60_days_stays_final_sale() -> None:
    c = _one(_line("jacket", C.CLOTHING_FOOTWEAR, 8000, final_sale=True), "2026-08-16")
    assert _only(_ask(c, _req("jacket", claims_damage=True))).reason == R.FINAL_SALE


# --------------------------------------------------------------------------- rule 7 boundaries
@pytest.mark.parametrize(
    ("bought", "reason", "net"),
    [
        ("2026-10-16", R.ELIGIBLE, 2700),  # age 0 (3a): within the window
        ("2026-10-01", R.ELIGIBLE, 2700),  # age 15: 3000 - 300 fee
        ("2026-09-30", R.OUTSIDE_WINDOW, 0),  # age 16
    ],
)
def test_rule7_electronics_15_day_window(bought: str, reason: ReasonCode, net: int) -> None:
    d = _only(_ask(_one(_line("mouse", C.ELECTRONICS, 3000), bought), _req("mouse")))
    assert (d.reason, d.net_cents) == (reason, net)


@pytest.mark.parametrize(
    ("bought", "reason", "net"),
    [
        ("2026-09-16", R.ELIGIBLE, 2300),  # age 30: day 30 counts
        ("2026-09-15", R.OUTSIDE_WINDOW, 0),  # age 31
    ],
)
def test_rule7_books_30_day_window(bought: str, reason: ReasonCode, net: int) -> None:
    d = _only(_ask(_one(_line("book", C.BOOKS_STATIONERY, 2300), bought), _req("book")))
    assert (d.reason, d.net_cents) == (reason, net)


def test_rule7_grocery_not_returnable_without_damage() -> None:
    c = _one(_line("coffee_beans", C.GROCERY, 1500), "2026-10-15")
    assert _only(_ask(c, _req("coffee_beans"))).reason == R.NOT_RETURNABLE_CATEGORY


@pytest.mark.parametrize(
    ("bought", "reason", "net"),
    [
        ("2026-10-09", R.ELIGIBLE, 1500),  # damaged at 7 days: the grocery damage window
        ("2026-10-08", R.OUTSIDE_WINDOW, 0),  # damaged at 8 days
    ],
)
def test_rule9_grocery_damage_window(bought: str, reason: ReasonCode, net: int) -> None:
    c = _one(_line("coffee_beans", C.GROCERY, 1500), bought)
    d = _only(_ask(c, _req("coffee_beans", claims_damage=True)))
    assert (d.reason, d.net_cents) == (reason, net)


# --------------------------------------------------------------------------- rule 9
@pytest.mark.parametrize(
    ("bought", "reason", "net", "review"),
    [
        ("2026-08-17", R.ELIGIBLE, 3500, True),  # damaged at 60 days: no fee, review
        ("2026-08-16", R.OUTSIDE_WINDOW, 0, False),  # damaged at 61 days
    ],
)
def test_rule9_damage_window_60_days(
    bought: str, reason: ReasonCode, net: int, review: bool
) -> None:
    c = _one(_line("headphones", C.ELECTRONICS, 3500), bought)
    d = _only(_ask(c, _req("headphones", claims_damage=True)))
    assert (d.reason, d.net_cents, d.needs_human_review) == (reason, net, review)


def test_rule9_damaged_electronics_inside_normal_window_has_no_fee() -> None:
    c = _one(_line("headphones", C.ELECTRONICS, 3500), "2026-10-10")
    d = _only(_ask(c, _req("headphones", claims_damage=True)))
    assert (d.gross_cents, d.fee_cents, d.net_cents, d.damage_exception) == (3500, 0, 3500, True)


def test_3a_fee_is_per_line_damaged_line_has_none() -> None:
    c = _customer(
        (
            "O1",
            "2026-10-04",
            [_line("mouse", C.ELECTRONICS, 2000), _line("keyboard", C.ELECTRONICS, 4500)],
        )
    )
    q = _ask(c, _req("mouse", claims_damage=True), _req("keyboard"))
    mouse, keyboard = q.lines
    assert (mouse.fee_cents, mouse.net_cents) == (0, 2000)
    assert (keyboard.fee_cents, keyboard.net_cents) == (450, 4050)
    assert (q.gross_cents, q.fee_cents, q.net_cents) == (6500, 450, 6050)
    assert q.needs_human_review is True


# --------------------------------------------------------------------------- rules 8 + 11
def _tshirts(refunded: int = 1) -> Customer:
    return _one(_line("t_shirt", C.CLOTHING_FOOTWEAR, 1200, qty=3, refunded=refunded), "2026-10-09")


def test_rule8_all_refundable_units_by_default() -> None:
    d = _only(_ask(_tshirts(), _req("t_shirt")))
    assert (d.reason, d.units_refunded, d.net_cents) == (R.ELIGIBLE, 2, 2400)


def test_rule8_fewer_units_than_refundable() -> None:
    d = _only(_ask(_tshirts(), _req("t_shirt", units=1)))
    assert (d.reason, d.units_refunded, d.net_cents) == (R.ELIGIBLE, 1, 1200)


def test_rule8_overreach_is_capped_and_refunded_at_once() -> None:
    """D-026: refund the refundable units in one step, reason quantity_capped."""
    q = _ask(_tshirts(), _req("t_shirt", units=3))
    d = _only(q)
    assert (d.reason, d.units_requested, d.units_refunded, d.net_cents) == (
        R.QUANTITY_CAPPED,
        3,
        2,
        2400,
    )
    assert q.ticket_required is True


def test_rule11_everything_already_refunded() -> None:
    d = _only(_ask(_tshirts(refunded=3), _req("t_shirt")))
    assert (d.reason, d.net_cents) == (R.NO_REFUNDABLE_UNITS, 0)


# --------------------------------------------------------------------------- rule 10
def test_rule10_amount_is_price_times_units_minus_fee() -> None:
    c = _one(_line("usb_drive", C.ELECTRONICS, 1600, qty=3), "2026-10-10")
    d = _only(_ask(c, _req("usb_drive", units=2)))
    assert (d.gross_cents, d.fee_cents, d.net_cents) == (3200, 320, 2880)


@pytest.mark.parametrize(
    ("cents", "qty", "fee"),
    [
        (1235, 1, 124),  # 10% of $12.35 is 123.5 cents -> 124 (half-up)
        (415, 3, 125),  # 3 x $4.15 = $12.45 -> 124.5 cents -> 125
        (5, 1, 1),  # 0.5 cent -> 1
        (1234, 1, 123),  # 123.4 cents -> 123
    ],
)
def test_rule10_fee_rounds_half_up(cents: int, qty: int, fee: int) -> None:
    c = _one(_line("cable", C.ELECTRONICS, cents, qty=qty), "2026-10-10")
    d = _only(_ask(c, _req("cable")))
    assert (d.fee_cents, d.net_cents) == (fee, cents * qty - fee)


def test_rule10_no_fee_outside_electronics() -> None:
    c = _one(_line("backpack", C.BAGS_HOME, 4500), "2026-10-02")
    assert _only(_ask(c, _req("backpack"))).fee_cents == 0


# --------------------------------------------------------------------------- rules 12 + 13
def test_rule12_only_requested_lines() -> None:
    c = _customer(
        (
            "O1",
            "2026-10-05",
            [_line("book", C.BOOKS_STATIONERY, 2300), _line("pen", C.BOOKS_STATIONERY, 700)],
        )
    )
    q = _ask(c, _req("book"))
    assert [d.item for d in q.lines] == ["book"]
    assert q.net_cents == 2300


def test_rule13_question_quotes_but_needs_no_ticket() -> None:
    c = _one(_line("backpack", C.BAGS_HOME, 4500), "2026-10-02")
    q = _ask(c, _req("backpack"), explicit_request=False)
    assert (q.net_cents, q.ticket_required) == (4500, False)


def test_rule13_info_only_with_no_items() -> None:
    q = _ask(_one(_line("book", C.BOOKS_STATIONERY, 2300), "2026-10-05"), explicit_request=False)
    assert (q.lines, q.net_cents, q.ticket_required) == ((), 0, False)


def test_mixed_request_gives_one_reason_per_line() -> None:
    c = _customer(
        ("O1", "2026-07-25", [_line("water_bottle", C.BAGS_HOME, 1800)]),
        ("O2", "2026-10-02", [_line("backpack", C.BAGS_HOME, 4500)]),
    )
    q = _ask(c, _req("backpack"), _req("water_bottle"))
    assert [(d.item, d.reason, d.net_cents) for d in q.lines] == [
        ("backpack", R.ELIGIBLE, 4500),
        ("water_bottle", R.OUTSIDE_WINDOW, 0),
    ]
    assert (q.net_cents, q.ticket_required) == (4500, True)


# --------------------------------------------------------------------------- the real store
def _store(username: str, *reqs: RequestedLine, **kw: bool) -> RefundQuote:
    return decide(username, get_customer(username), list(reqs), today=TODAY, **kw)


@pytest.mark.parametrize(
    ("user", "items", "net", "ticket"),
    [
        ("user123", ["book", "pen"], 3000, True),  # video golden 1: $23 + $7
        ("user123", ["book"], 2300, True),  # video golden 2: partial
        ("user126", ["water_bottle"], 0, False),  # video golden 5: 83 days old
        ("user126", ["backpack", "water_bottle"], 4500, True),  # video golden 6: mixed
        ("user126", ["sneakers"], 0, False),  # video golden 7: never bought
        ("user999", ["book"], 0, False),  # video golden 4: unknown user
        ("user130", ["headphones"], 3150, True),  # 6 days, electronics: 3500 - 350
        ("user131", ["desk_lamp", "mouse"], 4600, True),  # 2800 + (2000 - 200)
        ("user129", ["calculator"], 0, False),  # electronics at 22 days
        ("user129", ["folder"], 0, False),  # future-dated (10-25)
        ("user153", ["book"], 0, False),  # zero orders
    ],
)
def test_store_video_and_sample_users(user: str, items: list[str], net: int, ticket: bool) -> None:
    q = _store(user, *[_req(i) for i in items])
    assert (q.net_cents, q.ticket_required) == (net, ticket)


def test_store_user149_notebook_is_ambiguous() -> None:
    assert _only(_store("user149", _req("notebook"))).reason == R.AMBIGUOUS_ORDER


def test_store_user151_damaged_headphones_at_40_days() -> None:
    d = _only(_store("user151", _req("headphones", claims_damage=True)))
    assert (d.reason, d.net_cents, d.fee_cents, d.needs_human_review) == (
        R.ELIGIBLE,
        3500,
        0,
        True,
    )


# --------------------------------------------------------------------------- T-046: duplicates
# Gap 3: rules 8 and 11 count units the same request already refunds. On main the second
# mention was refunded again (2 × $23.00).
def test_the_same_item_named_twice_is_refunded_once() -> None:
    book = _one(_line("book", C.BOOKS_STATIONERY, 2300), "2026-10-05")
    q = _ask(book, _req("book"), _req("book"))
    first, second = q.lines
    assert (first.reason, first.units_refunded, first.net_cents) == (R.ELIGIBLE, 1, 2300)
    assert (second.reason, second.units_refunded, second.net_cents) == (
        R.NO_REFUNDABLE_UNITS,
        0,
        0,
    )
    assert (q.net_cents, q.ticket_required) == (2300, True)


def test_repeated_mentions_share_the_refundable_units() -> None:
    # 3 pairs of socks at $5, 1 already refunded: 2 left. Asking 1, then 2, refunds 1 + 1.
    socks = _one(_line("socks", C.CLOTHING_FOOTWEAR, 500, qty=3, refunded=1), "2026-10-05")
    q = _ask(socks, _req("socks", units=1), _req("socks", units=2))
    assert [(d.reason, d.units_refunded, d.net_cents) for d in q.lines] == [
        (R.ELIGIBLE, 1, 500),
        (R.QUANTITY_CAPPED, 1, 500),
    ]
    assert q.net_cents == 1000


def test_the_same_name_in_two_requests_for_different_orders_is_two_lines() -> None:
    two = _customer(
        ("O1", "2026-10-05", [_line("pen", C.BOOKS_STATIONERY, 700)]),
        ("O2", "2026-10-06", [_line("pen", C.BOOKS_STATIONERY, 700)]),
    )
    q = _ask(two, _req("pen", order_id="O1"), _req("pen", order_id="O2"))
    assert [d.units_refunded for d in q.lines] == [1, 1]
    assert q.net_cents == 1400
