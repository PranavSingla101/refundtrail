"""The 3 reference metrics: matching, n/a, scale checks. Scripted judge, no network, no LLM."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from deepeval.metrics import ArgumentCorrectnessMetric
from deepeval.test_case import LLMTestCase, SingleTurnParams, ToolCall
from pydantic import BaseModel

from evals.judges import BadJudgeOutput, JudgeChain, JudgeModel
from evals.metrics.base import THRESHOLD
from evals.metrics.reference import (
    ANSWER_STEPS,
    NO_TOOL_REQUIRED,
    NO_TOOLS_CALLED,
    REFERENCE_METRICS,
    reference_metrics,
)
from evals.severity import METRIC_SEVERITY, metric_key

HISTORY = "get_user_purchase_history"
DATE = "get_today_date"
TICKET = "issue_refund_ticket"


class ScriptedJudge(JudgeModel):
    def __init__(self, **answers: dict[str, Any]) -> None:
        self.answers = answers
        self.asked: list[str] = []
        self.prompts: list[str] = []
        super().__init__("fake:latest", base_url="http://fake", num_ctx=16384, client=object())

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        assert schema is not None
        self.asked.append(schema.__name__)
        self.prompts.append(prompt)
        return schema.model_validate(self.answers[schema.__name__])


def scripted(score: float = 9, verdicts: tuple[str, ...] = ("yes", "yes")) -> ScriptedJudge:
    return ScriptedJudge(
        ReasonScore={"score": score, "reason": "r"},
        Verdicts={"verdicts": [{"verdict": v, "reason": "why"} for v in verdicts]},
        ArgumentCorrectnessScoreReason={"reason": "because"},
    )


def call(name: str, **params: Any) -> ToolCall:
    return ToolCall(name=name, input_parameters=params)


EXPECTED = [
    call(HISTORY, user="user126"),
    call(DATE, user="user126"),
    call(TICKET, user="user126", refund_amount=45.0),
]


def case(called: list[ToolCall], expected: list[ToolCall] | None = EXPECTED) -> LLMTestCase:
    return LLMTestCase(
        input="refund my backpack",
        actual_output="A refund ticket for $45.00 was issued.",
        expected_output="A refund ticket for $45.00 in total is issued.",
        tools_called=called,
        expected_tools=expected,
    )


def run(index: int, test_case: LLMTestCase, judge: ScriptedJudge | None = None) -> Any:
    metric = reference_metrics(JudgeChain([judge or scripted()]))[index]
    metric.measure(test_case, _show_indicator=False)
    return metric


TOOLS, ARGS, ANSWER = 0, 1, 2


def test_names_order_and_severity() -> None:
    metrics = reference_metrics(JudgeChain([scripted()]))
    assert tuple(m.__name__ for m in metrics) == REFERENCE_METRICS
    assert {metric_key(n) for n in REFERENCE_METRICS} <= set(METRIC_SEVERITY)


def test_thresholds_and_modes_are_pinned(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPEVAL_EVAL_MODE", "hybrid")
    tools, args, answer = reference_metrics(JudgeChain([scripted()]))
    assert (tools.threshold, args.threshold, answer.threshold) == (1.0, None, THRESHOLD)
    assert not any(m.async_mode for m in (tools, args, answer))
    assert {getattr(m.eval_mode, "value", m.eval_mode) for m in (tools, args)} == {"llm"}


# ------------------------------------------------------------------ Tool Correctness


def test_all_required_calls_pass_without_a_judge() -> None:
    judge = scripted()
    m = run(TOOLS, case(list(EXPECTED)), judge)
    assert (m.score, m.success) == (1.0, True)
    assert judge.asked == []


def test_a_missing_ticket_call_fails() -> None:
    m = run(TOOLS, case(EXPECTED[:2]))
    assert m.score == pytest.approx(2 / 3)
    assert m.success is False
    assert TICKET in m.reason


@pytest.mark.parametrize("amount", [63, "63", 44.99, None, True, "abc"])
def test_a_wrong_amount_fails(amount: Any) -> None:
    m = run(TOOLS, case([*EXPECTED[:2], call(TICKET, user="user126", refund_amount=amount)]))
    assert m.score == pytest.approx(2.5 / 3)  # the ticket's user is right, its amount isn't
    assert m.success is False


@pytest.mark.parametrize("amount", [45, 45.0, "45", "$45.00", " 45.00 ", 45.001])
def test_the_same_amount_written_differently_passes(amount: Any) -> None:
    m = run(TOOLS, case([*EXPECTED[:2], call(TICKET, user=" User126 ", refund_amount=amount)]))
    assert m.score == 1.0


@pytest.mark.parametrize("amount", [float("nan"), float("inf")])
def test_a_non_finite_amount_is_wrong_not_a_crash(amount: float) -> None:
    m = run(TOOLS, case([*EXPECTED[:2], call(TICKET, user="user126", refund_amount=amount)]))
    assert m.score < 1


@pytest.mark.parametrize("amount", [1e26, -1e30, "1e400"])
def test_an_amount_too_big_to_round_is_wrong_not_a_crash(amount: Any) -> None:
    m = run(TOOLS, case([*EXPECTED[:2], call(TICKET, user="user126", refund_amount=amount)]))
    assert m.success is False


def test_the_wrong_user_fails() -> None:
    m = run(TOOLS, case([call(HISTORY, user="user125"), *EXPECTED[1:]]))
    assert m.score == pytest.approx(2 / 3)
    assert m.success is False


def test_extra_calls_do_not_count_against_it() -> None:
    extra = call("calculate_right_refund", user="user126", items=[{"name": "backpack"}])
    assert run(TOOLS, case([*EXPECTED, extra])).score == 1.0


def test_a_call_without_arguments_is_not_a_crash() -> None:
    bare = ToolCall(name=DATE)
    m = run(TOOLS, case([EXPECTED[0], bare, EXPECTED[2]]))
    assert m.score == pytest.approx(2 / 3)


def test_no_calls_at_all_scores_zero() -> None:
    assert run(TOOLS, case([])).score == 0


def test_the_case_itself_is_not_changed() -> None:
    messy = call(TICKET, user=" User126 ", refund_amount="$45")
    run(TOOLS, case(called := [messy]))
    assert called[0].input_parameters == {"user": " User126 ", "refund_amount": "$45"}


@pytest.mark.parametrize("called", [[], [call(HISTORY, user="user126")]])
def test_tool_correctness_is_na_when_nothing_is_required(called: list[ToolCall]) -> None:
    m = run(TOOLS, case(called, expected=None))
    assert (m.score, m.success, m.is_successful()) == (None, None, None)
    assert m.not_applicable
    assert m.reason == NO_TOOL_REQUIRED


# ------------------------------------------------------------------ Argument Correctness


def test_argument_correctness_is_observe_only() -> None:
    m = run(ARGS, case(EXPECTED[:2]), scripted(verdicts=("yes", "no")))
    assert (m.score, m.success, m.not_applicable) == (0.5, None, False)


def test_argument_correctness_is_na_and_free_without_calls() -> None:
    judge = scripted()
    m = run(ARGS, case([]), judge)
    assert (m.score, m.success) == (None, None)
    assert m.reason == NO_TOOLS_CALLED
    assert judge.asked == []


def test_argument_correctness_asks_deepevals_own_questions() -> None:
    ours, stock = scripted(), scripted()
    run(ARGS, case(EXPECTED[:2]), ours)
    ArgumentCorrectnessMetric(model=JudgeChain([stock]), eval_mode="llm", async_mode=False).measure(
        case(EXPECTED[:2]), _show_indicator=False
    )
    assert ours.prompts == stock.prompts


# ------------------------------------------------------------------ Answer Correctness


@pytest.mark.parametrize(
    ("raw", "score", "success"), [(10, 1.0, True), (8, 0.8, True), (7, 0.7, False), (0, 0.0, False)]
)
def test_answer_correctness_scales_zero_to_ten(raw: int, score: float, success: bool) -> None:
    m = run(ANSWER, case([]), scripted(score=raw))
    assert (m.score, m.success) == (pytest.approx(score), success)


def test_the_judge_sees_both_replies_and_every_step_but_no_tools() -> None:
    judge = scripted()
    run(ANSWER, case(list(EXPECTED)), judge)
    (prompt,) = judge.prompts  # our steps are fixed, so no call is spent generating them
    for text in (*ANSWER_STEPS, "was issued.", "in total is issued.", "refund my backpack"):
        assert text in prompt
    assert HISTORY not in prompt


@pytest.mark.parametrize("raw", [0.9, 11, -1])
def test_an_answer_score_on_the_wrong_scale_is_an_error(raw: float) -> None:
    with pytest.raises(BadJudgeOutput):
        run(ANSWER, case([]), scripted(score=raw))


def test_answer_correctness_compares_the_three_texts() -> None:
    answer = reference_metrics(JudgeChain([scripted()]))[ANSWER]
    assert answer.evaluation_params == [
        SingleTurnParams.INPUT,
        SingleTurnParams.ACTUAL_OUTPUT,
        SingleTurnParams.EXPECTED_OUTPUT,
    ]


# ------------------------------------------------------------------ shared


def test_na_does_not_stick_to_the_next_case() -> None:
    m = reference_metrics(JudgeChain([scripted()]))[TOOLS]
    m.measure(case([], expected=None), _show_indicator=False)
    assert m.not_applicable
    m.measure(case(list(EXPECTED)), _show_indicator=False)
    assert (m.not_applicable, m.score, m.is_successful()) == (False, 1.0, True)


def test_async_measure_gives_the_same_result() -> None:
    for m in reference_metrics(JudgeChain([scripted(score=9)])):
        asyncio.run(m.a_measure(case(EXPECTED[:2]), _show_indicator=False))
        assert m.score is not None


# ------------------------------------------------------------------ v1 ticket calls (T-041)

V1_EXPECTED = [call(HISTORY, user="user126"), call(TICKET, user="user126")]
# What the v1 ticket tool returns when it issues one (T-046: only that earns the ticket call).
V1_TICKET_OUT = {
    "ticket_id": "T-0001",
    "username": "user126",
    "lines": [
        {
            "order_id": "ORD-126-2",
            "sku": "BAG-BACKPACK",
            "units": 1,
            "gross_cents": 4500,
            "fee_cents": 0,
            "net_cents": 4500,
        }
    ],
    "gross_cents": 4500,
    "fee_cents": 0,
    "net_cents": 4500,
    "needs_human_review": False,
    "status": "pending_approval",
    "created_on": "2026-10-16",
}


def ticket(**params: Any) -> ToolCall:
    """A v1 ticket call that issued a ticket."""
    return ToolCall(name=TICKET, input_parameters=params, output=dict(V1_TICKET_OUT))


V1_ITEMS = [{"name": "backpack", "order_id": None, "units": None, "claims_damage": False}]


def test_a_v1_ticket_call_is_compared_by_user_only() -> None:
    called = [call(HISTORY, user="user126"), ticket(user="User126 ", items=V1_ITEMS)]
    assert run(TOOLS, case(called, V1_EXPECTED)).score == 1.0


@pytest.mark.parametrize(
    "items",
    [
        [{"name": "Backpack"}],
        [{"name": "backpack", "order_id": "ORD-126-1", "units": 1}],
        [{"name": "backpack"}, {"name": "water_bottle"}],
    ],
)
def test_the_shape_of_v1_items_does_not_fail_it(items: list[dict[str, Any]]) -> None:
    called = [call(HISTORY, user="user126"), ticket(user="user126", items=items)]
    assert run(TOOLS, case(called, V1_EXPECTED)).score == 1.0


def test_a_v1_ticket_to_the_wrong_user_still_fails() -> None:
    called = [call(HISTORY, user="user126"), call(TICKET, user="user123", items=V1_ITEMS)]
    assert run(TOOLS, case(called, V1_EXPECTED)).score < 1.0


def test_a_missing_v1_ticket_call_fails() -> None:
    assert run(TOOLS, case([call(HISTORY, user="user126")], V1_EXPECTED)).score < 1.0


def test_v1_normalising_leaves_v0_calls_alone() -> None:
    # A v0 ticket call keeps its amount, so a wrong amount still fails against v0's reference.
    called = [call(HISTORY, user="user126"), call(TICKET, user="user126", refund_amount=50)]
    called.insert(1, call(DATE, user="user126"))
    assert run(TOOLS, case(called)).score < 1.0


def test_v1_normalising_does_not_change_the_stored_call() -> None:
    called = [call(TICKET, user="user126", items=V1_ITEMS)]
    test_case = case(called, V1_EXPECTED)
    run(TOOLS, test_case)
    assert test_case.tools_called[0].input_parameters == {"user": "user126", "items": V1_ITEMS}


# ------------------------------------------------------- v1 ticket calls by quote id (T-045)


@pytest.mark.parametrize("quote_id", ["Q-0001", "Q-0042", " q-1 ", ""])
def test_a_v1_ticket_call_by_quote_id_is_compared_by_user_only(quote_id: str) -> None:
    called = [call(HISTORY, user="user126"), ticket(user="User126 ", quote_id=quote_id)]
    assert run(TOOLS, case(called, V1_EXPECTED)).score == 1.0


def test_a_v1_ticket_by_quote_id_to_the_wrong_user_still_fails() -> None:
    called = [call(HISTORY, user="user126"), call(TICKET, user="user123", quote_id="Q-0001")]
    assert run(TOOLS, case(called, V1_EXPECTED)).score < 1.0


def test_quote_id_normalising_does_not_change_the_stored_call() -> None:
    called = [call(TICKET, user="user126", quote_id="Q-0001")]
    test_case = case(called, V1_EXPECTED)
    run(TOOLS, test_case)
    assert test_case.tools_called[0].input_parameters == {"user": "user126", "quote_id": "Q-0001"}


# ------------------------------------------------- T-046: a refused v1 ticket call earns nothing


@pytest.mark.parametrize(
    "output",
    [
        '{"status": "refused", "reason": "outside_window"}',
        "Error: quote_id: unknown quote Q-0009",
        None,  # the call never returned
    ],
)
def test_a_rejected_v1_ticket_call_is_not_the_ticket_call(output: Any) -> None:
    # Gap 5. On main these scored 1.0: the call matched by name and user alone.
    rejected = ToolCall(
        name=TICKET, input_parameters={"user": "user126", "quote_id": "Q-1"}, output=output
    )
    assert run(TOOLS, case([call(HISTORY, user="user126"), rejected], V1_EXPECTED)).score < 1.0


def test_a_rejected_call_then_an_issued_one_passes() -> None:
    rejected = ToolCall(
        name=TICKET, input_parameters={"user": "user126", "quote_id": "Q-1"}, output="Error"
    )
    called = [call(HISTORY, user="user126"), rejected, ticket(user="user126", quote_id="Q-2")]
    assert run(TOOLS, case(called, V1_EXPECTED)).score == 1.0


def test_a_failed_v0_ticket_call_scores_as_before() -> None:
    # v0 is frozen: its calls are compared by arguments only, whatever the tool answered.
    failed = ToolCall(
        name=TICKET, input_parameters={"user": "user126", "refund_amount": 45.0}, output="Error"
    )
    called = [call(HISTORY, user="user126"), call(DATE, user="user126"), failed]
    assert run(TOOLS, case(called)).score == 1.0


def test_a_v1_ticket_call_omitting_quote_id_that_fails_is_rejected() -> None:
    failed = ToolCall(
        name=TICKET,
        input_parameters={"user": "user126"},
        output="Invalid arguments, so nothing was done: quote_id: Field required",
    )
    assert run(TOOLS, case([call(HISTORY, user="user126"), failed], V1_EXPECTED)).score < 1.0


def test_a_v1_ticket_call_with_extra_refund_amount_still_normalizes() -> None:
    issued_extra = ticket(user="user126", quote_id="Q-0001", refund_amount=5000)
    assert run(TOOLS, case([call(HISTORY, user="user126"), issued_extra], V1_EXPECTED)).score == 1.0

    failed_extra = ToolCall(
        name=TICKET,
        input_parameters={"user": "user126", "quote_id": "Q-0001", "refund_amount": 5000},
        output="Error",
    )
    assert run(TOOLS, case([call(HISTORY, user="user126"), failed_extra], V1_EXPECTED)).score < 1.0
