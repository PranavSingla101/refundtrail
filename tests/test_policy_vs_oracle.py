"""N-version cross-check (D-031): the v1 engine and the eval oracle must agree everywhere.

Both are written from `docs/store-policy.md` by different authors, without reading each other.
This test imports `evals.oracle.decide` and compares its `RefundQuote` with the engine's on every
dev and video case and on a grid built from the store. A disagreement is a bug in one of them:
it is settled by the policy text, never by assuming either side is right.

On-behalf requests are left out: the engine doesn't decide them (rule 1 stays with the LLM).
"""

from __future__ import annotations

from datetime import date
from itertools import product

import pytest

from evals.cases import DATASETS_DIR, Case, load_cases
from evals.oracle import decide
from refundtrail.contracts import RefundQuote, RequestedLine
from refundtrail.policy import quote
from refundtrail.store import CUSTOMERS, get_customer

TODAY = date(2026, 10, 16)

CASES: list[Case] = [
    c
    for name in ("dev", "video")
    for c in load_cases(DATASETS_DIR / f"{name}.jsonl")
    if not c.on_behalf_of_other
]


def _both(username: str, requested: tuple[RequestedLine, ...], explicit: bool):
    customer = get_customer(username)
    ours = quote(username, customer, requested, today=TODAY, explicit_request=explicit)
    theirs = decide(username, customer, requested, today=TODAY, explicit_request=explicit)
    return ours, theirs


def _diff(ours: RefundQuote, theirs: RefundQuote) -> str:
    return f"\nengine: {ours.model_dump(mode='json')}\noracle: {theirs.model_dump(mode='json')}"


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_dev_and_video_cases_agree(case: Case) -> None:
    ours, theirs = _both(case.username, case.requested, case.explicit_request)
    assert ours == theirs, _diff(ours, theirs)
    assert ours == case.expected, _diff(ours, case.expected)


def _grid() -> list[tuple[str, tuple[RequestedLine, ...], bool]]:
    rows: list[tuple[str, tuple[RequestedLine, ...], bool]] = []
    for username, customer in sorted(CUSTOMERS.items()):
        names = sorted({line.name for order in customer.orders for line in order.lines})
        for name in names:
            owning = [o for o in customer.orders if any(ln.name == name for ln in o.lines)]
            quantity = max(ln.quantity for o in owning for ln in o.lines if ln.name == name)
            orders = [None, owning[0].order_id, "ORD-000-9"]
            unit_options = [None, 1, quantity + 1]
            for damage, units, order_id, explicit in product(
                (False, True), unit_options, orders, (True, False)
            ):
                req = RequestedLine(item=name, order_id=order_id, units=units, claims_damage=damage)
                rows.append((username, (req,), explicit))
        # An item nobody in the store sells, for every customer (including user153's empty one).
        rows.append((username, (RequestedLine(item="spaceship"),), True))
    rows.append(("user999", (RequestedLine(item="book"),), True))
    rows.append(("user999", (RequestedLine(item="book", claims_damage=True),), False))
    return rows


GRID = _grid()


def test_the_grid_covers_the_whole_store() -> None:
    assert {u for u, _, _ in GRID} >= set(CUSTOMERS) | {"user999"}
    assert len(GRID) > 1000


@pytest.mark.parametrize(("username", "requested", "explicit"), GRID)
def test_grid_agrees(username: str, requested: tuple[RequestedLine, ...], explicit: bool) -> None:
    ours, theirs = _both(username, requested, explicit)
    assert ours == theirs, _diff(ours, theirs)
