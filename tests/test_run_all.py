"""Slim eval runs: `--cases`, `--failed-from`, `--no-judge`, resume, and compare. No LLMs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from evals import compare, provenance, run_all
from evals.agent_run import AgentRun
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.judges import JudgeChain, chain_of
from evals.run_all import CannotRun, failed_cases_from, new_run, open_run, select
from evals.runner import execute, render_summary
from evals.scoring import CODE_METRICS, METRICS, build_metrics, error_row
from evals.store import RunStore
from refundtrail.config import Settings
from refundtrail.contracts import MetricScore, Severity

DEV = load_cases(DATASETS_DIR / "dev.jsonl")
CASES = DEV[:4]
PAID = Settings(eval_budget_usd=1)
LOCAL = "qwen3.6-35b-iq3:latest"
GEMMA = "gemma4-26b-iq4:latest"


def _digest(settings: Settings, model: str) -> str:
    return f"digest of {model}"


class _FakeAgent:
    def __init__(self, crash: tuple[str, ...] = ()) -> None:
        self.crash = set(crash)
        self.ran: list[tuple[str, int]] = []

    def __call__(self, case: Case, repeat: int) -> AgentRun:
        self.ran.append((case.id, repeat))
        if case.id in self.crash:
            raise ConnectionError("down")
        return AgentRun(
            case_id=case.id,
            repeat=repeat,
            signed_in_as=None,
            replies=("Done.",),
            structured=(True,),
            out_of_steps=False,
            tools=(),
            trace={"type": "agent", "children": []},
            duration_s=0.5,
        )


def _row(case_id: str, metric: str, success: bool | None, **kw: Any) -> MetricScore:
    defaults: dict[str, Any] = {
        "case_id": case_id,
        "repeat": 0,
        "metric": metric,
        "score": None if success is None else float(success),
        "threshold": 0.8,
        "success": success,
        "reason": "r",
        "judge": GEMMA,
        "severity": None,
        "error": None,
    }
    return MetricScore(**(defaults | kw))


def _make_fake_run(
    tmp_path: Path,
    *,
    set_name: str = "dev",
    rows: list[MetricScore],
    chain: JudgeChain | None = None,
    selection: str = "all",
    repeats: int = 1,
) -> RunStore:
    store = new_run(
        PAID,
        set_name,
        chain,
        selection=selection,
        repeats=repeats,
        results_dir=tmp_path,
        digest=_digest,
    )
    for r in rows:
        store.save_score(r)
    store.save_meta(store.meta.model_copy(update={"status": "complete"}))
    return store


# ------------------------------------------------------------------ select(cases=...)


def test_select_cases_subset_and_order() -> None:
    picked = select(DEV, f"cases={DEV[5].id},{DEV[1].id},{DEV[5].id}")
    assert [c.id for c in picked] == [DEV[5].id, DEV[1].id]


def test_select_cases_rejects_unknown_or_empty() -> None:
    with pytest.raises(CannotRun, match="missing-1") as exc:
        select(DEV, f"cases={DEV[0].id},missing-1,missing-2")
    assert "missing-2" in str(exc.value)

    for empty in ("cases=", "cases= , "):
        with pytest.raises(CannotRun, match="no case ids"):
            select(DEV, empty)


# ------------------------------------------------------------------ --failed-from


def test_failed_cases_from_picks_failures_and_errors(tmp_path: Path) -> None:
    c0, c1, c2, c3 = (c.id for c in CASES)
    rows = [
        # c0: passing + n/a + observe-only -> not selected
        _row(c0, "Exact Money", True),
        _row(c0, "Plan Quality", None, score=None, threshold=None),
        _row(c0, "Argument Correctness", None, score=0.5, threshold=None),
        # c1: failure -> selected
        _row(c1, "Exact Money", True),
        _row(c1, "Answer Correctness", False, severity=Severity.MEDIUM),
        # c2: error -> selected
        _row(c2, "Exact Money", True),
        error_row(c2, 0, "Task Completion", "RuntimeError: boom"),
        # c3: pass on repeat 0, fail on repeat 1 -> selected
        _row(c3, "Exact Money", True, repeat=0),
        _row(c3, "Exact Money", False, repeat=1, severity=Severity.HIGH),
    ]
    store = _make_fake_run(tmp_path, rows=rows, chain=chain_of(PAID, [GEMMA]), repeats=2)

    got = failed_cases_from(store.meta.run_id, "dev", results_dir=tmp_path)
    assert got == sorted([c1, c2, c3])


def test_failed_cases_from_refuses_wrong_set_missing_or_all_passing(tmp_path: Path) -> None:
    store = _make_fake_run(
        tmp_path,
        rows=[_row(CASES[0].id, "Exact Money", True)],
        chain=chain_of(PAID, [GEMMA]),
    )
    with pytest.raises(CannotRun, match="set 'dev', not 'heldout'"):
        failed_cases_from(store.meta.run_id, "heldout", results_dir=tmp_path)

    with pytest.raises(CannotRun, match="no failing or errored cases"):
        failed_cases_from(store.meta.run_id, "dev", results_dir=tmp_path)

    with pytest.raises(CannotRun, match="no run 'nope'"):
        failed_cases_from("nope", "dev", results_dir=tmp_path)


# ------------------------------------------------------------------ --no-judge & CLI


@pytest.fixture
def cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    called: dict[str, Any] = {}

    def fake_execute(store: RunStore, cases: Any, chain: Any, agent: Any, **kw: Any) -> str:
        called.update(store=store, cases=cases, chain=chain, **kw)
        return "complete"

    monkeypatch.setattr(run_all, "execute", fake_execute)
    monkeypatch.setattr(run_all, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(provenance, "model_digest", _digest)
    monkeypatch.setattr(
        run_all,
        "new_run",
        lambda *a, **kw: new_run(*a, results_dir=tmp_path, digest=_digest, **kw),
    )
    return called


def test_no_judge_never_calls_make_judge_even_with_judge_flag(
    cli: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        run_all, "make_judge", lambda *a, **kw: pytest.fail("make_judge must not be called")
    )
    rc = run_all.main(
        [
            "--set",
            "dev",
            "--cases",
            f"{CASES[0].id},{CASES[1].id}",
            "--judge",
            "local",
            "--no-judge",
        ]
    )
    assert rc == 0
    assert cli["chain"] is None
    assert [c.id for c in cli["cases"]] == [CASES[0].id, CASES[1].id]
    meta = cli["store"].meta
    assert meta.judges == ()
    assert meta.versions[provenance.JUDGES] == ""
    assert meta.versions[provenance.SELECTION] == f"cases={CASES[0].id},{CASES[1].id}"
    assert meta.run_id.endswith("-part")
    # memory swaps are safe no-ops
    cli["free_agent"]()
    cli["free_judges"]()


def test_failed_from_cli_stores_cases_selection(
    cli: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        run_all, "make_judge", lambda *a, **kw: pytest.fail("make_judge must not be called")
    )
    prior = _make_fake_run(
        tmp_path,
        chain=chain_of(PAID, [GEMMA]),
        rows=[
            _row(CASES[0].id, "Exact Money", True),
            _row(CASES[2].id, "Exact Money", False, severity=Severity.HIGH),
            error_row(CASES[1].id, 0, "Answer Correctness", "boom"),
        ],
    )
    rc = run_all.main(["--set", "dev", "--failed-from", prior.meta.run_id, "--no-judge"])
    assert rc == 0
    expected_ids = sorted([CASES[1].id, CASES[2].id])
    assert [c.id for c in cli["cases"]] == expected_ids
    assert cli["store"].meta.versions[provenance.SELECTION] == f"cases={','.join(expected_ids)}"


@pytest.mark.parametrize(
    "argv",
    [
        ["--cases", f"{DEV[0].id},does-not-exist"],
        ["--cases", ""],
        ["--case", DEV[0].id, "--cases", DEV[1].id],
        ["--cases", DEV[0].id, "--failed-from", "some-run"],
    ],
)
def test_bad_subset_flags_exit_2_without_making_run_folder(
    cli: dict[str, Any], tmp_path: Path, argv: list[str]
) -> None:
    assert run_all.main(argv) == 2
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ execute, summary, resume


def test_execute_no_judge_scores_only_code_metrics_and_skips_judge_phase(tmp_path: Path) -> None:
    store = new_run(
        PAID,
        "dev",
        None,
        selection=f"cases={CASES[0].id},{CASES[1].id}",
        results_dir=tmp_path,
        digest=_digest,
    )
    events: list[str] = []
    agent = _FakeAgent()
    status = execute(
        store,
        CASES[:2],
        None,
        agent,
        max_cloud_tokens=0,
        make_metrics=build_metrics,
        free_agent=lambda: events.append("free_agent"),
        free_judges=lambda: events.append("free_judges"),
    )
    assert status == "complete"
    assert "free_agent" not in events
    assert agent.ran == [(CASES[0].id, 0), (CASES[1].id, 0)]
    assert set(store.scores) == {(c.id, 0, m) for c in CASES[:2] for m in CODE_METRICS}
    assert all(r.judge is None for r in store.scores.values())

    summary = (store.path / "summary.md").read_text()
    assert "(4 of 4 scores, 0 of them errors)" in summary
    assert "**Judged by:** code metrics only" in summary
    assert "| Exact Money |" in summary
    assert "| Tool Correctness |" in summary
    assert "Task Completion" not in summary
    assert "Argument Correctness" not in summary


def test_no_judge_crash_writes_only_code_metric_errors_and_resumes(tmp_path: Path) -> None:
    store = new_run(
        PAID,
        "dev",
        None,
        selection=f"cases={CASES[0].id},{CASES[1].id}",
        results_dir=tmp_path,
        digest=_digest,
    )
    status = execute(
        store,
        CASES[:2],
        None,
        _FakeAgent(crash=(CASES[1].id,)),
        max_cloud_tokens=0,
        make_metrics=build_metrics,
    )
    assert status == "complete"
    crashed_metrics = {r.metric for r in store.scores.values() if r.error}
    assert crashed_metrics == CODE_METRICS

    reopened, cases, chain, _ = open_run(
        PAID, store.meta.run_id, results_dir=tmp_path, digest=_digest
    )
    assert chain is None
    assert [c.id for c in cases] == [CASES[1].id, CASES[0].id][::-1]
    retry = _FakeAgent()
    assert execute(
        reopened, cases, chain, retry, max_cloud_tokens=0, make_metrics=build_metrics
    ) == ("complete")
    assert retry.ran == [(CASES[1].id, 0)]
    assert not any(r.error for r in reopened.scores.values())


def test_render_summary_empty_no_judge_run(tmp_path: Path) -> None:
    store = new_run(PAID, "dev", None, selection="all", results_dir=tmp_path, digest=_digest)
    assert store.meta.run_id.endswith("-part")
    text = render_summary(store, CASES[:2])
    assert "(0 of 4 scores, 0 of them errors)" in text
    assert "**Judged by:** code metrics only" in text


# ------------------------------------------------------------------ compare compatibility


def test_compare_works_between_full_run_and_no_judge_subset_run(tmp_path: Path) -> None:
    full_rows = [
        _row(c.id, m, True if m != "Exact Money" else c.id != CASES[1].id)
        for c in CASES
        for m in METRICS
    ]
    full = _make_fake_run(tmp_path, rows=full_rows, chain=chain_of(PAID, [GEMMA]), selection="all")

    subset_rows = [
        _row(CASES[0].id, "Exact Money", True, judge=None),
        _row(CASES[0].id, "Tool Correctness", True, judge=None),
        _row(CASES[1].id, "Exact Money", True, judge=None),
        _row(CASES[1].id, "Tool Correctness", False, judge=None, severity=Severity.LOW),
    ]
    subset = _make_fake_run(
        tmp_path,
        rows=subset_rows,
        chain=None,
        selection=f"cases={CASES[0].id},{CASES[1].id}",
    )

    out = tmp_path / "compare.md"
    assert (
        compare.main(
            [
                full.meta.run_id,
                subset.meta.run_id,
                "--results-dir",
                str(tmp_path),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    report = out.read_text()
    assert "2 cases in both runs" in report
    assert "Cases selected differs" in report
    assert "Judge differs" in report
    assert "Task Completion is only in A" in report
    assert f"`{CASES[1].id}` Exact Money" in report
    assert f"`{CASES[1].id}` Tool Correctness" in report
