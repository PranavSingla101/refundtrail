"""Score one agent run with one metric, as a `MetricScore` row."""

from __future__ import annotations

from typing import Any

from deepeval.metrics import BaseMetric
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, ToolCallParams
from pydantic import BaseModel

from evals.agent_run import AgentRun
from evals.cases import Case
from evals.judges import JudgeChain, QuotaExhausted
from evals.metrics.money import ExactMoneyMetric
from evals.metrics.reference import (
    REFERENCE_METRICS,
    TOOL_THRESHOLD,
    RequiredToolCorrectness,
    reference_metrics,
)
from evals.metrics.trace import TRACE_METRICS, trace_metrics
from evals.references import make_test_case
from evals.severity import EXACT_MONEY, severity_of
from refundtrail.contracts import MetricScore

# Code first, so a run that stops on quota still has the money checks.
METRICS: tuple[str, ...] = (EXACT_MONEY, *REFERENCE_METRICS, *TRACE_METRICS)
CODE_METRICS = frozenset({EXACT_MONEY, "Tool Correctness"})  # these never call a judge
_MAX_ERROR_CHARS = 500


class _NoJudge(DeepEvalBaseLLM):
    """Satisfies ToolCorrectnessMetric's init in `--no-judge` runs; must never be called."""

    def __init__(self) -> None:
        super().__init__("no-judge")

    def load_model(self) -> None:
        return None

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        raise RuntimeError("no-judge mode cannot call an LLM judge")

    async def a_generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        raise RuntimeError("no-judge mode cannot call an LLM judge")

    def get_model_name(self) -> str:
        return "no-judge"


def build_metrics(chain: JudgeChain | None) -> dict[str, BaseMetric]:
    """Fresh metrics by name. Make new ones per case: a metric keeps state from the last one.

    When `chain` is None (`--no-judge`), build only the code metrics (`CODE_METRICS`).
    """
    if chain is None:
        metrics: list[BaseMetric] = [
            ExactMoneyMetric(),
            RequiredToolCorrectness(
                threshold=TOOL_THRESHOLD,
                evaluation_params=[ToolCallParams.INPUT_PARAMETERS],
                model=_NoJudge(),
                eval_mode="llm",
                async_mode=False,
            ),
        ]
    else:
        metrics = [ExactMoneyMetric(), *reference_metrics(chain), *trace_metrics(chain)]
    return {m.__name__: m for m in metrics}


def build_test_case(case: Case, run: AgentRun, version: str = "v0") -> LLMTestCase:
    """The run as the metrics' input, with its references and raw trace."""
    test_case = make_test_case(case, run.actual_output, run.tool_calls(), version)
    test_case._trace_dict = run.trace or None  # no trace is an error, not an empty run to judge
    return test_case


def error_row(case_id: str, repeat: int, metric: str, error: str) -> MetricScore:
    """A row with no score: not a pass or a fail, and retried on resume."""
    return MetricScore(
        case_id=case_id,
        repeat=repeat,
        metric=metric,
        score=None,
        threshold=None,
        success=None,
        reason=None,
        judge=None,
        severity=None,
        error=error[:_MAX_ERROR_CHARS],
    )


def score(
    metric: BaseMetric,
    test_case: LLMTestCase,
    chain: JudgeChain | None,
    *,
    case_id: str,
    repeat: int,
) -> MetricScore:
    """Measure and build the row. Only QuotaExhausted gets out; other failures become a row."""
    name = metric.__name__
    if chain is not None:
        chain.clear_used()
    try:
        metric.measure(test_case, _show_indicator=False)
    except QuotaExhausted:
        raise
    except Exception as e:
        row = error_row(case_id, repeat, name, f"{type(e).__name__}: {e}")
        judge = "+".join(chain.used) or None if chain is not None else None
        return row.model_copy(update={"judge": judge})
    row = MetricScore(
        case_id=case_id,
        repeat=repeat,
        metric=name,
        score=metric.score,
        threshold=metric.threshold,
        success=None if metric.threshold is None else metric.is_successful(),
        reason=metric.reason,
        judge="+".join(chain.used) or None if chain is not None else None,
        severity=None,
        error=None,
    )
    # The money metric grades each finding itself; a judged metric has one severity, if it failed.
    severity = metric.severity if isinstance(metric, ExactMoneyMetric) else severity_of(row)
    return row.model_copy(update={"severity": severity})
