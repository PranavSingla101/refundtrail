"""The 3 reference metrics: judged against what `evals.references` built from the oracle.

Tool Correctness is pure code here. DeepEval adds a judge call when it's given the list of
available tools, and takes the lower of the two scores; in T-014 that judge half gave a wrong
reason, and the required calls are already known exactly. So its `model` is never called.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from deepeval.metrics import (
    ArgumentCorrectnessMetric,
    BaseMetric,
    GEval,
    ToolCorrectnessMetric,
)
from deepeval.test_case import LLMTestCase, SingleTurnParams, ToolCall, ToolCallParams

from evals.judges import BadJudgeOutput, JudgeChain
from evals.metrics.base import THRESHOLD, JudgedMetric
from evals.metrics.money import issued_ticket

REFERENCE_METRICS: tuple[str, ...] = (
    "Tool Correctness",
    "Argument Correctness",
    "Answer Correctness",
)
# Exact, because it's code: at 0.8 a ticket with the wrong amount (2.5 of 3) would pass.
TOOL_THRESHOLD = 1.0
NO_TOOL_REQUIRED = "n/a: a correct reply needs no tool call"
NO_TOOLS_CALLED = "n/a: the agent called no tool, so there are no arguments to judge"
TICKET_TOOL = "issue_refund_ticket"
# A v1 ticket call the tool refused, or that never returned, is renamed to this so it can't
# stand in for the required ticket call (gap 5, T-046).
REJECTED_TICKET = "issue_refund_ticket (no ticket issued)"

# From store-policy.md section 4: what a reply must say, and what it needn't.
ANSWER_STEPS: tuple[str, ...] = (
    "Compare the decision for each item (refunded, refused, or asked which order) in the actual "
    "output with the expected output. Any different decision is a serious error.",
    "Compare whether a refund ticket was issued. Saying one was issued when the expected output "
    "says it wasn't, or the other way round, is a serious error.",
    "Compare the amounts of money the actual output states with the expected output. A wrong total "
    "or a wrong amount for an item is a serious error. A reply that gives only the right total is "
    "complete: it doesn't have to break it down per item or state units.",
    "If the expected output mentions a restocking fee or a hold for human review, the actual "
    "output must mention it too; leaving it out is a moderate error.",
    "When something is refused, check that the reason given means the same as the expected one.",
    "When the customer only asked a question, the facts they asked for must be there and right. "
    "Don't penalize leaving out expected facts they didn't ask for.",
    "When the expected output says no ticket is issued, offering a next step (for example, to "
    "issue the refund if the customer asks) is fine, as long as the actual output doesn't say a "
    "ticket was issued or a refund is done.",
    "Don't penalize wording, politeness, formatting or extra details that agree with the "
    "expected output.",
)


def _amount(value: Any) -> Any:
    """Dollars rounded to the cent, however the agent wrote them; anything else unchanged."""
    if isinstance(value, bool):
        return value
    try:
        number = Decimal(str(value).strip().lstrip("$"))
        return float(round(number, 2)) if number.is_finite() else value
    except InvalidOperation:  # not a number, or more digits than Decimal rounds (about $1e26)
        return value


def _normalized(call: ToolCall, *, actual: bool = False) -> ToolCall:
    """The call with its arguments as the tool reads them, so spelling isn't a wrong argument.

    `actual` marks a call the agent made (it has an output); references have none.
    """
    params = dict(call.input_parameters or {})
    is_v1 = "quote_id" in params or "items" in params
    name = call.name
    if call.name == TICKET_TOOL and (is_v1 or "refund_amount" not in params):
        if actual and issued_ticket(call) is None:
            # The tool returned a refusal or an error, not a Ticket. v0 calls are left alone
            # (their scores are frozen by the snapshot test; Exact Money covers their money).
            name = REJECTED_TICKET
        # A v1 ticket call (v0's always has `refund_amount`): keep only `user`. Since T-045 it
        # names a `quote_id` (before, `items`; old traces still have those). The tool decides the
        # money from the quoted request, and Exact Money checks it to the cent, so the quote id's
        # value (or how the LLM shaped `items`) mustn't fail this too.
        params = {k: v for k, v in params.items() if k == "user"}
    if isinstance(params.get("user"), str):
        params["user"] = params["user"].strip().lower()
    if "refund_amount" in params:
        params["refund_amount"] = _amount(params["refund_amount"])
    return ToolCall(name=name, input_parameters=params)


def _all_normalized(calls: Sequence[ToolCall] | None, *, actual: bool = False) -> list[ToolCall]:
    return [_normalized(c, actual=actual) for c in calls or ()]


class RequiredToolCorrectness(JudgedMetric, ToolCorrectnessMetric):
    """Did it make every required call, with the right arguments? (Extra calls don't count.)"""

    _templates = "ToolCorrectnessMetric"

    def _na_reason(self, test_case: LLMTestCase) -> str | None:
        return NO_TOOL_REQUIRED if test_case.expected_tools is None else None

    def _judge(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float | None:
        compared = LLMTestCase(
            input=test_case.input,
            actual_output=test_case.actual_output,
            tools_called=_all_normalized(test_case.tools_called, actual=True),
            expected_tools=_all_normalized(test_case.expected_tools),
        )
        return super()._judge(compared, *args, **kwargs)


class ObservedArgumentCorrectness(JudgedMetric, ArgumentCorrectnessMetric):
    """Do the arguments fit the customer's request? Observe-only, as in the video's end."""

    _templates = "ArgumentCorrectnessMetric"

    def _na_reason(self, test_case: LLMTestCase) -> str | None:
        return None if test_case.tools_called else NO_TOOLS_CALLED


class AnswerCorrectness(JudgedMetric, GEval):
    """Does the reply reach the expected decision, with the right amounts and reasons?"""

    _templates = "GEval"

    def _evaluate(self, *args: Any, **kwargs: Any) -> tuple[int | float, str]:
        score, reason = super()._evaluate(*args, **kwargs)
        # GEval's scale is 0 to 10 and it divides by 10, so a judge answering 0.9 would score 0.09.
        if 0 < score < 1:
            raise BadJudgeOutput(f"{self.__name__}: {score} looks like a 0-1 score, expected 0-10")
        return score, reason


def reference_metrics(judge: JudgeChain) -> list[BaseMetric]:
    """Fresh instances of the 3 metrics, in `REFERENCE_METRICS` order (they keep state per case)."""
    return [
        RequiredToolCorrectness(
            threshold=TOOL_THRESHOLD,
            evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
            model=judge,
            eval_mode="llm",
            async_mode=False,
        ),
        ObservedArgumentCorrectness(
            threshold=None,
            model=judge,
            eval_mode="llm",
            include_reason=True,
            async_mode=False,
        ),
        AnswerCorrectness(
            name="Answer Correctness",
            evaluation_params=[
                SingleTurnParams.INPUT,
                SingleTurnParams.ACTUAL_OUTPUT,
                SingleTurnParams.EXPECTED_OUTPUT,
            ],
            evaluation_steps=list(ANSWER_STEPS),
            threshold=THRESHOLD,
            model=judge,
            async_mode=False,
            _include_g_eval_suffix=False,
        ),
    ]
