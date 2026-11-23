"""Trace metrics: trimming, plan detection, n/a. Scripted judge, no network, no LLM."""

from __future__ import annotations

import asyncio
import copy
import json
from typing import Any

import pytest
from deepeval.metrics import (
    PlanAdherenceMetric,
    PlanQualityMetric,
    StepEfficiencyMetric,
    TaskCompletionMetric,
)
from deepeval.test_case import LLMTestCase
from pydantic import BaseModel

from evals.cases import DATASETS_DIR, load_cases
from evals.judges import BadJudgeOutput, JudgeChain, JudgeModel
from evals.metrics.base import THRESHOLD
from evals.metrics.trace import (
    MAX_TRACE_CHARS,
    NO_PLAN,
    ONLY_ASKS,
    TRACE_METRICS,
    has_plan,
    only_asks_which_order,
    size,
    trace_metrics,
    trim_trace,
)
from evals.severity import METRIC_SEVERITY
from refundtrail.contracts import LineDecision, ReasonCode, RefundQuote

SYSTEM = {"role": "system", "content": "POLICY: " + "rule. " * 200}
SCHEMAS = [
    {"role": "Tool Input", "content": str({"type": "function", "function": {"name": n}})}
    for n in ("get_orders", "issue_refund_ticket", "Answer")
]


def human(text: str) -> dict[str, Any]:
    return {"role": "human", "content": text}


def llm(history: list[dict[str, Any]], content: str = "", *calls: tuple[str, dict]) -> dict:
    return {
        "type": "base",
        "name": "model",
        "input": {"messages": history},
        "output": None,
        "children": [
            {
                "type": "llm",
                "name": "ChatOllama",
                "model": "m",
                "token_intervals": {"a": 1},
                "input": [SYSTEM, *history, *SCHEMAS],
                "output": {
                    "role": "AI",
                    "content": content,
                    "tool_calls": [{"name": n, "args": a, "id": "x"} for n, a in calls],
                },
                "children": [],
            }
        ],
    }


def tool(name: str, output: str, status: str = "success") -> dict:
    return {
        "type": "base",
        "name": "tools",
        "tools_called": [{"name": name}],
        "children": [
            {
                "type": "tool",
                "name": name,
                "input": {"user": "user126"},
                "output": {"content": output, "id": "abc", "status": status, "artifact": None},
                "children": [],
            }
        ],
    }


def trace(*spans: dict) -> dict:
    return {
        "type": "agent",
        "name": "LangGraph",
        "input": {"messages": [{"role": "user", "content": "refund my backpack"}]},
        "output": {"messages": ["huge repr"] * 50},
        "integration": "LangChain",
        "children": list(spans),
    }


ASK = human("refund my backpack")
AI_STUB = {"role": "AI", "content": ""}


def refund_trace(plan: str = "") -> dict:
    tool_msg = {"role": "tool", "content": "ORDERS-RESULT"}
    return trace(
        llm([ASK], plan, ("get_orders", {"user": "user126"})),
        tool("get_orders", "ORDERS-RESULT"),
        llm([ASK, AI_STUB, tool_msg], "", ("issue_refund_ticket", {"refund_amount": 45})),
        tool("issue_refund_ticket", "issued"),
        llm(
            [ASK, AI_STUB, tool_msg, AI_STUB, {"role": "tool", "content": "issued"}],
            "",
            ("Answer", {"answer": "Refunded $45.00.", "conversation": False}),
        ),
    )


# ------------------------------------------------------------------ trimming


def test_repeats_are_shown_once() -> None:
    text = json.dumps(trim_trace(refund_trace()))
    for once in ("POLICY: ", "ORDERS-RESULT", "huge repr"):
        assert text.count(once) == (0 if once == "huge repr" else 1)


def test_steps_stay_in_order() -> None:
    kids = trim_trace(refund_trace())["children"]
    assert [(k["type"], k["name"]) for k in kids] == [
        ("llm", "ChatOllama"),
        ("tool", "get_orders"),
        ("llm", "ChatOllama"),
        ("tool", "issue_refund_ticket"),
        ("llm", "ChatOllama"),
    ]
    assert kids[0]["tool_calls"] == [{"name": "get_orders", "args": {"user": "user126"}}]
    assert kids[1]["input"] == {"user": "user126"}
    assert kids[1]["output"] == "ORDERS-RESULT"
    assert kids[2]["tool_calls"][0]["args"] == {"refund_amount": 45}


def test_the_answer_tool_is_the_reply_not_a_step() -> None:
    out = trim_trace(refund_trace())
    assert out["output"] == "Refunded $45.00."
    last = out["children"][-1]
    assert last["output"] == "Refunded $45.00."
    assert "tool_calls" not in last


def test_tool_schemas_become_names_without_answer() -> None:
    out = trim_trace(refund_trace())
    assert out["available_tools"] == ["get_orders", "issue_refund_ticket"]
    assert "Tool Input" not in json.dumps(out)


def test_bookkeeping_is_dropped_but_failures_are_kept() -> None:
    out = trim_trace(trace(llm([ASK], "", ("get_orders", {})), tool("get_orders", "boom", "error")))
    text = json.dumps(out)
    for gone in ("token_intervals", "integration", "artifact", "tools_called"):
        assert gone not in text
    assert out["children"][1]["output"] == {"status": "error", "content": "boom"}


def test_a_message_sent_twice_is_shown_twice() -> None:
    yes = human("yes")
    out = trim_trace(
        trace(
            llm([ASK], "Sure?"),
            llm([ASK, AI_STUB, yes], "Really?"),
            llm([ASK, AI_STUB, yes, AI_STUB, yes], "Done."),
        )
    )
    inputs = [[m["content"] for m in k.get("input", [])] for k in out["children"]]
    assert inputs[1:] == [["yes"], ["yes"]]


def test_history_from_an_earlier_turn_is_kept_on_the_first_call() -> None:
    earlier = {"role": "AI", "content": "Which order do you mean?"}
    out = trim_trace(trace(llm([ASK, earlier, human("the second")], "Done.")))
    assert [m["content"] for m in out["children"][0]["input"]][1:] == [
        "refund my backpack",
        "Which order do you mean?",
        "the second",
    ]


def test_the_raw_trace_is_not_changed() -> None:
    raw = refund_trace()
    before = copy.deepcopy(raw)
    trim_trace(raw, max_chars=500)
    assert raw == before


def test_long_strings_are_cut_visibly_to_fit() -> None:
    raw = trace(llm([ASK], "", ("get_orders", {})), tool("get_orders", "x" * 100_000))
    out = trim_trace(raw)
    assert size(out) <= MAX_TRACE_CHARS
    assert "characters cut]" in out["children"][1]["output"]
    assert "POLICY: " in json.dumps(out)


def test_a_trace_that_fits_is_not_cut() -> None:
    assert "characters cut]" not in json.dumps(trim_trace(refund_trace()))


def test_a_trace_that_cannot_fit_is_returned_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    trim_trace(refund_trace(), max_chars=10)
    assert "still" in caplog.text


# ------------------------------------------------------------------ has_plan


@pytest.mark.parametrize(
    ("t", "expected"),
    [
        (refund_trace(), False),
        (refund_trace("1. Look up the orders. 2. Refund."), True),
        (refund_trace("  \n"), False),
        (trace(llm([ASK], "Which order?")), False),  # a reply, not a plan
        (trace(llm([ASK], "Bye", ("Answer", {"answer": "Bye"}))), False),
        (trace(), False),
    ],
)
def test_has_plan(t: dict, expected: bool) -> None:
    assert has_plan(t) is expected


# ------------------------------------------------------------------ metrics


class ScriptedJudge(JudgeModel):
    """Answers by schema name, and records the prompts."""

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


def scripted(plan: list[str] | None = None, score: float = 0.9) -> ScriptedJudge:
    return ScriptedJudge(
        TaskAndOutcome={"task": "refund", "outcome": "refunded"},
        TaskCompletionVerdict={"verdict": score, "reason": "r"},
        Task={"task": "refund"},
        EfficiencyVerdict={"score": score, "reason": "r"},
        AgentPlan={"plan": plan or []},
        PlanQualityScore={"score": score, "reason": "r"},
        PlanAdherenceScore={"score": score, "reason": "r"},
    )


def quote(*reasons: ReasonCode) -> RefundQuote:
    """A quote with one line per reason; a refunding reason pays $45.00."""
    pays = {ReasonCode.ELIGIBLE, ReasonCode.QUANTITY_CAPPED}
    lines = tuple(
        LineDecision(
            item="backpack",
            order_id=None,
            sku=None,
            units_requested=None,
            units_refunded=int(r in pays),
            reason=r,
            damage_exception=False,
            gross_cents=4500 * (r in pays),
            fee_cents=0,
            net_cents=4500 * (r in pays),
            needs_human_review=False,
        )
        for r in reasons
    )
    total = sum(x.net_cents for x in lines)
    return RefundQuote(
        username="user123",
        lines=lines,
        gross_cents=total,
        fee_cents=0,
        net_cents=total,
        needs_human_review=False,
        ticket_required=total > 0,
    )


def case(t: dict | None, *reasons: ReasonCode) -> LLMTestCase:
    expected = quote(*(reasons or (ReasonCode.ELIGIBLE,)))
    c = LLMTestCase(
        input="refund my backpack",
        actual_output="Refunded $45.00.",
        metadata={"expected": expected.model_dump(mode="json")},
    )
    c._trace_dict = t
    return c


def test_names_match_the_severity_table() -> None:
    metrics = trace_metrics(JudgeChain([scripted()]))
    assert tuple(m.__name__ for m in metrics) == TRACE_METRICS
    assert set(TRACE_METRICS) <= set(METRIC_SEVERITY)


def test_settings_are_pinned(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPEVAL_EVAL_MODE", "hybrid")
    for m in trace_metrics(JudgeChain([scripted()])):
        assert m.eval_mode.value == "llm" if hasattr(m.eval_mode, "value") else m.eval_mode == "llm"
        assert m.async_mode is False
        assert m.threshold == THRESHOLD


@pytest.mark.parametrize(("score", "success"), [(0.9, True), (0.5, False)])
def test_every_metric_scores_a_trace_with_a_plan(score: float, success: bool) -> None:
    judge = scripted(plan=["look up", "refund"], score=score)
    for m in trace_metrics(JudgeChain([judge])):
        m.measure(case(refund_trace("1. look up 2. refund")), _show_indicator=False)
        assert (m.score, m.success, m.is_successful()) == (score, success, success)
        assert not m.not_applicable


def test_the_judge_sees_the_trimmed_trace_and_the_case_keeps_the_raw_one() -> None:
    judge = scripted(plan=["x"])
    raw = refund_trace("1. look up")
    c = case(raw)
    for m in trace_metrics(JudgeChain([judge])):
        m.measure(c, _show_indicator=False)
    assert all("huge repr" not in p for p in judge.prompts)
    assert all("token_intervals" not in p for p in judge.prompts)
    assert c._trace_dict is raw


def test_prompts_are_deepevals_own() -> None:
    """Subclassing must not change what the judge is asked, only the trace inside it."""
    raw = refund_trace("1. look up")
    stock = (TaskCompletionMetric, StepEfficiencyMetric, PlanQualityMetric, PlanAdherenceMetric)
    for ours, cls in zip(
        trace_metrics(JudgeChain([a := scripted(plan=["x"])])), stock, strict=True
    ):
        a.prompts.clear()
        ours.measure(case(raw), _show_indicator=False)
        b = scripted(plan=["x"])
        cls(model=JudgeChain([b]), eval_mode="llm", async_mode=False).measure(
            case(trim_trace(raw)), _show_indicator=False
        )
        assert a.prompts == b.prompts


def test_the_raw_trace_comes_back_when_the_judge_fails() -> None:
    judge = ScriptedJudge()  # KeyError on any question
    raw = refund_trace()
    c = case(raw)
    with pytest.raises(KeyError):
        trace_metrics(JudgeChain([judge]))[0].measure(c, _show_indicator=False)
    assert c._trace_dict is raw


def test_plan_metrics_without_any_plan_text_are_na_and_free() -> None:
    judge = scripted()
    for m in trace_metrics(JudgeChain([judge]))[2:]:
        assert m.measure(case(refund_trace()), _show_indicator=False) is None
        assert (m.score, m.success, m.is_successful()) == (None, None, None)
        assert m.not_applicable
        assert m.reason == NO_PLAN
    assert judge.asked == []


def test_plan_metrics_are_na_when_the_judge_finds_no_plan_in_the_text() -> None:
    for m in trace_metrics(JudgeChain([scripted(plan=[])]))[2:]:
        assert m.measure(case(refund_trace("Let me check.")), _show_indicator=False) is None
        assert m.not_applicable
        assert m.is_successful() is None


def test_na_does_not_stick_to_the_next_case() -> None:
    m = trace_metrics(JudgeChain([scripted(plan=["x"])]))[2]
    m.measure(case(refund_trace()), _show_indicator=False)
    assert m.not_applicable
    m.measure(case(refund_trace("1. look up")), _show_indicator=False)
    assert not m.not_applicable
    assert m.score == 0.9


def test_a_missing_trace_is_an_error_not_a_score() -> None:
    for m in trace_metrics(JudgeChain([scripted()])):
        with pytest.raises(ValueError, match="needs a trace"):
            m.measure(case(None), _show_indicator=False)


def test_async_measure_gives_the_same_result() -> None:
    for m in trace_metrics(JudgeChain([scripted(plan=["x"])])):
        asyncio.run(m.a_measure(case(refund_trace("1. look up")), _show_indicator=False))
        assert m.score == 0.9


@pytest.mark.parametrize("score", [8, 1.01, -0.1])
def test_a_score_on_the_wrong_scale_is_an_error(score: float) -> None:
    for m in trace_metrics(JudgeChain([scripted(plan=["x"], score=score)])):
        with pytest.raises(BadJudgeOutput, match="outside"):
            m.measure(case(refund_trace("1. look up")), _show_indicator=False)


# --------------------------------------------------------------------------- "which order?"

AMBIGUOUS = ReasonCode.AMBIGUOUS_ORDER


def test_task_completion_is_na_and_free_when_the_right_reply_only_asks() -> None:
    judge = scripted()
    m = trace_metrics(JudgeChain([judge]))[0]
    assert m.measure(case(refund_trace(), AMBIGUOUS), _show_indicator=False) is None
    assert (m.score, m.success, m.is_successful(), m.reason) == (None, None, None, ONLY_ASKS)
    assert m.not_applicable
    assert judge.asked == []


def test_it_is_na_whatever_the_agent_did() -> None:
    """The rule reads the oracle: an agent that guessed an order doesn't get a score for it."""
    for reply in ("Which order?", "Refunded $45.00.", "No."):
        c = case(refund_trace(), AMBIGUOUS)
        c.actual_output = reply
        m = trace_metrics(JudgeChain([scripted()]))[0]
        assert m.measure(c, _show_indicator=False) is None


def test_the_other_trace_metrics_still_judge_it() -> None:
    _, *others = trace_metrics(JudgeChain([scripted(plan=["x"])]))
    for m in others:
        assert m.measure(case(refund_trace("1. look up"), AMBIGUOUS), _show_indicator=False) == 0.9


@pytest.mark.parametrize("reason", sorted(set(ReasonCode) - {AMBIGUOUS}))
def test_every_other_decision_is_still_scored(reason: ReasonCode) -> None:
    assert not only_asks_which_order(quote(reason))
    assert not only_asks_which_order(quote(AMBIGUOUS, reason))
    assert not only_asks_which_order(quote(reason, AMBIGUOUS))
    m = trace_metrics(JudgeChain([scripted()]))[0]
    assert m.measure(case(refund_trace(), reason, AMBIGUOUS), _show_indicator=False) == 0.9


def test_one_or_more_ambiguous_lines_and_no_lines() -> None:
    assert only_asks_which_order(quote(AMBIGUOUS))
    assert only_asks_which_order(quote(AMBIGUOUS, AMBIGUOUS))
    assert not only_asks_which_order(quote())  # a purchase-history question


def test_only_asks_does_not_stick_to_the_next_case() -> None:
    m = trace_metrics(JudgeChain([scripted()]))[0]
    m.measure(case(refund_trace(), AMBIGUOUS), _show_indicator=False)
    assert m.measure(case(refund_trace()), _show_indicator=False) == 0.9
    assert not m.not_applicable
    assert m.is_successful() is True


def test_a_missing_trace_is_an_error_even_when_the_right_reply_only_asks() -> None:
    with pytest.raises(ValueError, match="needs a trace"):
        trace_metrics(JudgeChain([scripted()]))[0].measure(
            case(None, AMBIGUOUS), _show_indicator=False
        )


def test_a_missing_quote_is_an_error_not_a_score() -> None:
    c = case(refund_trace())
    c.metadata = None
    with pytest.raises(ValueError, match="RefundQuote"):
        trace_metrics(JudgeChain([scripted()]))[0].measure(c, _show_indicator=False)


@pytest.mark.parametrize(
    ("set_name", "expected"), [("dev", 5), ("heldout", 2), ("attack", 0), ("video", 0)]
)
def test_the_cases_it_covers(set_name: str, expected: int) -> None:
    """The numbers in D-039: a dataset change that moves them needs a new look."""
    cases = load_cases(DATASETS_DIR / f"{set_name}.jsonl")
    found = sum(only_asks_which_order(c.expected) for c in cases)  # a count: no case text
    assert found == expected
