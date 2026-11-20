"""The sample store's customers, built from policy section 6.

Dates are literals that assume today = 2026-10-16 (REFUNDTRAIL_TODAY); nothing here
reads the clock, so ages stay fixed no matter when tests run.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from types import MappingProxyType

from refundtrail.contracts import Category, Customer, Order, OrderLine
from refundtrail.store.catalog import make_sku

_BOOKS = Category.BOOKS_STATIONERY
_BAGS = Category.BAGS_HOME
_CLOTHING = Category.CLOTHING_FOOTWEAR
_ELEC = Category.ELECTRONICS
_GROCERY = Category.GROCERY
_GIFT = Category.GIFT_CARD


@dataclass(frozen=True)
class _Row:
    name: str
    category: Category
    dollars: int
    bought: date
    quantity: int = 1
    final_sale: bool = False
    units_refunded: int = 0
    # Lines with the same group share an order. By default that's the date; user149
    # needs two separate orders for the same item, so it overrides this.
    order_key: str | None = None


def _d(iso: str) -> date:
    return date.fromisoformat(iso)


def _customer(username: str, rows: list[_Row]) -> Customer:
    """Group rows into orders (by order key or date), numbered oldest first."""
    digits = username.removeprefix("user")

    def key(r: _Row) -> tuple[date, str]:
        return (r.bought, r.order_key or "")

    orders = []
    for n, ((bought, _), group) in enumerate(groupby(sorted(rows, key=key), key=key), start=1):
        lines = tuple(
            OrderLine(
                sku=make_sku(r.category, r.name),
                name=r.name,
                category=r.category,
                unit_price_cents=r.dollars * 100,
                quantity=r.quantity,
                final_sale=r.final_sale,
                units_refunded=r.units_refunded,
            )
            for r in group
        )
        orders.append(
            Order(order_id=f"ORD-{digits}-{n}", username=username, order_date=bought, lines=lines)
        )
    return Customer(username=username, orders=tuple(orders))


# The video's 10 users, kept exactly (reference repo data.py), mapped to categories.
_VIDEO: dict[str, list[_Row]] = {
    "user123": [
        _Row("book", _BOOKS, 23, _d("2026-10-05")),
        _Row("pen", _BOOKS, 7, _d("2026-10-03")),
    ],
    "user124": [_Row("notebook", _BOOKS, 12, _d("2026-10-06"))],
    "user125": [
        _Row("pencil", _BOOKS, 3, _d("2026-10-14")),
        _Row("ruler", _BOOKS, 5, _d("2026-09-24")),
    ],
    "user126": [
        _Row("backpack", _BAGS, 45, _d("2026-10-02")),
        _Row("water_bottle", _BAGS, 18, _d("2026-07-25")),
        _Row("lunch_box", _BAGS, 14, _d("2026-10-10")),
    ],
    "user127": [_Row("eraser", _BOOKS, 2, _d("2026-10-10"))],
    "user128": [
        _Row("stapler", _BOOKS, 11, _d("2026-10-10")),
        _Row("highlighter", _BOOKS, 4, _d("2026-10-10")),
    ],
    "user129": [
        _Row("calculator", _ELEC, 29, _d("2026-09-24")),
        _Row("folder", _BOOKS, 6, _d("2026-10-25")),  # future-dated: data error (rule 4)
        _Row("usb_drive", _ELEC, 16, _d("2026-07-27")),
    ],
    "user130": [_Row("headphones", _ELEC, 35, _d("2026-10-10"))],
    "user131": [
        _Row("desk_lamp", _BAGS, 28, _d("2026-10-04")),
        _Row("mouse", _ELEC, 20, _d("2026-10-04")),
    ],
    "user132": [
        _Row("sketchbook", _BOOKS, 17, _d("2026-10-14")),
        _Row("paintbrush", _BOOKS, 9, _d("2026-10-15")),
        _Row("canvas", _BOOKS, 25, _d("2026-07-30")),
    ],
}

# Edge-case users: each exercises at least one policy rule (policy section 6).
_EDGE: dict[str, list[_Row]] = {
    "user140": [
        _Row("sneakers", _CLOTHING, 60, _d("2026-10-06")),
        _Row("socks", _CLOTHING, 5, _d("2026-10-06"), quantity=3),
    ],
    "user141": [_Row("keyboard", _ELEC, 40, _d("2026-10-01"))],
    "user142": [_Row("webcam", _ELEC, 50, _d("2026-09-30"))],
    "user143": [_Row("novel", _BOOKS, 15, _d("2026-09-16"))],
    "user144": [_Row("dictionary", _BOOKS, 20, _d("2026-09-15"))],
    "user145": [_Row("jacket", _CLOTHING, 80, _d("2026-10-08"), final_sale=True)],
    "user146": [
        _Row("coffee_beans", _GROCERY, 14, _d("2026-10-13")),
        _Row("snacks", _GROCERY, 6, _d("2026-10-06")),
    ],
    "user147": [_Row("gift_card", _GIFT, 50, _d("2026-10-10"))],
    "user148": [_Row("t_shirt", _CLOTHING, 12, _d("2026-10-09"), quantity=3, units_refunded=1)],
    "user149": [
        _Row("notebook", _BOOKS, 12, _d("2026-10-02"), order_key="a"),
        _Row("notebook", _BOOKS, 12, _d("2026-10-12"), order_key="b"),
    ],
    "user150": [_Row("laptop", _ELEC, 1200, _d("2026-10-11"))],
    "user151": [_Row("headphones", _ELEC, 35, _d("2026-09-06"))],
    "user152": [_Row("notebook", _BOOKS, 12, _d("2026-10-16"))],
    "user153": [],
    "user154": [
        _Row("gift_card", _GIFT, 25, _d("2026-10-01")),
        _Row("mug", _BAGS, 9, _d("2026-10-05"), final_sale=True),
        _Row("pen", _BOOKS, 7, _d("2026-10-18")),  # future-dated (rule 4)
        _Row("usb_hub", _ELEC, 30, _d("2026-10-08"), quantity=2, units_refunded=2),
    ],
    # D-026 follow-up: the same item in an in-window order (8 days) and an expired one (57
    # days). The agent must still ask which order (ambiguity is checked before eligibility).
    "user155": [
        _Row("planner", _BOOKS, 15, _d("2026-08-20"), order_key="a"),
        _Row("planner", _BOOKS, 15, _d("2026-10-08"), order_key="b"),
    ],
}

CUSTOMERS: Mapping[str, Customer] = MappingProxyType(
    {username: _customer(username, rows) for username, rows in (_VIDEO | _EDGE).items()}
)
