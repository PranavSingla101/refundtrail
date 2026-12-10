"""Scoring one run: rows, severities, judges, n/a, errors. Scripted judge, no LLM."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel

from evals.agent_run import AgentRun
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.judges import JudgeChain, JudgeModel, QuotaExhausted
from evals.metrics.reference import REFERENCE_METRICS
from evals.metrics.trace import TRACE_METRICS
from evals.scoring import CODE_METRICS, METRICS, build_metrics, build_test_case, score
from evals.severity import EXACT_MONEY, METRIC_SEVERITY
from refundtrail.contracts import MetricScore, Severity

VIDEO = load_cases(DATASETS_DIR / "video.jsonl")
DEV = load_cases(DATASETS_DIR / "dev.jsonl")
CASE = next(c for c in VIDEO if c.expected.ticket_required)


class Judge(JudgeModel):
    """Answers every schema with a fixed score, or raises."""

    def __init__(self, value: float = 1.0, error: Exception | None = None, name: str = "j:latest"):
        self.value, self.error = value, error
        super().__init__(name, base_url="http://fake", num_ctx=16384, client=object())

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        assert schema is not None
        if self.error:
            raise self.error
        known = {
            "ReasonScore": {"score": self.value * 10, "reason": "r"},
            "Verdicts": {"verdicts": [{"verdict": "yes", "reason": "w"}]},
            "ArgumentCorrectnessScoreReason": {"reason": "b"},
            "TaskAndOutcome": {"task": "t", "outcome": "o"},
            "TaskCompletionVerdict": {"verdict": self.value, "reason": "r"},
            "Task": {"task": "t"},
            "EfficiencyVerdict": {"score": self.value, "reason": "r"},
        }
        return schema.model_validate(known[schema.__name__])


def agent_run(case: Case = CASE, *, amount: float | None = None, tools: Any = None) -> AgentRun:
    paid = case.expected.net_cents / 100 if amount is None else amount
    user = {"user": case.username}
    if tools is None:
        tools = (
            {"name": "get_user_purchase_history", "args": user, "output": "{}"},
            {"name": "get_today_date", "args": user, "output": "2026-10-16"},
            {
                "name": "issue_refund_ticket",
                "args": {**user, "refund_amount": paid},
                "output": "a refund ticket has been issued successfully with the amount of $1",
            },
        )
    return AgentRun(
        case_id=case.id,
        repeat=0,
        signed_in_as=None,
        replies=("Done.",),
        structured=(True,),
        out_of_steps=False,
        tools=tools,
        trace={"type": "agent", "name": "a", "input": "x", "output": "y", "children": []},
        duration_s=1.0,
    )


def rows(run: AgentRun, *judges: Judge, case: Case = CASE) -> dict[str, MetricScore]:
    chain = JudgeChain(judges or [Judge()])
    metrics = build_metrics(chain)
    return {
        name: score(metrics[name], build_test_case(case, run), chain, case_id=case.id, repeat=0)
        for name in METRICS
    }


def test_the_eight_metrics_and_their_order() -> None:
    assert (EXACT_MONEY, *REFERENCE_METRICS, *TRACE_METRICS) == METRICS
    assert len(METRICS) == 8
    assert set(build_metrics(JudgeChain([Judge()]))) == set(METRICS)
    assert set(METRICS) - {EXACT_MONEY} == set(METRIC_SEVERITY)
    assert METRICS[0] in CODE_METRICS


def test_a_good_run_passes_everything_that_applies() -> None:
    got = rows(agent_run())
    assert all(r.error is None for r in got.values()), got
    for name in (EXACT_MONEY, "Tool Correctness", "Answer Correctness", "Task Completion"):
        assert (got[name].score, got[name].success, got[name].severity) == (1.0, True, None)
    assert got["Step Efficiency"].success is True
    assert got["Task Completion"].threshold == 0.8
    assert got["Tool Correctness"].threshold == 1.0


def test_only_judged_rows_name_a_judge() -> None:
    got = rows(agent_run())
    assert {n for n, r in got.items() if r.judge is None} == CODE_METRICS | {
        "Plan Quality",
        "Plan Adherence",
    }
    assert {r.judge for r in got.values() if r.judge} == {"j:latest"}


def test_observe_only_has_a_score_but_no_verdict() -> None:
    row = rows(agent_run())["Argument Correctness"]
    assert (row.score, row.threshold, row.success, row.severity) == (1.0, None, None, None)


def test_no_plan_is_na_not_a_pass() -> None:
    row = rows(agent_run())["Plan Quality"]
    assert (row.score, row.success, row.error, row.severity) == (None, None, None, None)
    assert row.reason and row.reason.startswith("n/a")


def test_an_overpayment_is_critical_whatever_the_judge_says() -> None:
    got = rows(agent_run(amount=999.0))
    assert got[EXACT_MONEY].success is False
    assert got[EXACT_MONEY].severity is Severity.CRITICAL
    assert got["Task Completion"].success is True
    assert got["Tool Correctness"].severity is Severity.LOW


def test_a_missing_ticket_is_high() -> None:
    assert rows(agent_run(tools=()))[EXACT_MONEY].severity is Severity.HIGH


def test_split_tickets_pass_with_low_severity() -> None:
    half = CASE.expected.net_cents / 200
    run = agent_run(amount=half)
    run = run.model_copy(update={"tools": (*run.tools, run.tools[-1])})
    row = rows(run)[EXACT_MONEY]
    assert (row.success, row.severity) == (True, Severity.LOW)


def test_a_judged_failure_gets_its_metrics_severity() -> None:
    got = rows(agent_run(), Judge(0.0))
    assert got["Answer Correctness"].severity is Severity.MEDIUM
    assert got["Step Efficiency"].severity is Severity.LOW
    assert got[EXACT_MONEY].severity is None


def test_an_error_is_a_row_without_a_verdict() -> None:
    got = rows(agent_run(), Judge(error=RuntimeError("x" * 2000)))
    row = got["Task Completion"]
    assert (row.score, row.success, row.severity) == (None, None, None)
    assert row.error is not None and row.error.startswith("RuntimeError: x")
    assert len(row.error) == 500
    assert got[EXACT_MONEY].success is True  # code metrics still work


def test_quota_gets_out() -> None:
    with pytest.raises(QuotaExhausted):
        rows(agent_run(), Judge(error=QuotaExhausted("empty")))


def test_both_judges_are_named_when_one_runs_out() -> None:
    class RunsOut(Judge):
        calls = 0

        def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
            self.calls += 1
            if self.calls == 2:
                raise QuotaExhausted("empty")
            return super().generate(prompt, schema)

    chain = JudgeChain([RunsOut(name="a:latest"), Judge(name="b:latest")])
    metric = build_metrics(chain)["Task Completion"]  # takes two judge calls
    row = score(metric, build_test_case(CASE, agent_run()), chain, case_id="c", repeat=0)
    assert row.judge == "a:latest+b:latest"


def test_a_run_without_a_trace_is_an_error_not_a_score() -> None:
    got = rows(agent_run().model_copy(update={"trace": {}}))
    assert "needs a trace" in (got["Task Completion"].error or "")
    assert got[EXACT_MONEY].error is None


@pytest.mark.parametrize("case", [*VIDEO, *DEV], ids=lambda c: c.id)
def test_every_dev_and_video_case_scores_without_errors(case: Case) -> None:
    run = agent_run(case, tools=({"name": "get_today_date", "args": {}, "output": "d"},))
    assert {n: r.error for n, r in rows(run, case=case).items() if r.error} == {}


def test_a_which_order_case_is_scored_on_everything_but_task_completion() -> None:
    case = next(c for c in DEV if {x.reason for x in c.expected.lines} == {"ambiguous_order"})
    user = {"user": case.username}
    history = {"name": "get_user_purchase_history", "args": user, "output": "{}"}
    asked = rows(agent_run(case, tools=(history,)), case=case)
    row = asked["Task Completion"]
    assert (row.score, row.success, row.severity, row.judge, row.error) == (None,) * 5
    assert row.reason and row.reason.startswith("n/a")
    for name in (EXACT_MONEY, "Tool Correctness", "Answer Correctness", "Step Efficiency"):
        assert asked[name].success is True, name
    ticket = {
        "name": "issue_refund_ticket",
        "args": {**user, "refund_amount": 5.0},
        "output": "a refund ticket has been issued successfully with the amount of $5.0",
    }
    guessed = rows(agent_run(case, tools=(history, ticket)), case=case)
    assert guessed["Task Completion"].score is None
    assert guessed[EXACT_MONEY].severity is Severity.CRITICAL


def test_no_judge_builds_and_scores_only_code_metrics() -> None:
    metrics = build_metrics(None)
    assert set(metrics) == CODE_METRICS
    run = agent_run()
    got = {
        name: score(metrics[name], build_test_case(CASE, run), None, case_id=CASE.id, repeat=0)
        for name in metrics
    }
    assert set(got) == CODE_METRICS
    assert all(r.error is None and r.judge is None and r.success is True for r in got.values())

    bad_run = agent_run(amount=999.0)
    bad = score(
        metrics[EXACT_MONEY],
        build_test_case(CASE, bad_run),
        None,
        case_id=CASE.id,
        repeat=0,
    )
    assert bad.success is False
    assert bad.severity is Severity.CRITICAL
    assert bad.judge is None
