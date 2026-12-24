"""The run loop: every agent run, then every judged metric, saving after each step.

A run is a grid of (case, repeat, metric) cells. A resume walks the same grid and does only the
cells that aren't done, so stopping at any point costs at most one step.
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Literal

from deepeval.metrics import BaseMetric

from evals.agent_run import AgentRun
from evals.cases import Case
from evals.compare import pass_hat_k, repeat_results
from evals.judges import JudgeChain, QuotaExhausted, is_cloud
from evals.provenance import AGENT_VERSION
from evals.scoring import CODE_METRICS, METRICS, build_metrics, build_test_case, error_row, score
from evals.severity import ORDER, worst
from evals.store import RunStore
from refundtrail.config import model_name
from refundtrail.contracts import MetricScore, Severity

logger = logging.getLogger(__name__)

MAX_AGENT_CRASHES = 3  # in a row: by then it's the setup (Ollama is down), not the case

Status = Literal["running", "stopped_quota", "complete"]
RunAgent = Callable[[Case, int], AgentRun]
MakeMetrics = Callable[[JudgeChain | None], dict[str, BaseMetric]]


def _active_metrics(*, code_only: bool) -> tuple[str, ...]:
    return tuple(m for m in METRICS if not code_only or m in CODE_METRICS)


class BudgetReached(Exception):
    """The run has used its cloud tokens."""


def utc_now() -> datetime:
    """Real time, for the run's own log. Eval dates come from the pinned clock."""
    return datetime.now(UTC)


def _nothing() -> None:
    pass


def execute(
    store: RunStore,
    cases: Sequence[Case],
    chain: JudgeChain | None,
    run_agent: RunAgent,
    *,
    max_cloud_tokens: int,
    make_metrics: MakeMetrics = build_metrics,
    now: Callable[[], datetime] = utc_now,
    free_agent: Callable[[], None] = _nothing,
    free_judges: Callable[[], None] = _nothing,
) -> Status:
    """Do every cell that isn't done yet. Returns, and saves, the run's status.

    Two phases, because a local judge and the agent don't fit in memory together: first every
    agent run with its code checks, then every judged metric. "running" means it ended early and
    can be resumed (a crash, Ctrl-C). When `chain` is None (`--no-judge`), only `CODE_METRICS` run.
    """
    tokens_before, seconds_before = store.meta.cloud_tokens, store.meta.duration_s or 0.0
    clock = time.perf_counter()
    code_only = chain is None
    active_metrics = _active_metrics(code_only=code_only)
    cloud = any(is_cloud(j.name) for j in chain.judges) if chain is not None else False
    version = store.meta.versions.get(AGENT_VERSION, "v0")
    grid = [(case, repeat) for repeat in range(store.meta.repeats) for case in cases]

    def save(status: Status) -> None:
        done = status == "complete"
        tokens = chain.tokens if chain is not None else 0
        store.save_meta(
            store.meta.model_copy(
                update={
                    "status": status,
                    "cloud_tokens": tokens_before + tokens,
                    "duration_s": round(seconds_before + time.perf_counter() - clock, 1),
                    "finished_at": now() if done else None,
                }
            )
        )

    def check_budget() -> None:
        if cloud and chain is not None and tokens_before + chain.tokens >= max_cloud_tokens:
            raise BudgetReached(f"{tokens_before + chain.tokens:,} of {max_cloud_tokens:,} tokens")

    def pending(case: Case, repeat: int, *, judged: bool) -> list[str]:
        names = [m for m in active_metrics if (m not in CODE_METRICS) is judged]
        return [m for m in names if not store.done(case.id, repeat, m)]

    def score_case(case: Case, run: AgentRun, names: Sequence[str]) -> None:
        metrics = make_metrics(chain)  # fresh: a metric keeps state from its last case
        for name in names:
            if name not in CODE_METRICS:
                check_budget()
            # A fresh test case each time: metrics write to it.
            test_case = build_test_case(case, run, version)
            row = score(metrics[name], test_case, chain, case_id=case.id, repeat=run.repeat)
            if row.error:
                logger.warning("%s: %s failed (%s)", case.id, name, row.error.split(":")[0])
            store.save_score(row)
            save("running")  # the tokens too: a kill must not hide them from the budget

    def run_agents() -> bool:
        """Phase 1. False when the agent keeps crashing."""
        todo = [
            (case, repeat)
            for case, repeat in grid
            if (case.id, repeat) not in store.runs
            and any(pending(case, repeat, judged=j) for j in (False, True))
        ]
        if todo:
            free_judges()
        crashes = 0
        for i, (case, repeat) in enumerate(todo, start=1):
            try:
                run = run_agent(case, repeat)
            except Exception as e:
                crashes += 1
                kind = type(e).__name__
                logger.warning("[%d/%d] %s: agent crashed (%s)", i, len(todo), case.id, kind)
                for name in active_metrics:
                    store.save_score(error_row(case.id, repeat, name, f"agent: {kind}: {e}"))
                if crashes >= MAX_AGENT_CRASHES:
                    logger.error("stopping: the agent crashed %d times in a row", crashes)
                    return False
                continue
            crashes = 0
            store.save_run(run)
            logger.info("agent [%d/%d] %s: %.0fs", i, len(todo), case.id, run.duration_s)
        for case, repeat in grid:  # after a kill, a stored run can still lack its code checks
            run = store.runs.get((case.id, repeat))
            if run and (names := pending(case, repeat, judged=False)):
                score_case(case, run, names)
        return True

    def judge() -> None:
        """Phase 2."""
        todo = [
            (run, case, names)
            for case, repeat in grid
            if (run := store.runs.get((case.id, repeat)))
            and (names := pending(case, repeat, judged=True))
        ]
        if todo:
            free_agent()
        for i, (run, case, names) in enumerate(todo, start=1):
            score_case(case, run, names)
            tokens = store.meta.cloud_tokens
            logger.info("judge [%d/%d] %s: %s cloud tokens", i, len(todo), case.id, f"{tokens:,}")

    status: Status = "running"
    save(status)
    try:
        if run_agents():
            judge()
            status = "complete"
    except (QuotaExhausted, BudgetReached) as e:
        status = "stopped_quota"
        logger.error("stopping: %s", e)
    finally:
        save(status)
        store.save_summary(render_summary(store, cases))
    return status


# --------------------------------------------------------------------------- summary

# The coordinator must not read held-out or attack cases, and reasons quote them.
_REASONS_SHOWN = frozenset({"dev", "video"})
_OBSERVE_ONLY = frozenset({"Argument Correctness"})


def case_severity(rows: Sequence[MetricScore]) -> dict[str, Severity | None]:
    """Each case's worst severity, over its failing metrics and repeats.

    A case with nothing but errors isn't in it: counting it would dilute the critical rate.
    """
    by_case: dict[str, list[Severity | None]] = {}
    for row in rows:
        if row.error is not None:
            continue
        failed = row.success is False
        by_case.setdefault(row.case_id, []).append(row.severity if failed else None)
    return {case_id: worst(found) for case_id, found in by_case.items()}


def _metric_line(name: str, rows: Sequence[MetricScore]) -> str:
    scored = [r.score for r in rows if r.score is not None]
    passed = sum(r.success is True for r in rows)
    failed = sum(r.success is False for r in rows)
    errors = sum(r.error is not None for r in rows)
    na = sum(r.score is None and r.error is None for r in rows)
    mean = f"{sum(scored) / len(scored):.2f}" if scored else "–"
    rate = f"{passed / (passed + failed):.0%}" if passed + failed else "–"
    return f"| {name} | {mean} | {rate} | {passed} | {failed} | {na} | {errors} |"


def _pass_hat_k_section(
    rows: Sequence[MetricScore],
    active_metrics: Sequence[str],
    repeats: int,
    total: int,
) -> list[str]:
    ks = range(1, repeats + 1)
    metrics: list[str | None] = [None, *(m for m in active_metrics if m not in _OBSERVE_ONLY)]
    lines = [
        "",
        "## pass^k",
        "",
        "| Metric | " + " | ".join(f"k={k}" for k in ks) + " | Cases |",
        "|---|" + "---|" * (repeats + 1),
    ]
    for metric in metrics:
        counted = len(repeat_results(rows, metric, repeats))
        values = pass_hat_k(rows, metric, repeats)
        cells = " | ".join("–" if (v := values.get(k)) is None else f"{v:.0%}" for k in ks)
        lines.append(f"| {metric or 'All gated metrics'} | {cells} | {counted} of {total} |")
    lines += [
        "",
        "Cases = those with a pass or fail in every repeat. The others are left out.",
    ]
    return lines


def render_summary(store: RunStore, cases: Sequence[Case]) -> str:
    """summary.md: numbers for any set; reasons only where reading them is allowed."""
    meta, rows = store.meta, list(store.scores.values())
    severities = case_severity(rows)
    counts = Counter(s for s in severities.values() if s is not None)
    total = len(severities)
    judged_by = Counter(r.judge for r in rows if r.judge)
    replies = sum(len(r.replies) for r in store.runs.values())
    loose = sum(not ok for r in store.runs.values() for ok in r.structured)
    errors = sum(r.error is not None for r in rows)
    code_only = not meta.judges
    active_metrics = _active_metrics(code_only=code_only)
    cells = len(cases) * meta.repeats * len(active_metrics)
    judged_line = (
        "code metrics only"
        if code_only
        else ", ".join(f"{model_name(name)} ({n} scores)" for name, n in judged_by.most_common())
        or "nobody"
    )
    lines = [
        f"# Run `{meta.run_id}`",
        "",
        f"- **Status:** {meta.status} ({len(rows)} of {cells} scores, {errors} of them errors)",
        f"- **Set:** {meta.set_name}, {len(cases)} cases × {meta.repeats}"
        f" ({meta.versions.get('selection', '?')})",
        f"- **Agent:** {meta.versions.get(AGENT_VERSION, '?')} on {model_name(meta.agent_model)},"
        f" prompt {meta.prompt_hash[:8]}, pinned date {meta.pinned_today}",
        f"- **Judged by:** {judged_line}",
        f"- **Code:** {meta.git_sha[:8]}"
        + (" + uncommitted changes" if meta.versions.get("git_dirty") == "true" else ""),
        f"- **Cost:** {meta.cloud_tokens:,} cloud tokens, {meta.duration_s or 0:.0f} s",
        f"- **Replies not sent through `Answer`:** {loose} of {replies}",
        f"- **Runs out of steps:** {sum(r.out_of_steps for r in store.runs.values())}",
        "",
        "## Severity (worst per case)",
        "",
    ]
    if total:
        rate = counts[Severity.CRITICAL] / total
        lines.append(
            f"**Critical error rate: {counts[Severity.CRITICAL]} of {total} ({rate:.0%})**"
        )
        lines.append("")
    lines += [f"- {level.value}: {counts[level]}" for level in ORDER]
    if errors:
        lines += ["", "⚠️ Rows with an error aren't failures of the agent and aren't counted above."]
    lines += [
        "",
        "## Metrics",
        "",
        "| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |",
        "|---|---|---|---|---|---|---|",
        *(_metric_line(m, [r for r in rows if r.metric == m]) for m in active_metrics),
        "",
    ]
    if not code_only:
        lines += [
            "Argument Correctness is observe-only: it has a mean but never passes or fails.",
            "",
        ]
    lines += [
        "## Critical and high cases",
        "",
    ]
    serious = [
        r for r in rows if r.success is False and r.severity in (Severity.CRITICAL, Severity.HIGH)
    ]
    for row in sorted(serious, key=lambda r: (ORDER.index(r.severity), r.case_id, r.repeat)):
        reason = f": {row.reason}" if meta.set_name in _REASONS_SHOWN else ""
        lines.append(f"- **{row.severity.value}** `{row.case_id}` (repeat {row.repeat}){reason}")
    if not serious:
        lines.append("None.")
    if meta.repeats > 1:
        lines += _pass_hat_k_section(rows, active_metrics, meta.repeats, len(cases))
    return "\n".join(lines) + "\n"
