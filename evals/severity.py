"""Severity taxonomy: how bad a failing case is (see docs/severity.md).

The exact-money metric sets its own severity per finding. Every judged metric has one
fixed severity for a failure, below. A case's severity is the worst over its failures,
and the critical error rate (T-033) is the share of cases whose worst is critical.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from refundtrail.contracts import MetricScore, Severity

# Worst first: the order used by `worst()`.
ORDER: tuple[Severity, ...] = (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW)

EXACT_MONEY = "Exact Money"

# The severity of a *failure* of each judged metric. Money mistakes come from the code
# check, never from a judge, so no judged metric is critical or high.
METRIC_SEVERITY: Mapping[str, Severity] = {
    "Answer Correctness": Severity.MEDIUM,  # GEval: wrong or misleading explanation
    "Task Completion": Severity.MEDIUM,  # the customer's request wasn't handled
    "Tool Correctness": Severity.LOW,
    "Argument Correctness": Severity.LOW,
    "Step Efficiency": Severity.LOW,
    "Plan Quality": Severity.LOW,
    "Plan Adherence": Severity.LOW,
}


def metric_key(name: str) -> str:
    """DeepEval names GEval metrics "<name> [GEval]"; strip that suffix."""
    return name.removesuffix(" [GEval]").strip()


def severity_of(score: MetricScore) -> Severity | None:
    """The severity of one score row, or None when it didn't fail.

    A metric with no threshold (observe only) never fails. A row with an error is not a
    failure of the agent, so it has no severity either (T-032 reports errors separately).
    """
    if score.error is not None or score.success is not False:
        return None
    if metric_key(score.metric) == EXACT_MONEY:
        return score.severity or Severity.CRITICAL  # a failed money check without one is a bug
    return METRIC_SEVERITY.get(metric_key(score.metric), Severity.LOW)


def worst(severities: Iterable[Severity | None]) -> Severity | None:
    """The most severe of the given severities, ignoring None."""
    present = {s for s in severities if s is not None}
    return next((s for s in ORDER if s in present), None)
