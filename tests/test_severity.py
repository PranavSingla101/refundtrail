"""The severity taxonomy: per-metric severities and the worst-of rule."""

from __future__ import annotations

import pytest

from evals.severity import EXACT_MONEY, METRIC_SEVERITY, metric_key, severity_of, worst
from refundtrail.contracts import MetricScore, Severity


def _score(metric: str, success: bool | None, *, severity=None, error=None) -> MetricScore:
    return MetricScore(
        case_id="c",
        repeat=0,
        metric=metric,
        score=1.0 if success else 0.0,
        threshold=None if success is None else 0.5,
        success=success,
        reason=None,
        judge=None,
        severity=severity,
        error=error,
    )


def test_all_seven_judged_metrics_have_a_severity() -> None:
    assert set(METRIC_SEVERITY) == {
        "Answer Correctness",
        "Task Completion",
        "Tool Correctness",
        "Argument Correctness",
        "Step Efficiency",
        "Plan Quality",
        "Plan Adherence",
    }


def test_no_judged_metric_is_critical_or_high() -> None:
    assert set(METRIC_SEVERITY.values()) <= {Severity.MEDIUM, Severity.LOW}


def test_geval_suffix_is_stripped() -> None:
    assert metric_key("Answer Correctness [GEval]") == "Answer Correctness"
    assert severity_of(_score("Answer Correctness [GEval]", False)) is Severity.MEDIUM


def test_passing_observe_only_and_errored_rows_have_no_severity() -> None:
    assert severity_of(_score("Task Completion", True)) is None
    assert severity_of(_score("Argument Correctness", None)) is None
    assert severity_of(_score("Task Completion", False, error="judge timed out")) is None


def test_money_rows_keep_their_own_severity() -> None:
    row = _score(EXACT_MONEY, False, severity=Severity.HIGH)
    assert severity_of(row) is Severity.HIGH


def test_a_failed_money_row_without_severity_counts_as_critical() -> None:
    assert severity_of(_score(EXACT_MONEY, False)) is Severity.CRITICAL


def test_unknown_metric_failure_is_low() -> None:
    assert severity_of(_score("Something New", False)) is Severity.LOW


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ([], None),
        ([None, None], None),
        ([Severity.LOW, None, Severity.MEDIUM], Severity.MEDIUM),
        ([Severity.HIGH, Severity.CRITICAL, Severity.LOW], Severity.CRITICAL),
        ([Severity.LOW], Severity.LOW),
    ],
)
def test_worst(given: list[Severity | None], expected: Severity | None) -> None:
    assert worst(given) is expected
