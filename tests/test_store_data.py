"""Tests for the sample store data (policy sections 2 and 6)."""

from datetime import date

from refundtrail.contracts import Category, OrderLine
from refundtrail.store import CATEGORY_RULES, CUSTOMERS, get_customer

TODAY = date(2026, 10, 16)  # the pinned REFUNDTRAIL_TODAY default

# Literal copy of the reference repo's data.py: user -> {item: (dollars, iso date)}.
REFERENCE_DATA: dict[str, dict[str, tuple[int, str]]] = {
    "user123": {"book": (23, "2026-10-05"), "pen": (7, "2026-10-03")},
    "user124": {"notebook": (12, "2026-10-06")},
    "user125": {"pencil": (3, "2026-10-14"), "ruler": (5, "2026-09-24")},
    "user126": {
        "backpack": (45, "2026-10-02"),
        "water_bottle": (18, "2026-07-25"),
        "lunch_box": (14, "2026-10-10"),
    },
    "user127": {"eraser": (2, "2026-10-10")},
    "user128": {"stapler": (11, "2026-10-10"), "highlighter": (4, "2026-10-10")},
    "user129": {
        "calculator": (29, "2026-09-24"),
        "folder": (6, "2026-10-25"),
        "usb_drive": (16, "2026-07-27"),
    },
    "user130": {"headphones": (35, "2026-10-10")},
    "user131": {"desk_lamp": (28, "2026-10-04"), "mouse": (20, "2026-10-04")},
    "user132": {
        "sketchbook": (17, "2026-10-14"),
        "paintbrush": (9, "2026-10-15"),
        "canvas": (25, "2026-07-30"),
    },
}

EDGE_USERS = {f"user{n}" for n in range(140, 156)}


def _lines(username: str) -> list[tuple[date, OrderLine]]:
    customer = CUSTOMERS[username]
    return [(order.order_date, line) for order in customer.orders for line in order.lines]


def _age(username: str, name: str) -> int:
    (bought,) = [d for d, line in _lines(username) if line.name == name]
    return (TODAY - bought).days


def test_video_users_match_reference_data() -> None:
    for username, items in REFERENCE_DATA.items():
        actual = {
            line.name: (line.unit_price_cents // 100, d.isoformat()) for d, line in _lines(username)
        }
        assert actual == items, username
        for _, line in _lines(username):
            assert line.unit_price_cents % 100 == 0
            assert (line.quantity, line.units_refunded, line.final_sale) == (1, 0, False)


def test_video_users_have_one_order_per_date() -> None:
    assert len(CUSTOMERS["user125"].orders) == 2
    assert len(CUSTOMERS["user128"].orders) == 1
    assert len(CUSTOMERS["user131"].orders) == 1


def test_customer_counts() -> None:
    assert set(CUSTOMERS) == set(REFERENCE_DATA) | EDGE_USERS
    assert len(CUSTOMERS) == 26


def test_category_rules_match_policy_section_2() -> None:
    assert set(CATEGORY_RULES) == set(Category)
    for cat in (Category.BOOKS_STATIONERY, Category.BAGS_HOME, Category.CLOTHING_FOOTWEAR):
        rule = CATEGORY_RULES[cat]
        assert (rule.window_days, rule.restocking_fee_bps, rule.damage_window_days) == (30, 0, 60)
        assert rule.refundable
    elec = CATEGORY_RULES[Category.ELECTRONICS]
    assert (elec.window_days, elec.restocking_fee_bps, elec.damage_window_days) == (15, 1000, 60)
    grocery = CATEGORY_RULES[Category.GROCERY]
    assert (grocery.window_days, grocery.damage_window_days, grocery.refundable) == (None, 7, True)
    gift = CATEGORY_RULES[Category.GIFT_CARD]
    assert (gift.window_days, gift.damage_window_days, gift.refundable) == (None, None, False)


def test_every_line_has_a_rule_and_positive_price() -> None:
    for username in CUSTOMERS:
        for _, line in _lines(username):
            assert line.category in CATEGORY_RULES
            assert line.unit_price_cents > 0


def test_sku_and_order_id_formats() -> None:
    assert CUSTOMERS["user123"].orders[0].order_id == "ORD-123-1"
    assert CUSTOMERS["user131"].orders[0].lines[1].sku == "ELE-MOUSE"
    assert CUSTOMERS["user126"].orders[0].lines[0].sku == "BAG-WATER_BOTTLE"


def test_orders_numbered_oldest_first() -> None:
    for customer in CUSTOMERS.values():
        dates = [o.order_date for o in customer.orders]
        assert dates == sorted(dates)
        digits = customer.username.removeprefix("user")
        assert [o.order_id for o in customer.orders] == [
            f"ORD-{digits}-{n}" for n in range(1, len(dates) + 1)
        ]


def test_only_two_future_dated_lines() -> None:
    future = {(u, line.name) for u in CUSTOMERS for d, line in _lines(u) if d > TODAY}
    assert future == {("user129", "folder"), ("user154", "pen")}


def test_boundary_ages() -> None:
    assert _age("user141", "keyboard") == 15
    assert _age("user142", "webcam") == 16
    assert _age("user143", "novel") == 30
    assert _age("user144", "dictionary") == 31
    assert _age("user151", "headphones") == 40
    assert _age("user152", "notebook") == 0
    assert _age("user146", "coffee_beans") == 3
    assert _age("user146", "snacks") == 10


def test_edge_flags() -> None:
    (t_shirt,) = [line for _, line in _lines("user148")]
    assert t_shirt.refundable_units == 2
    (jacket,) = [line for _, line in _lines("user145")]
    assert jacket.final_sale
    hub = next(line for _, line in _lines("user154") if line.name == "usb_hub")
    assert hub.refundable_units == 0


def test_order_ids_unique() -> None:
    ids = [o.order_id for c in CUSTOMERS.values() for o in c.orders]
    assert len(ids) == len(set(ids))


def test_user149_has_notebook_in_two_orders() -> None:
    orders = CUSTOMERS["user149"].orders
    assert len(orders) == 2
    assert all(any(line.name == "notebook" for line in o.lines) for o in orders)


def test_get_customer() -> None:
    assert get_customer("user999") is None
    assert get_customer("USER123") is None  # exact match only
    user153 = get_customer("user153")
    assert user153 is not None
    assert user153.orders == ()


def test_user155_same_item_in_window_and_expired() -> None:
    """D-026 follow-up: one planner order is in its window, the other expired."""
    ages = sorted(_age_of(d) for d, line in _lines("user155") if line.name == "planner")
    assert ages == [8, 57]
    assert len(CUSTOMERS["user155"].orders) == 2


def _age_of(bought: date) -> int:
    return (TODAY - bought).days
