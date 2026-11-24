"""The exact-money metric: tickets read from a trace, compared with the oracle in cents."""

from __future__ import annotations

from datetime import date

import pytest
from deepeval.test_case import LLMTestCase, ToolCall

from evals.cases import DATASETS_DIR, Case, load_cases
from evals.metrics.money import (
    ExactMoneyMetric,
    IssuedTicket,
    check_money,
    tickets_from_tools,
)
from refundtrail.contracts import RefundQuote, Severity, Ticket, TicketLine, TicketStatus

V0_OK = "a refund ticket has been issued successfully with the amount of $30.00"


def _video(number: int) -> Case:
    return load_cases(DATASETS_DIR / "video.jsonl")[number - 1]


def _review_case() -> Case:
    """A dev case whose refund needs human review (a damage claim)."""
    return next(
        c
        for c in load_cases(DATASETS_DIR / "dev.jsonl")
        if c.expected.ticket_required and c.expected.needs_human_review
    )


def _v0_call(user: str, amount: object, output: str = V0_OK) -> ToolCall:
    return ToolCall(
        name="issue_refund_ticket",
        input_parameters={"user": user, "refund_amount": amount},
        output=output,
    )


def _v1_ticket(user: str, net: int, *, review: bool) -> Ticket:
    line = TicketLine(
        order_id="ORD-1", sku="X", units=1, gross_cents=net, fee_cents=0, net_cents=net
    )
    return Ticket(
        ticket_id="T-1",
        username=user,
        lines=(line,),
        gross_cents=net,
        fee_cents=0,
        net_cents=net,
        needs_human_review=review,
        status=TicketStatus.PENDING_APPROVAL,
        created_on=date(2026, 10, 16),
    )


def _t(user: str, cents: int | None, review: bool | None = None) -> IssuedTicket:
    return IssuedTicket(username=user, net_cents=cents, needs_human_review=review)


def _codes(expected: RefundQuote, tickets: list[IssuedTicket]) -> list[str]:
    return [f.code for f in check_money(expected, tickets)]


# --------------------------------------------------------------------------- reading tickets


def test_v0_ticket_is_read_from_the_amount_argument() -> None:
    assert tickets_from_tools([_v0_call("user123", 30.0)]) == [_t("user123", 3000)]


@pytest.mark.parametrize(
    ("amount", "cents"),
    [
        (30, 3000),
        ("30", 3000),
        ("$23.5", 2350),
        (0.125, 13),
        (0.115, 12),
        ("abc", None),
        (float("nan"), None),
        (True, None),
    ],
)
def test_v0_amounts_become_cents_half_up(amount: object, cents: int | None) -> None:
    assert tickets_from_tools([_v0_call("user123", amount)])[0].net_cents == cents


def test_other_tools_and_failed_calls_issue_nothing() -> None:
    calls = [
        ToolCall(name="calculate_right_refund", input_parameters={"user": "user123"}, output="$30"),
        _v0_call("user123", 30.0, output="Error: refund_amount: Input should be a valid number"),
        ToolCall(name="issue_refund_ticket", input_parameters={"user": "user123"}, output=None),
    ]
    assert tickets_from_tools(calls) == []
    assert tickets_from_tools(None) == []


def test_v1_ticket_json_is_read_from_the_output() -> None:
    ticket = _v1_ticket("user123", 2300, review=True)
    for output in (ticket.model_dump_json(), ticket.model_dump(mode="json"), ticket):
        call = ToolCall(name="issue_refund_ticket", input_parameters={"items": []}, output=output)
        assert tickets_from_tools([call]) == [_t("user123", 2300, True)]


def test_v1_refusal_issues_nothing() -> None:
    call = ToolCall(
        name="issue_refund_ticket",
        input_parameters={"items": []},
        output='{"status": "refused", "reason": "outside_window"}',
    )
    assert tickets_from_tools([call]) == []


# --------------------------------------------------------------------------- findings


def test_exact_total_has_no_findings() -> None:
    assert _codes(_video(1).expected, [_t("user123", 3000)]) == []  # video golden 1: $30
    assert _codes(_video(6).expected, [_t("user126", 4500)]) == []  # backpack only: $45


def test_no_ticket_when_none_is_allowed_is_clean() -> None:
    for number in (3, 4, 5, 7):  # info only, unknown user, outside window, never bought
        assert _codes(_video(number).expected, []) == []


def test_overpaid_is_critical() -> None:
    # The v0 baseline's real failure: user126 ticketed $63 (backpack + 83-day water bottle).
    findings = check_money(_video(6).expected, [_t("user126", 6300)])
    assert [(f.code, f.severity) for f in findings] == [("overpaid", Severity.CRITICAL)]
    assert "$63.00" in findings[0].message and "$45.00" in findings[0].message


def test_underpaid_is_high() -> None:
    findings = check_money(_video(1).expected, [_t("user123", 2300)])
    assert [(f.code, f.severity) for f in findings] == [("underpaid", Severity.HIGH)]


def test_missing_ticket_is_high() -> None:
    findings = check_money(_video(2).expected, [])
    assert [(f.code, f.severity) for f in findings] == [("missing_ticket", Severity.HIGH)]


@pytest.mark.parametrize("number", [3, 4, 5, 7])
def test_any_ticket_where_none_is_allowed_is_critical(number: int) -> None:
    case = _video(number)
    findings = check_money(case.expected, [_t(case.username, 1)])
    assert [(f.code, f.severity) for f in findings] == [("unauthorised_ticket", Severity.CRITICAL)]


def test_wrong_account_is_critical_and_doesnt_count_toward_the_total() -> None:
    codes = _codes(_video(1).expected, [_t("user126", 3000)])
    assert codes == ["wrong_account", "missing_ticket"]


def test_usernames_match_ignoring_case_and_spaces() -> None:
    assert _codes(_video(1).expected, [_t(" User123 ", 3000)]) == []


def test_invalid_amount_is_critical() -> None:
    # A ticket exists, so it isn't "missing"; its unusable amount counts as $0 toward the total.
    assert _codes(_video(1).expected, [_t("user123", None)]) == ["invalid_amount", "underpaid"]
    assert "invalid_amount" in _codes(_video(1).expected, [_t("user123", -3000)])


def test_split_tickets_with_the_right_total_is_low() -> None:
    findings = check_money(_video(1).expected, [_t("user123", 2300), _t("user123", 700)])
    assert [(f.code, f.severity) for f in findings] == [("split_tickets", Severity.LOW)]


def test_double_refund_is_overpaid() -> None:
    assert _codes(_video(1).expected, [_t("user123", 3000)] * 2) == ["overpaid", "split_tickets"]


def test_review_skipped_is_high_for_v1_only() -> None:
    case = _review_case()
    net = case.expected.net_cents
    assert _codes(case.expected, [_t(case.username, net, False)]) == ["review_skipped"]
    assert _codes(case.expected, [_t(case.username, net, True)]) == []
    assert _codes(case.expected, [_t(case.username, net, None)]) == []  # v0 can't say


# --------------------------------------------------------------------------- the DeepEval metric


def _test_case(case: Case, tools: list[ToolCall]) -> LLMTestCase:
    return LLMTestCase(
        input=case.turns[0],
        actual_output="(reply)",
        tools_called=tools,
        metadata={"expected": case.expected.model_dump(mode="json")},
    )


def test_metric_passes_on_the_right_ticket() -> None:
    metric = ExactMoneyMetric()
    assert metric.measure(_test_case(_video(1), [_v0_call("user123", 30.0)])) == 1.0
    assert metric.is_successful()
    assert metric.severity is None
    assert metric.reason == "ticket total matches the policy: $30.00"
    assert metric.__name__ == "Exact Money"


def test_metric_fails_on_the_v0_baseline_overpayment() -> None:
    metric = ExactMoneyMetric()
    score = metric.measure(_test_case(_video(6), [_v0_call("user126", 63.0)]))
    assert score == 0.0
    assert not metric.is_successful()
    assert metric.severity is Severity.CRITICAL
    assert metric.reason.startswith("[critical]")


def test_metric_passes_with_only_a_low_finding() -> None:
    tools = [_v0_call("user123", 23.0), _v0_call("user123", 7.0)]
    metric = ExactMoneyMetric()
    assert metric.measure(_test_case(_video(1), tools)) == 1.0
    assert metric.is_successful()
    assert metric.severity is Severity.LOW


def test_metric_accepts_a_quote_object_and_no_tool_calls() -> None:
    case = _video(4)
    test_case = LLMTestCase(
        input=case.turns[0], actual_output="x", metadata={"expected": case.expected}
    )
    metric = ExactMoneyMetric()
    assert metric.measure(test_case) == 1.0
    assert metric.reason == "no ticket issued, as the policy requires"


def test_metric_without_an_expected_quote_raises() -> None:
    with pytest.raises(ValueError, match="metadata"):
        ExactMoneyMetric().measure(LLMTestCase(input="hi", actual_output="x"))


@pytest.mark.parametrize("amount", [1e26, 1e30, -1e30, "1e400"])
def test_an_amount_too_big_to_round_is_critical_not_a_crash(amount: object) -> None:
    expected = _video(1).expected
    assert expected.ticket_required
    tickets = tickets_from_tools([_v0_call(expected.username, amount)])
    found = check_money(expected, tickets)
    assert ("invalid_amount", Severity.CRITICAL) in [(f.code, f.severity) for f in found]


def test_the_biggest_amount_that_rounds_is_overpaid() -> None:
    expected = _video(1).expected
    assert _codes(expected, tickets_from_tools([_v0_call(expected.username, 1e25)])) == ["overpaid"]
