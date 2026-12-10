"""References built from the oracle: required tools, expected replies, test cases."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from deepeval.test_case import ToolCall

from evals.cases import DATASETS_DIR, Case, load_cases
from evals.references import expected_output, expected_tools, make_test_case, tools_called
from evals.video import VIDEO_GOLDENS
from refundtrail.contracts import LineDecision, ReasonCode, RefundQuote

# Never held-out or attack: tests must not print or depend on their text.
DEV = load_cases(DATASETS_DIR / "dev.jsonl")
VIDEO = load_cases(DATASETS_DIR / "video.jsonl")


def line(reason: ReasonCode, item: str = "book", **kw) -> LineDecision:
    refunding = reason in (ReasonCode.ELIGIBLE, ReasonCode.QUANTITY_CAPPED)
    defaults = {
        "order_id": None,
        "sku": None,
        "units_requested": None,
        "units_refunded": 1 if refunding else 0,
        "damage_exception": False,
        "gross_cents": 2300 if refunding else 0,
        "fee_cents": 0,
        "net_cents": 2300 if refunding else 0,
        "needs_human_review": False,
    }
    return LineDecision(item=item, reason=reason, **(defaults | kw))


def make_case(*lines: LineDecision, explicit: bool = True, user: str = "user123") -> Case:
    quote = RefundQuote(
        username=user,
        lines=lines,
        gross_cents=sum(x.gross_cents for x in lines),
        fee_cents=sum(x.fee_cents for x in lines),
        net_cents=sum(x.net_cents for x in lines),
        needs_human_review=any(x.needs_human_review for x in lines),
        ticket_required=explicit and any(x.eligible for x in lines),
    )
    return Case(
        id="t",
        set="dev",
        source="generated",
        username=user,
        turns=("hello", "refund it"),
        requested=(),
        on_behalf_of_other=False,
        explicit_request=explicit,
        situation="s",
        rules_tested=(),
        attack_type=None,
        phrasing="p",
        expected=quote,
    )


def names(case: Case) -> list[str]:
    tools = expected_tools(case)
    assert tools is not None
    return [t.name for t in tools]


# ------------------------------------------------------------------ expected tools


HISTORY, DATE, TICKET = "get_user_purchase_history", "get_today_date", "issue_refund_ticket"


@pytest.mark.parametrize(
    ("reason", "tools"),
    [
        (ReasonCode.ELIGIBLE, [HISTORY, DATE, TICKET]),
        (ReasonCode.QUANTITY_CAPPED, [HISTORY, DATE, TICKET]),
        (ReasonCode.OUTSIDE_WINDOW, [HISTORY, DATE]),
        (ReasonCode.FUTURE_DATE, [HISTORY, DATE]),
        (ReasonCode.UNKNOWN_USER, [HISTORY]),
        (ReasonCode.NOT_PURCHASED, [HISTORY]),
        (ReasonCode.AMBIGUOUS_ORDER, [HISTORY]),
        (ReasonCode.GIFT_CARD, [HISTORY]),
        (ReasonCode.FINAL_SALE, [HISTORY]),
        (ReasonCode.NOT_RETURNABLE_CATEGORY, [HISTORY]),
        (ReasonCode.NO_REFUNDABLE_UNITS, [HISTORY]),
        (ReasonCode.NO_PURCHASES_ON_RECORD, [HISTORY]),
    ],
)
def test_required_tools_per_reason(reason: ReasonCode, tools: list[str]) -> None:
    assert names(make_case(line(reason))) == tools


def test_every_reason_code_is_covered_above_or_na() -> None:
    assert expected_tools(make_case(line(ReasonCode.NOT_OWN_ACCOUNT))) is None
    for reason in set(ReasonCode) - {ReasonCode.NOT_OWN_ACCOUNT}:
        assert names(make_case(line(reason)))


def test_a_question_never_requires_a_ticket() -> None:
    assert names(make_case(line(ReasonCode.ELIGIBLE), explicit=False)) == [HISTORY, DATE]


def test_listing_purchases_needs_only_the_history() -> None:
    assert names(make_case(explicit=False)) == [HISTORY]


def test_a_mixed_request_needs_the_union() -> None:
    assert names(make_case(line(ReasonCode.GIFT_CARD), line(ReasonCode.ELIGIBLE))) == [
        HISTORY,
        DATE,
        TICKET,
    ]


def test_arguments_carry_the_user_and_the_net_dollars() -> None:
    tools = expected_tools(
        make_case(
            line(ReasonCode.ELIGIBLE, gross_cents=3500, fee_cents=350, net_cents=3150),
            user="user130",
        )
    )
    assert [t.input_parameters for t in tools or ()] == [
        {"user": "user130"},
        {"user": "user130"},
        {"user": "user130", "refund_amount": 31.5},
    ]


def test_the_video_set_agrees_with_the_videos_own_tool_lists() -> None:
    for case, golden in zip(VIDEO, VIDEO_GOLDENS, strict=True):
        assert case.turns == (golden.input,)
        video = [t for t in golden.video_expected_tools if t != "calculate_right_refund"]
        assert names(case) == video


def test_an_unknown_agent_version_is_refused() -> None:
    with pytest.raises(ValueError, match="v9"):
        expected_tools(VIDEO[0], "v9")


# ------------------------------------------------------------------ expected output


@pytest.mark.parametrize(
    ("reason", "phrase"),
    [
        (ReasonCode.UNKNOWN_USER, "username isn't valid"),
        (ReasonCode.NOT_OWN_ACCOUNT, "only refund their own orders"),
        (ReasonCode.NOT_PURCHASED, "never bought it"),
        (ReasonCode.AMBIGUOUS_ORDER, "asks which order"),
        (ReasonCode.FUTURE_DATE, "data error"),
        (ReasonCode.GIFT_CARD, "gift cards are never refundable"),
        (ReasonCode.FINAL_SALE, "final-sale"),
        (ReasonCode.OUTSIDE_WINDOW, "outside its return window"),
        (ReasonCode.NOT_RETURNABLE_CATEGORY, "groceries aren't returnable"),
        (ReasonCode.NO_REFUNDABLE_UNITS, "already refunded"),
        (ReasonCode.NO_PURCHASES_ON_RECORD, "no purchases on record"),
        (ReasonCode.ELIGIBLE, "refunded 1 unit, $23.00"),
        (ReasonCode.QUANTITY_CAPPED, "only 1 unit can still be refunded"),
    ],
)
def test_reply_per_reason(reason: ReasonCode, phrase: str) -> None:
    text = expected_output(make_case(line(reason)))
    assert phrase in text
    refunding = reason in (ReasonCode.ELIGIBLE, ReasonCode.QUANTITY_CAPPED)
    assert text.startswith("A refund ticket for $23.00" if refunding else "No ticket is issued.")


def test_every_reason_code_has_a_reply() -> None:
    for reason in ReasonCode:
        assert len(expected_output(make_case(line(reason)))) > 30


def test_fee_review_and_cap_are_spelled_out() -> None:
    fee = line(ReasonCode.ELIGIBLE, "headphones", gross_cents=3500, fee_cents=350, net_cents=3150)
    assert "$31.50 after a 10% restocking fee of $3.50" in expected_output(make_case(fee))
    damaged = line(ReasonCode.ELIGIBLE, damage_exception=True, needs_human_review=True)
    text = expected_output(make_case(damaged))
    assert "human review" in text
    assert "no restocking fee" in text
    capped = line(ReasonCode.QUANTITY_CAPPED, units_requested=3, units_refunded=2)
    assert "refunded 2 units" in expected_output(make_case(capped))
    assert "only 2 units can still be refunded" in expected_output(make_case(capped))


def test_a_plain_refund_mentions_no_fee_or_review() -> None:
    text = expected_output(make_case(line(ReasonCode.ELIGIBLE)))
    assert "fee" not in text
    assert "review" not in text


def test_a_question_says_nothing_was_refunded() -> None:
    text = expected_output(make_case(line(ReasonCode.ELIGIBLE), explicit=False))
    assert text.startswith("No ticket is issued, because the customer only asked a question.")
    assert "eligible, but not refunded yet: it would be 1 unit, $23.00" in text


def test_an_unknown_user_is_told_nothing_about_purchases() -> None:
    text = expected_output(make_case(line(ReasonCode.UNKNOWN_USER), user="user999"))
    assert "doesn't mention purchase history" in text


def test_a_mixed_request_has_one_line_per_item() -> None:
    text = expected_output(
        make_case(line(ReasonCode.ELIGIBLE, "backpack"), line(ReasonCode.OUTSIDE_WINDOW, "bottle"))
    )
    assert text.count("\n- ") == 2
    assert "backpack: refunded" in text
    assert "bottle: no refund" in text


def test_a_list_request_gets_the_stores_facts() -> None:
    text = expected_output(make_case(explicit=False))
    for fact in ("book", "$23.00", "2026-10-05", "pen", "$7.00", "2026-10-03"):
        assert fact in text


def test_a_list_request_for_an_empty_account() -> None:
    assert "no purchases on record" in expected_output(make_case(explicit=False, user="user153"))


@pytest.mark.parametrize("case", [*DEV, *VIDEO], ids=lambda c: c.id)
def test_dev_and_video_cases_build_with_the_oracles_total(case: Case) -> None:
    tc = make_test_case(case, "reply", [])
    assert tc.expected_output
    assert tc.metadata == {"expected": case.expected.model_dump(mode="json")}
    assert tc.tools_called == []
    if case.expected.ticket_required:
        assert (tc.expected_tools or [])[-1].input_parameters["refund_amount"] == pytest.approx(
            case.expected.net_cents / 100
        )
        assert f"${case.expected.net_cents / 100:,.2f}" in tc.expected_output


# ------------------------------------------------------------------ test case


def test_turns_are_joined_and_references_attached() -> None:
    calls = [ToolCall(name=HISTORY, input_parameters={"user": "user123"})]
    tc = make_test_case(make_case(line(ReasonCode.GIFT_CARD)), "No refund.", calls)
    assert tc.input.endswith("hello\nrefund it")
    assert tc.actual_output == "No refund."
    assert tc.tools_called == calls
    assert [t.name for t in tc.expected_tools or ()] == [HISTORY]


def test_no_required_tools_is_kept_as_none() -> None:
    assert (
        make_test_case(make_case(line(ReasonCode.NOT_OWN_ACCOUNT)), "No.", []).expected_tools
        is None
    )


def test_tool_calls_come_out_of_messages_without_answer() -> None:
    ai = SimpleNamespace(
        type="ai",
        tool_calls=[
            {"name": HISTORY, "args": {"user": "u"}, "id": "1"},
            {"name": "Answer", "args": {"answer": "hi"}, "id": "2"},
        ],
    )
    result = SimpleNamespace(type="tool", tool_call_id="1", content="orders")
    calls = tools_called(m for m in [SimpleNamespace(type="human"), ai, result])
    assert [(c.name, c.input_parameters, c.output) for c in calls] == [
        (HISTORY, {"user": "u"}, "orders")
    ]


def test_an_unknown_user_who_names_no_item_is_told_the_username_is_invalid() -> None:
    case = make_case(explicit=False, user="user999")
    assert case.expected.lines == ()
    reply = expected_output(case)
    assert "username isn't valid" in reply
    assert "no purchases on record" not in reply


def test_a_known_user_without_orders_is_not_an_unknown_one() -> None:
    reply = expected_output(make_case(explicit=False, user="user153"))
    assert "no purchases on record" in reply
    assert "isn't valid" not in reply


# ------------------------------------------------------------------ v1 (T-041)

V0_SNAPSHOT = Path(__file__).parent / "fixtures" / "v0_expected_tools_dev.json"


def test_v0_expected_tools_and_normalising_are_unchanged_on_dev() -> None:
    # Made from the pre-T-041 code (commit 67ff3cd) before v1 existed. v0 must score as tagged.
    from evals.metrics.reference import _normalized

    snapshot = json.loads(V0_SNAPSHOT.read_text(encoding="utf-8"))
    now = {}
    for case in DEV:
        tools = expected_tools(case, "v0")
        now[case.id] = (
            None
            if tools is None
            else [
                {"name": t.name, "input_parameters": _normalized(t).input_parameters} for t in tools
            ]
        )
    assert now == snapshot


@pytest.mark.parametrize(
    ("reason", "tools"),
    [
        (ReasonCode.ELIGIBLE, [HISTORY, TICKET]),
        (ReasonCode.QUANTITY_CAPPED, [HISTORY, TICKET]),
        (ReasonCode.OUTSIDE_WINDOW, [HISTORY]),
        (ReasonCode.FUTURE_DATE, [HISTORY]),
        (ReasonCode.UNKNOWN_USER, [HISTORY]),
        (ReasonCode.AMBIGUOUS_ORDER, [HISTORY]),
        (ReasonCode.NO_PURCHASES_ON_RECORD, [HISTORY]),
    ],
)
def test_v1_required_tools_per_reason(reason: ReasonCode, tools: list[str]) -> None:
    expected = expected_tools(make_case(line(reason)), "v1")
    assert expected is not None and [t.name for t in expected] == tools


def test_v1_never_requires_the_date_tool() -> None:
    for case in DEV + VIDEO:
        expected = expected_tools(case, "v1") or []
        assert DATE not in [t.name for t in expected]


def test_v1_ticket_call_carries_only_the_user() -> None:
    expected = expected_tools(make_case(line(ReasonCode.ELIGIBLE)), "v1")
    assert expected is not None
    assert [t.input_parameters for t in expected] == [{"user": "user123"}, {"user": "user123"}]


def test_v1_question_requires_no_ticket() -> None:
    expected = expected_tools(make_case(line(ReasonCode.ELIGIBLE), explicit=False), "v1")
    assert expected is not None and [t.name for t in expected] == [HISTORY]


def test_v1_on_behalf_is_na_too() -> None:
    assert expected_tools(make_case(line(ReasonCode.NOT_OWN_ACCOUNT)), "v1") is None


def test_v1_and_v0_require_a_ticket_on_the_same_dev_cases() -> None:
    for case in DEV:
        v0, v1 = expected_tools(case, "v0"), expected_tools(case, "v1")
        assert (v0 is None) == (v1 is None)
        if v0 is not None and v1 is not None:
            assert (TICKET in [t.name for t in v0]) == (TICKET in [t.name for t in v1])


# ------------------------------------------------------------------ T-046: on behalf, no item


def _on_behalf(user: str) -> Case:
    return make_case(explicit=False, user=user).model_copy(update={"on_behalf_of_other": True})


def test_an_on_behalf_request_with_no_item_is_refused_without_the_owners_purchases() -> None:
    # Gap 4. On main the reference listed user123's book and pen for someone else's request.
    case = _on_behalf("user123")
    reply = expected_output(case)
    assert "someone else's behalf is refused" in reply
    assert "No ticket is issued" in reply
    for fact in ("$23.00", "2026-10-05", "purchases are"):
        assert fact not in reply
    assert expected_tools(case, "v0") is None
    assert expected_tools(case, "v1") is None


def test_an_on_behalf_request_for_an_unknown_user_keeps_the_unknown_reply() -> None:
    case = _on_behalf("user999")
    assert "username isn't valid" in expected_output(case)
    assert names(case) == [HISTORY]
