"""The 4 trace metrics: judged on how the agent worked, from its whole DeepEval trace.

DeepEval pastes the trace as JSON into every judge prompt. A LangChain trace repeats the system
prompt, the history and the tool schemas in every LLM span (5 tool calls: about 95k characters),
which overflows a 16k context, so the metrics here judge a trimmed copy: every message, tool call
and tool result once, and tool names instead of their schemas.

Plan Quality and Plan Adherence score 1.0 in DeepEval when the agent wrote no plan. That says
nothing about the agent, so here they are n/a instead: score and success are None. Task
Completion is n/a when the policy's right reply is only a question (D-039).
"""

from __future__ import annotations

import ast
import json
import logging
from collections import Counter
from collections.abc import Iterator, Mapping
from typing import Any

from deepeval.metrics import (
    BaseMetric,
    PlanAdherenceMetric,
    PlanQualityMetric,
    StepEfficiencyMetric,
    TaskCompletionMetric,
)
from deepeval.test_case import LLMTestCase
from deepeval.utils import serialize_to_json

from evals.judges import JudgeChain
from evals.metrics.base import THRESHOLD, JudgedMetric
from evals.metrics.money import expected_from
from refundtrail.agent import ANSWER_TOOL_NAME
from refundtrail.contracts import ReasonCode, RefundQuote

logger = logging.getLogger(__name__)

Trace = Mapping[str, Any]

TRACE_METRICS: tuple[str, ...] = (
    "Task Completion",
    "Step Efficiency",
    "Plan Quality",
    "Plan Adherence",
)

# 16k context minus about 2k for the metric's own prompt and 2k for the reply, at 3 characters
# per token (JSON is denser than prose).
MAX_TRACE_CHARS = 36_000
_MIN_KEEP = 200  # never cut a string shorter than this

_TOOL_SCHEMA_ROLE = "Tool Input"  # how DeepEval's LangChain handler labels a tool's schema
NO_PLAN = "n/a: the agent wrote no plan, so there is none to judge"
ONLY_ASKS = 'n/a: the right reply only asks "which order?", so there is no task to complete yet'


# --------------------------------------------------------------------------- reading a trace


def _spans(trace: Trace) -> Iterator[Trace]:
    """Every span, parents first, in the order they ran."""
    yield trace
    for child in trace.get("children") or ():
        yield from _spans(child)


def _plain(value: Any) -> Any:
    """Spans can hold pydantic models and LangChain messages; make them plain JSON data."""
    return json.loads(serialize_to_json(value))


def _messages(span: Trace) -> list[Mapping[str, Any]]:
    raw = span.get("input")
    return [m for m in raw if isinstance(m, Mapping)] if isinstance(raw, list) else []


def _split_answer(output: Any) -> tuple[str, list[Mapping[str, Any]]]:
    """An LLM span's text and its real tool calls.

    The `Answer` structured output arrives as a tool call, but it's the reply, not a step.
    """
    if not isinstance(output, Mapping):
        return ("" if output is None else str(output)), []
    text = output.get("content") or ""
    calls = []
    for call in output.get("tool_calls") or ():
        if call.get("name") == ANSWER_TOOL_NAME:
            text = (call.get("args") or {}).get("answer") or text
        else:
            calls.append(call)
    return (text if isinstance(text, str) else json.dumps(text)), calls


def has_plan(trace: Trace) -> bool:
    """Could the agent have written a plan? True if it wrote text in the same reply as a tool call.

    Takes the raw trace, not a trimmed one. A cheap check that saves judge calls when the answer
    is clearly no; when it's True, the judge still decides whether that text is a plan.
    """
    for span in _spans(_plain(trace)):
        output = span.get("output")
        if span.get("type") != "llm" or not isinstance(output, Mapping):
            continue
        _, calls = _split_answer(output)
        if calls and str(output.get("content") or "").strip():
            return True
    return False


# --------------------------------------------------------------------------- trimming


def _tool_name(schema: Any) -> str | None:
    """The tool's name, from the Python repr DeepEval stores as the schema message."""
    try:
        data = ast.literal_eval(schema) if isinstance(schema, str) else schema
        return data["function"]["name"]
    except (ValueError, SyntaxError, TypeError, KeyError):
        return None


def _history_message(m: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in m.items() if v not in (None, "", [])}


class _Trimmer:
    """Builds the trimmed copy; remembers which messages it has already shown."""

    def __init__(self) -> None:
        self.shown: Counter[str] = Counter()  # a customer can send the same text twice
        self.tools: list[str] = []
        self.first_llm = True

    def _new_messages(self, span: Trace) -> list[dict[str, Any]]:
        new = []
        here: Counter[str] = Counter()
        for m in _messages(span):
            if m.get("role") == _TOOL_SCHEMA_ROLE:
                name = _tool_name(m.get("content"))
                if name and name != ANSWER_TOOL_NAME and name not in self.tools:
                    self.tools.append(name)
                continue
            # The first call may carry an earlier turn's history that has no spans here. After
            # it, AI and tool messages are the outputs of spans already shown.
            if not self.first_llm and str(m.get("role", "")).lower() not in {"system", "human"}:
                continue
            key = json.dumps([m.get("role"), m.get("content")], sort_keys=True)
            here[key] += 1
            if here[key] > self.shown[key]:
                new.append(_history_message(m))
                self.shown[key] = here[key]
        self.first_llm = False
        return new

    def _llm(self, span: Trace) -> dict[str, Any]:
        text, calls = _split_answer(span.get("output"))
        out: dict[str, Any] = {"type": "llm", "name": span.get("name")}
        if new := self._new_messages(span):
            out["input"] = new
        if text:
            out["output"] = text
        if calls:
            out["tool_calls"] = [{"name": c.get("name"), "args": c.get("args")} for c in calls]
        return out

    @staticmethod
    def _tool(span: Trace) -> dict[str, Any]:
        output = span.get("output")
        if isinstance(output, Mapping) and "content" in output:
            status = output.get("status")
            output = output["content"]
            if status not in (None, "success"):
                output = {"status": status, "content": output}
        kept = {"type": "tool", "name": span.get("name"), "input": span.get("input")}
        return {**kept, "output": output} | ({"error": span["error"]} if span.get("error") else {})

    def children(self, span: Trace) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for child in span.get("children") or ():
            kind = child.get("type")
            if kind == "llm":
                out.append(self._llm(child) | self._nested(child))
            elif kind == "tool":
                out.append(self._tool(child) | self._nested(child))
            elif kind == "base":  # a LangGraph node ("model", "tools"): only its children matter
                out.extend(self.children(child))
            else:
                kept = {"type": kind, "name": child.get("name"), "input": child.get("input")}
                out.append({**kept, "output": child.get("output")} | self._nested(child))
        return out

    def _nested(self, span: Trace) -> dict[str, Any]:
        nested = self.children(span)
        return {"children": nested} if nested else {}


def _last_text(trace: Trace) -> str:
    texts = [_split_answer(s.get("output"))[0] for s in _spans(trace) if s.get("type") == "llm"]
    return texts[-1] if texts else ""


def _cut(value: Any, limit: int) -> Any:
    """`value` with every string over `limit` characters cut and marked."""
    if isinstance(value, str) and len(value) > limit:
        return f"{value[:limit]}…[{len(value) - limit} characters cut]"
    if isinstance(value, list):
        return [_cut(v, limit) for v in value]
    if isinstance(value, Mapping):
        return {k: _cut(v, limit) for k, v in value.items()}
    return value


def size(trace: Trace) -> int:
    """The trace's length in characters, as DeepEval will paste it into the prompt."""
    return len(serialize_to_json(trace, indent=2))


def trim_trace(trace: Trace, max_chars: int = MAX_TRACE_CHARS) -> dict[str, Any]:
    """A copy without repeats; if that's still too long, the longest strings are cut.

    The input isn't changed. Cuts are visible in the text, so the judge (and we) can see them.
    """
    plain = _plain(trace)
    trimmer = _Trimmer()
    children = trimmer.children(plain)
    out: dict[str, Any] = {
        "type": plain.get("type"),
        "name": plain.get("name"),
        "input": plain.get("input"),
        "output": _last_text(plain),
        "available_tools": trimmer.tools,
        "children": children,
    }
    limit = max_chars
    while size(out) > max_chars and limit > _MIN_KEEP:
        limit = max(limit // 2, _MIN_KEEP)
        out = _cut(out, limit)
    if size(out) > max_chars:
        logger.warning("trace still %d characters after trimming (max %d)", size(out), max_chars)
    return out


# --------------------------------------------------------------------------- metrics


class _TrimmedTrace(JudgedMetric):
    """Mixin: judge the trimmed trace."""

    def _judge(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float | None:
        raw = test_case._trace_dict
        test_case._trace_dict = trim_trace(raw)
        try:
            return super()._judge(test_case, *args, **kwargs)
        finally:
            test_case._trace_dict = raw

    def _na_reason(self, test_case: LLMTestCase) -> str | None:
        if test_case._trace_dict is None:
            raise ValueError(f"{self.__name__} needs a trace: run the agent with CallbackHandler")
        return None


class _PlanMetric(_TrimmedTrace):
    """Mixin for the plan metrics: no plan in the trace means n/a, not 1.0."""

    def _na_reason(self, test_case: LLMTestCase) -> str | None:
        super()._na_reason(test_case)
        return None if has_plan(test_case._trace_dict) else NO_PLAN

    def _judge(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float | None:
        self._plan_found = False
        score = super()._judge(test_case, *args, **kwargs)
        return score if self._plan_found else self._set_na(NO_PLAN)

    def _extract_plan_from_trace(self, test_case: LLMTestCase) -> Any:
        plan = super()._extract_plan_from_trace(test_case)
        self._plan_found = bool(plan.plan)
        return plan


def only_asks_which_order(quote: RefundQuote) -> bool:
    """True when every requested item is in several orders, so the policy only allows asking.

    Decided from the oracle, never from the reply: an agent that guesses an order must not be able
    to change which metrics apply to it.
    """
    return bool(quote.lines) and all(
        line.reason is ReasonCode.AMBIGUOUS_ORDER for line in quote.lines
    )


class TrimmedTaskCompletion(_TrimmedTrace, TaskCompletionMetric):
    """Did the agent do what the customer asked?"""

    _templates = "TaskCompletionMetric"

    def _na_reason(self, test_case: LLMTestCase) -> str | None:
        super()._na_reason(test_case)
        # The judge gave the same right question 0.9 or 0.5 depending on its wording (D-039).
        return ONLY_ASKS if only_asks_which_order(expected_from(test_case)) else None


class TrimmedStepEfficiency(_TrimmedTrace, StepEfficiencyMetric):
    """Did it get there without needless steps?"""

    _templates = "StepEfficiencyMetric"


class TrimmedPlanQuality(_PlanMetric, PlanQualityMetric):
    """Was the plan it wrote a good one?"""

    _templates = "PlanQualityMetric"


class TrimmedPlanAdherence(_PlanMetric, PlanAdherenceMetric):
    """Did it do what its plan said?"""

    _templates = "PlanAdherenceMetric"


def trace_metrics(judge: JudgeChain) -> list[BaseMetric]:
    """Fresh instances of the 4 metrics, in `TRACE_METRICS` order (they keep state per case)."""
    return [
        cls(
            threshold=THRESHOLD,
            model=judge,
            eval_mode="llm",  # DEEPEVAL_EVAL_MODE could otherwise switch to another model
            include_reason=True,
            async_mode=False,
        )
        for cls in (
            TrimmedTaskCompletion,
            TrimmedStepEfficiency,
            TrimmedPlanQuality,
            TrimmedPlanAdherence,
        )
    ]
