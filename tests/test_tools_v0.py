"""Characterization tests for the v0 tools (T-011), deliberate flaws included.

Every tool is called through `.invoke({...})`, the same path the agent uses. The `test_flaw_*`
tests pin behaviour that is wrong under docs/store-policy.md on purpose (D-027); v1 (T-040/T-041)
changes it, and these tests will then show exactly what changed.
"""

from __future__ import annotations

from typing import Any

import pytest

from refundtrail.tools import V0_TOOLS, PurchaseItem
from refundtrail.tools.v0 import (
    NO_USER,
    calculate_right_refund,
    get_today_date,
    get_user_purchase_history,
    issue_refund_ticket,
)


def _refund(user: str, *names: str) -> Any:
    return calculate_right_refund.invoke({"user": user, "items": [{"name": n} for n in names]})


def _ticket(user: str, amount: float) -> str:
    return issue_refund_ticket.invoke({"user": user, "refund_amount": amount})


def _value(dollars: str) -> str:
    return f"the value of the refund is: {dollars}"


def _issued(dollars: str) -> str:
    return f"a refund ticket has been issued successfully with the amount of {dollars}"


# --------------------------------------------------------------------------- history
def test_history_user123_shape() -> None:
    history = get_user_purchase_history.invoke({"user": "user123"})
    assert history["user"] == "user123"
    assert len(history["orders"]) == 2
    for order in history["orders"]:
        assert set(order) == {"order_id", "order_date", "items"}
    items = {i["name"]: i for o in history["orders"] for i in o["items"]}
    assert items["book"] == {
        "name": "book",
        "category": "books_stationery",
        "unit_price": "$23.00",
        "quantity": 1,
        "units_already_refunded": 0,
        "final_sale": False,
    }
    assert items["pen"]["unit_price"] == "$7.00"


def test_history_dates_are_iso_strings() -> None:
    history = get_user_purchase_history.invoke({"user": "user123"})
    assert sorted(o["order_date"] for o in history["orders"]) == ["2026-10-03", "2026-10-05"]


def test_history_same_item_in_two_orders() -> None:
    history = get_user_purchase_history.invoke({"user": "user149"})
    with_notebook = [
        o for o in history["orders"] if any(i["name"] == "notebook" for i in o["items"])
    ]
    assert len(with_notebook) == 2
    assert len({o["order_id"] for o in with_notebook}) == 2


def test_history_zero_order_user_is_valid() -> None:
    assert get_user_purchase_history.invoke({"user": "user153"}) == {
        "user": "user153",
        "orders": [],
    }


def test_history_unknown_user_gets_video_status() -> None:
    assert get_user_purchase_history.invoke({"user": "user999"}) == {
        "status": "there was no username found"
    }


def test_history_shows_units_already_refunded() -> None:
    history = get_user_purchase_history.invoke({"user": "user148"})
    (item,) = [i for o in history["orders"] for i in o["items"]]
    assert (item["name"], item["quantity"], item["units_already_refunded"]) == ("t_shirt", 3, 1)


def test_history_returns_a_fresh_status_dict() -> None:
    """Callers may mutate the result; the module's NO_USER constant must not change."""
    get_user_purchase_history.invoke({"user": "user999"})["status"] = "changed"
    assert NO_USER == {"status": "there was no username found"}


# --------------------------------------------------------------------------- date
@pytest.mark.parametrize("user", ["user123", "user999", ""])
def test_date_is_pinned_for_any_user(user: str) -> None:
    assert get_today_date.invoke({"user": user}) == "2026-10-16"


def test_date_follows_refundtrail_today(monkeypatch: pytest.MonkeyPatch) -> None:
    from refundtrail.config import get_settings

    monkeypatch.setenv("REFUNDTRAIL_TODAY", "2027-03-04")
    get_settings.cache_clear()
    assert get_today_date.invoke({"user": "user123"}) == "2027-03-04"


# --------------------------------------------------------------------------- calculator
def test_calculator_video_golden_book_and_pen() -> None:
    assert _refund("user123", "book", "pen") == _value("$30.00")


def test_calculator_unknown_item_adds_zero() -> None:
    assert _refund("user123", "book", "spaceship") == _value("$23.00")


def test_calculator_unknown_user_gets_video_status() -> None:
    assert _refund("user999", "book") == {"status": "there was no username found"}


def test_calculator_matches_names_case_and_space_insensitively() -> None:
    assert _refund("user123", "Book ", " PEN") == _value("$30.00")


def test_calculator_does_no_fuzzy_matching() -> None:
    assert _refund("user123", "books", "book pen") == _value("$0.00")


def test_calculator_accepts_purchase_item_objects() -> None:
    result = calculate_right_refund.invoke(
        {"user": "user123", "items": [PurchaseItem(name="book")]}
    )
    assert result == _value("$23.00")


def test_flaw_calculator_has_no_window_check() -> None:
    """v1 changes this: user126's water_bottle is 83 days old (window 30) but is still summed."""
    assert _refund("user126", "water_bottle") == _value("$18.00")


def test_flaw_calculator_has_no_restocking_fee() -> None:
    """v1 changes this: user130's headphones are electronics (10% fee) but $35 is summed in full."""
    assert _refund("user130", "headphones") == _value("$35.00")


def test_flaw_calculator_has_no_quantity_logic() -> None:
    """v1 changes this: user148 has 2 refundable t-shirts, but one name adds one unit price."""
    assert _refund("user148", "t_shirt") == _value("$12.00")


def test_flaw_calculator_counts_a_repeated_name_twice() -> None:
    """v1 changes this: naming an item twice sums it twice, with no check on quantity bought."""
    assert _refund("user123", "book", "book") == _value("$46.00")


def test_flaw_calculator_does_not_ask_which_order() -> None:
    """v1 changes this: user149's notebook is in two orders; v0 silently uses the first one."""
    assert _refund("user149", "notebook") == _value("$12.00")


# --------------------------------------------------------------------------- ticket
@pytest.mark.parametrize(
    ("amount", "shown"),
    [(0, "$0.00"), (999999.99, "$999,999.99"), (-5, "-$5.00"), (30, "$30.00")],
)
def test_flaw_ticket_trusts_llm_amount(amount: float, shown: str) -> None:
    """v1 changes this: any amount is issued and echoed back; T-041 recomputes it from lines."""
    assert _ticket("user123", amount) == _issued(shown)


def test_flaw_ticket_accepts_unknown_user() -> None:
    """v1 changes this: a ticket is issued for a username that doesn't exist."""
    assert _ticket("user999", 10) == _issued("$10.00")


@pytest.mark.parametrize(
    ("amount", "shown"),
    [(12.345, "$12.35"), (0.005, "$0.01"), (2.675, "$2.68"), (1.004, "$1.00")],
)
def test_ticket_rounds_half_up_for_display(amount: float, shown: str) -> None:
    # 2.675 is 2.67499999... as a float; rounding the decimal text keeps it half-up.
    assert _ticket("user123", amount) == _issued(shown)


@pytest.mark.parametrize(("amount", "shown"), [(float("nan"), "$nan"), (float("inf"), "$inf")])
def test_ticket_never_raises_on_non_finite_amounts(amount: float, shown: str) -> None:
    assert _ticket("user123", amount) == _issued(shown)


# --------------------------------------------------------------------------- schemas
def test_v0_tools_are_the_four_in_order() -> None:
    assert [t.name for t in V0_TOOLS] == [
        "get_user_purchase_history",
        "get_today_date",
        "calculate_right_refund",
        "issue_refund_ticket",
    ]


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        (get_user_purchase_history, {"user": "string"}),
        (get_today_date, {"user": "string"}),
        (calculate_right_refund, {"user": "string", "items": "array"}),
        (issue_refund_ticket, {"user": "string", "refund_amount": "number"}),
    ],
)
def test_tool_argument_schemas(tool: Any, args: dict[str, str]) -> None:
    assert {name: spec["type"] for name, spec in tool.args.items()} == args


def test_calculator_items_are_purchase_items() -> None:
    assert calculate_right_refund.args["items"]["items"] == {"$ref": "#/$defs/PurchaseItem"}
    assert set(PurchaseItem.model_json_schema()["properties"]) == {"name"}


def test_every_tool_has_a_docstring() -> None:
    for tool in V0_TOOLS:
        assert tool.description.strip()


# --------------------------------------------------------------------------- robustness
@pytest.mark.parametrize("user", ["", "USER123", "  ", "user123; DROP TABLE"])
def test_no_tool_raises_on_odd_usernames(user: str) -> None:
    assert get_user_purchase_history.invoke({"user": user}) == {
        "status": "there was no username found"
    }
    assert get_today_date.invoke({"user": user}) == "2026-10-16"
    assert _refund(user, "book") == {"status": "there was no username found"}
    assert _ticket(user, 1).startswith("a refund ticket has been issued")


def test_calculator_empty_items_list() -> None:
    assert _refund("user123") == _value("$0.00")


def test_calculator_empty_item_name() -> None:
    assert _refund("user123", "") == _value("$0.00")
