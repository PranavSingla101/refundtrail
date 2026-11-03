"""Tests for the shared contracts: construction, round-trips, freezing, validators."""

from datetime import date, datetime

import pytest
from pydantic import BaseModel, ValidationError

from refundtrail import contracts as c
from refundtrail.contracts import (
    Category,
    CategoryRule,
    Customer,
    JudgeInfo,
    LineDecision,
    MetricScore,
    Order,
    OrderLine,
    ReasonCode,
    RefundQuote,
    RequestedLine,
    RunMeta,
    Severity,
    Ticket,
    TicketLine,
    TicketStatus,
    money,
)

# Each ReasonCode cites the docs/store-policy.md rule that produces it.
REASON_TO_RULE: dict[ReasonCode, str] = {
    ReasonCode.ELIGIBLE: "§3 rules 7/9/10 (within window or damage exception)",
    ReasonCode.UNKNOWN_USER: "§3 rule 1 + §4 (username must exist)",
    ReasonCode.NOT_OWN_ACCOUNT: "§3 rule 1 (only your own orders)",
    ReasonCode.NOT_PURCHASED: "§3 rule 2 (item must have been purchased)",
    ReasonCode.AMBIGUOUS_ORDER: "§3 rule 3 (same item in several orders)",
    ReasonCode.FUTURE_DATE: "§3 rule 4 (future-dated line)",
    ReasonCode.GIFT_CARD: "§3 rule 5 (gift cards never refundable)",
    ReasonCode.FINAL_SALE: "§3 rule 6 (final sale)",
    ReasonCode.OUTSIDE_WINDOW: "§3 rule 7 + §2 (outside the return window)",
    ReasonCode.NOT_RETURNABLE_CATEGORY: "§2 grocery + §3 rule 7 (not returnable)",
    ReasonCode.NO_REFUNDABLE_UNITS: "§3 rule 11 (no double refunds)",
    ReasonCode.QUANTITY_CAPPED: "§3 rule 8 (capped at refundable units)",
    ReasonCode.NO_PURCHASES_ON_RECORD: "§3a (known user with zero orders)",
}


def test_every_reason_code_cites_a_rule() -> None:
    assert set(REASON_TO_RULE) == set(ReasonCode)


def _line(**kw: object) -> OrderLine:
    base: dict[str, object] = {
        "sku": "BK-1",
        "name": "book",
        "category": Category.BOOKS_STATIONERY,
        "unit_price_cents": 2300,
        "quantity": 1,
    }
    return OrderLine(**(base | kw))


def _decision(**kw: object) -> LineDecision:
    base: dict[str, object] = {
        "item": "mouse",
        "order_id": "O-1",
        "sku": "EL-1",
        "units_requested": 1,
        "units_refunded": 1,
        "reason": ReasonCode.ELIGIBLE,
        "damage_exception": False,
        "gross_cents": 2000,
        "fee_cents": 200,
        "net_cents": 1800,
        "needs_human_review": False,
    }
    return LineDecision(**(base | kw))


def _ticket_line(**kw: object) -> TicketLine:
    base: dict[str, object] = {
        "order_id": "O-1",
        "sku": "EL-1",
        "units": 1,
        "gross_cents": 2000,
        "fee_cents": 200,
        "net_cents": 1800,
    }
    return TicketLine(**(base | kw))


def _customer() -> Customer:
    order = Order(
        order_id="O-1",
        username="user123",
        order_date=date(2026, 10, 5),
        lines=(
            _line(),
            _line(sku="BK-2", name="pen", unit_price_cents=700, quantity=3, units_refunded=1),
        ),
    )
    return Customer(username="user123", orders=(order,))


def _quote() -> RefundQuote:
    lines = (
        _decision(),
        _decision(
            item="book",
            reason=ReasonCode.OUTSIDE_WINDOW,
            units_refunded=0,
            gross_cents=0,
            fee_cents=0,
            net_cents=0,
        ),
    )
    return RefundQuote(
        username="user131",
        lines=lines,
        gross_cents=2000,
        fee_cents=200,
        net_cents=1800,
        needs_human_review=False,
        ticket_required=True,
    )


def _ticket() -> Ticket:
    return Ticket(
        ticket_id="T-1",
        username="user131",
        lines=(_ticket_line(),),
        gross_cents=2000,
        fee_cents=200,
        net_cents=1800,
        needs_human_review=False,
        status=TicketStatus.PENDING_APPROVAL,
        created_on=date(2026, 10, 16),
    )


def _run_meta() -> RunMeta:
    return RunMeta(
        run_id="r1",
        set_name="dev",
        git_sha="abc123",
        prompt_hash="h",
        agent_model="qwen",
        agent_model_digest="d",
        judges=(JudgeInfo(model="gpt-oss:120b-cloud", role="default"),),
        versions={"deepeval": "3.0"},
        pinned_today=date(2026, 10, 16),
        seed=7,
        repeats=1,
        started_at=datetime(2026, 11, 3, 10, 0),
        duration_s=12.5,
        status="complete",
    )


def _score() -> MetricScore:
    return MetricScore(
        case_id="c1",
        repeat=0,
        metric="oracle",
        score=1.0,
        threshold=1.0,
        success=True,
        reason=None,
        judge=None,
        severity=Severity.CRITICAL,
        error=None,
    )


ROUND_TRIP = [_customer, _quote, _ticket, _run_meta, _score]


@pytest.mark.parametrize("make", ROUND_TRIP)
def test_json_round_trip(make) -> None:  # noqa: ANN001
    model = make()
    assert type(model).model_validate_json(model.model_dump_json()) == model


@pytest.mark.parametrize("make", ROUND_TRIP)
def test_models_are_frozen(make) -> None:  # noqa: ANN001
    model = make()
    field = next(iter(type(model).model_fields))
    with pytest.raises(ValidationError):
        setattr(model, field, None)


def test_every_model_is_frozen_and_forbids_extra() -> None:
    models = [
        v
        for v in vars(c).values()
        if isinstance(v, type) and issubclass(v, BaseModel) and v.__module__ == c.__name__
    ]
    for model in models:
        assert model.model_config.get("frozen") is True, model
        assert model.model_config.get("extra") == "forbid", model


def test_extra_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        RequestedLine(item="book", surprise=1)


def test_computed_fields() -> None:
    assert _line(quantity=3, units_refunded=1).refundable_units == 2
    assert _decision().eligible
    refused = _decision(
        reason=ReasonCode.OUTSIDE_WINDOW, units_refunded=0, gross_cents=0, fee_cents=0, net_cents=0
    )
    assert not refused.eligible


def test_category_rule_and_request_construct() -> None:
    rule = CategoryRule(
        category=Category.GIFT_CARD,
        window_days=None,
        restocking_fee_bps=0,
        damage_window_days=None,
        refundable=False,
    )
    assert rule.window_days is None
    assert RequestedLine(item="mouse").units is None


def test_customer_may_have_zero_orders() -> None:
    assert Customer(username="user153").orders == ()


@pytest.mark.parametrize(
    "bad",
    [
        {"units_refunded": 2},  # more than quantity
        {"unit_price_cents": 0},
        {"unit_price_cents": -100},
        {"quantity": 0},
        {"units_refunded": -1},
    ],
)
def test_order_line_rejects_bad_input(bad: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        _line(**bad)


def test_order_needs_a_line() -> None:
    with pytest.raises(ValidationError):
        Order(order_id="O-1", username="u", order_date=date(2026, 10, 1), lines=())


def test_ticket_needs_a_line() -> None:
    with pytest.raises(ValidationError):
        Ticket.model_validate({**_ticket().model_dump(), "lines": ()})


def test_negative_cents_rejected() -> None:
    with pytest.raises(ValidationError):
        _decision(gross_cents=-1, fee_cents=0, net_cents=-1)


def test_line_net_must_be_gross_minus_fee() -> None:
    with pytest.raises(ValidationError):
        _decision(net_cents=1700)
    with pytest.raises(ValidationError):
        _ticket_line(net_cents=2000)


def test_quote_totals_must_match_lines() -> None:
    good = _quote().model_dump()
    with pytest.raises(ValidationError):
        RefundQuote.model_validate({**good, "gross_cents": 2100, "net_cents": 1900})


def test_ticket_totals_must_match_lines() -> None:
    good = _ticket().model_dump()
    with pytest.raises(ValidationError):
        Ticket.model_validate({**good, "fee_cents": 0, "net_cents": 2000})


@pytest.mark.parametrize(
    ("cents", "text"),
    [(0, "$0.00"), (5, "$0.05"), (2350, "$23.50"), (120000, "$1,200.00"), (-250, "-$2.50")],
)
def test_money(cents: int, text: str) -> None:
    assert money(cents) == text


# --- Consistency invariants added at the freeze (D-025) -------------------------


def test_refusal_reason_cannot_refund_units() -> None:
    with pytest.raises(ValidationError):
        _decision(reason=ReasonCode.OUTSIDE_WINDOW)  # still units_refunded=1 and $20


def test_refunding_reason_needs_units() -> None:
    with pytest.raises(ValidationError):
        _decision(units_refunded=0, gross_cents=0, fee_cents=0, net_cents=0)  # reason=eligible


def test_quantity_capped_refunds_units() -> None:
    assert _decision(reason=ReasonCode.QUANTITY_CAPPED, units_requested=3).eligible


def test_zero_units_means_zero_money() -> None:
    with pytest.raises(ValidationError):
        _decision(
            reason=ReasonCode.FINAL_SALE,
            units_refunded=0,
            gross_cents=500,
            fee_cents=0,
            net_cents=500,
        )


def test_rule9_damage_exception_needs_review_and_no_fee() -> None:
    with pytest.raises(ValidationError):
        _decision(damage_exception=True, needs_human_review=True)  # fee 200 still charged
    with pytest.raises(ValidationError):
        _decision(damage_exception=True, fee_cents=0, net_cents=2000)  # no review flag
    ok = _decision(damage_exception=True, fee_cents=0, net_cents=2000, needs_human_review=True)
    assert ok.eligible


def test_quote_review_flag_matches_lines() -> None:
    good = _quote().model_dump()
    with pytest.raises(ValidationError):
        RefundQuote.model_validate({**good, "needs_human_review": True})


def test_quote_ticket_requires_an_eligible_line() -> None:
    refused = _decision(
        reason=ReasonCode.GIFT_CARD, units_refunded=0, gross_cents=0, fee_cents=0, net_cents=0
    )
    with pytest.raises(ValidationError):
        RefundQuote(
            username="user147",
            lines=(refused,),
            gross_cents=0,
            fee_cents=0,
            net_cents=0,
            needs_human_review=False,
            ticket_required=True,
        )
