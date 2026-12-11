"""The run loop, resume, budget, provenance, summary and CLI. Fake agent, judges and metrics."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from evals import provenance, rescore, run_all, runner
from evals.agent_run import AgentRun
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.judges import CloudNotAllowed, JudgeChain, JudgeModel, QuotaExhausted, chain_of
from evals.metrics.money import ExactMoneyMetric
from evals.run_all import CannotRun, new_run, open_run, select
from evals.runner import case_severity, execute, render_summary
from evals.scoring import CODE_METRICS, METRICS, error_row
from evals.store import RunStore
from refundtrail.config import Settings
from refundtrail.contracts import MetricScore, Severity

DEV = load_cases(DATASETS_DIR / "dev.jsonl")
CASES = DEV[:3]
CLOUD, LOCAL = "gpt-oss:120b-cloud", "qwen3.6-35b-iq3:latest"
GEMMA = "gemma4-26b-iq4:latest"
PAID = Settings(eval_budget_usd=1)  # most of these runs use a cloud judge, to count its tokens
BIG = 10**9


class Agent:
    """Counts its runs; can crash on chosen cases."""

    def __init__(self, crash: tuple[str, ...] = ()) -> None:
        self.crash, self.ran = set(crash), []

    def __call__(self, case: Case, repeat: int) -> AgentRun:
        self.ran.append((case.id, repeat))
        if case.id in self.crash:
            raise ConnectionError("down")
        return AgentRun(
            case_id=case.id,
            repeat=repeat,
            signed_in_as=None,
            replies=("SECRET REPLY",),
            structured=(False,),
            out_of_steps=False,
            tools=(),
            trace={"type": "agent", "children": []},
            duration_s=1.0,
        )


class Metric:
    """Stands in for a judged metric: each call costs 10 tokens and can raise."""

    threshold, reason = 0.8, "SECRET REASON"

    def __init__(self, name: str, chain: JudgeChain, plan: Any) -> None:
        self.__name__, self.chain, self.plan = name, chain, plan
        self.score: float | None = None

    def measure(self, test_case: Any, **_: Any) -> None:
        if self.__name__ in CODE_METRICS:
            self.score = 1.0
            return
        action = next(self.plan, 1.0)
        if callable(action):
            action = action()
        if isinstance(action, Exception):
            raise action
        self.chain.judges[0].tokens += 10
        self.chain.used.append(self.chain.judges[0].name)
        self.score = action

    def is_successful(self) -> bool:
        return (self.score or 0) >= self.threshold


def metrics(*actions: Any) -> Any:
    plan = iter(actions)

    def make(chain: JudgeChain) -> dict[str, Any]:
        fakes: dict[str, Any] = {m: Metric(m, chain, plan) for m in METRICS}
        return fakes | {"Exact Money": ExactMoneyMetric()}

    return make


def chain(*names: str) -> JudgeChain:
    return chain_of(PAID, names or (CLOUD,))


def digest(settings: Settings, model: str) -> str:
    return f"digest of {model}"


def start(tmp_path: Path, **kw: Any) -> RunStore:
    defaults: dict[str, Any] = {"selection": "limit=3", "results_dir": tmp_path, "digest": digest}
    judges = kw.pop("judges", None) or chain()
    return new_run(PAID, kw.pop("set_name", "dev"), judges, **(defaults | kw))


def go(store: RunStore, agent: Any = None, make: Any = None, limit: int = BIG, **kw: Any) -> Any:
    return execute(
        store,
        kw.pop("cases", CASES),
        kw.pop("chain", None) or chain(),
        agent or Agent(),
        max_cloud_tokens=limit,
        make_metrics=make or metrics(),
        **kw,
    )


JUDGED = len(METRICS) - len(CODE_METRICS)  # judge-calling metrics per case

# ------------------------------------------------------------------ the loop


def test_a_full_run(tmp_path: Path) -> None:
    store, agent = start(tmp_path), Agent()
    assert go(store, agent) == "complete"
    assert agent.ran == [(c.id, 0) for c in CASES]  # once per case, not per metric
    again = RunStore.load(tmp_path, store.meta.run_id)
    assert set(again.scores) == {(c.id, 0, m) for c in CASES for m in METRICS}
    assert again.meta.status == "complete"
    assert again.meta.cloud_tokens == 3 * JUDGED * 10
    assert again.meta.finished_at is not None
    assert again.meta.duration_s is not None
    assert (store.path / "summary.md").is_file()


def test_repeats(tmp_path: Path) -> None:
    store, agent = start(tmp_path, repeats=2), Agent()
    go(store, agent)
    assert agent.ran == [(c.id, r) for r in (0, 1) for c in CASES]
    assert len(store.scores) == 2 * 3 * len(METRICS)


def test_a_metric_error_does_not_stop_the_run(tmp_path: Path) -> None:
    store = start(tmp_path)
    assert go(store, make=metrics(ValueError("bad"))) == "complete"
    errors = [r for r in store.scores.values() if r.error]
    assert [(r.case_id, r.error) for r in errors] == [(CASES[0].id, "ValueError: bad")]


# ------------------------------------------------------------------ quota, budget, resume


def test_quota_stops_and_resume_does_only_the_rest(tmp_path: Path) -> None:
    store, first = start(tmp_path), Agent()
    plan = [1.0] * (JUDGED + 2) + [QuotaExhausted("empty")]
    assert go(store, first, metrics(*plan)) == "stopped_quota"
    assert first.ran == [(c.id, 0) for c in CASES]  # the agent phase comes first
    saved = dict(RunStore.load(tmp_path, store.meta.run_id).scores)
    tokens = store.meta.cloud_tokens
    assert tokens == (JUDGED + 2) * 10
    assert store.meta.finished_at is None
    for c in CASES:  # every code check comes before the first judge call
        assert (c.id, 0, "Exact Money") in saved

    again, cases, chain_, _ = open_run(PAID, store.meta.run_id, results_dir=tmp_path, digest=digest)
    second = Agent()
    assert go(again, second, cases=cases, chain=chain_) == "complete"
    assert second.ran == []  # judged from the stored runs
    assert {k: again.scores[k] for k in saved} == saved
    assert len(again.scores) == 3 * len(METRICS)
    assert again.meta.cloud_tokens == 3 * JUDGED * 10  # both sittings, nothing twice
    assert again.meta.started_at == store.meta.started_at


def test_the_budget_stops_before_the_next_judged_metric(tmp_path: Path) -> None:
    store = start(tmp_path)
    assert go(store, limit=25) == "stopped_quota"
    assert store.meta.cloud_tokens == 30  # reached during the third call; no fourth
    judged = [k for k in store.scores if k[2] not in CODE_METRICS]
    assert len(judged) == 3


def test_the_budget_counts_earlier_sittings(tmp_path: Path) -> None:
    store = start(tmp_path)
    go(store, limit=25)
    rows = len(store.scores)
    assert go(store, limit=25) == "stopped_quota"
    assert (store.meta.cloud_tokens, len(store.scores)) == (30, rows)


def test_tokens_are_on_disk_after_every_score(tmp_path: Path) -> None:
    # A killed process never reaches the end of the case, and the budget must still count it.
    store, seen = start(tmp_path), []

    def look() -> float:
        seen.append(RunStore.load(tmp_path, store.meta.run_id).meta.cloud_tokens)
        return 1.0

    go(store, make=metrics(look, look, look))
    assert seen == [0, 10, 20]


def test_a_zero_budget_still_does_the_code_checks(tmp_path: Path) -> None:
    store = start(tmp_path)
    assert go(store, limit=0) == "stopped_quota"
    assert {k[2] for k in store.scores} == CODE_METRICS
    assert store.meta.cloud_tokens == 0


def test_the_budget_does_not_apply_to_a_local_judge(tmp_path: Path) -> None:
    store = start(tmp_path)
    assert go(store, limit=0, chain=chain(LOCAL)) == "complete"


def test_a_kill_between_the_run_and_its_code_checks_is_recovered(tmp_path: Path) -> None:
    store, agent = start(tmp_path), Agent()
    for case in CASES:
        store.save_run(Agent()(case, 0))
    assert go(store, agent) == "complete"
    assert agent.ran == []
    assert len(store.scores) == 3 * len(METRICS)


def test_ctrl_c_leaves_a_resumable_run(tmp_path: Path) -> None:
    store = start(tmp_path)

    class Stop(Agent):
        def __call__(self, case: Case, repeat: int) -> AgentRun:
            if case is CASES[1]:
                raise KeyboardInterrupt
            return super().__call__(case, repeat)

    with pytest.raises(KeyboardInterrupt):
        go(store, Stop())
    again = RunStore.load(tmp_path, store.meta.run_id)
    assert (again.meta.status, again.meta.cloud_tokens) == ("running", 0)
    assert list(again.runs) == [(CASES[0].id, 0)]
    assert (store.path / "summary.md").is_file()


# ------------------------------------------------------------------ one model at a time


class Log:
    """The order of agent runs, judge calls and unloads."""

    def __init__(self) -> None:
        self.events: list[str] = []

    def agent(self, case: Case, repeat: int) -> AgentRun:
        self.events.append("agent")
        return Agent()(case, repeat)

    def judge(self) -> float:
        self.events.append("judge")
        return 1.0

    def run(self, store: RunStore, **kw: Any) -> str:
        return go(
            store,
            self.agent,
            metrics(*[self.judge] * 99),
            free_agent=lambda: self.events.append("free agent"),
            free_judges=lambda: self.events.append("free judges"),
            **kw,
        )


def test_every_agent_run_comes_before_the_first_judge_call(tmp_path: Path) -> None:
    log = Log()
    log.run(start(tmp_path))
    assert log.events == [
        "free judges",
        *["agent"] * 3,
        "free agent",
        *["judge"] * 3 * JUDGED,
    ]


def test_nothing_is_unloaded_when_there_is_nothing_to_do(tmp_path: Path) -> None:
    store = start(tmp_path)
    go(store)
    log = Log()
    assert log.run(store) == "complete"
    assert log.events == []


def test_a_fully_scored_case_is_not_run_again_for_a_missing_trace(tmp_path: Path) -> None:
    store, agent = start(tmp_path), Agent()
    go(store)
    store.runs.clear()
    assert go(store, agent) == "complete"
    assert agent.ran == []


def test_resuming_the_judge_phase_does_not_unload_the_judge(tmp_path: Path) -> None:
    store = start(tmp_path)
    go(store, limit=25)
    log = Log()
    log.run(store)
    assert log.events[0] == "free agent"
    assert set(log.events[1:]) == {"judge"}


def test_too_many_crashes_never_load_the_judge(tmp_path: Path) -> None:
    log = Log()

    def crash(case: Case, repeat: int) -> AgentRun:
        raise ConnectionError

    log.agent = crash  # type: ignore[method-assign]
    assert log.run(start(tmp_path)) == "running"
    assert log.events == ["free judges"]


@pytest.mark.parametrize(
    ("judges", "agent_frees", "judge_frees"),
    [
        ((GEMMA,), [LOCAL], [GEMMA]),
        ((CLOUD,), [], []),  # the agent can stay loaded
        ((LOCAL,), [], []),  # the same model: nothing to swap
        ((CLOUD, GEMMA), [LOCAL], [GEMMA]),
    ],
)
def test_which_models_are_freed(
    judges: tuple[str, ...], agent_frees: list[str], judge_frees: list[str]
) -> None:
    freed: list[str] = []
    swaps = run_all.memory_swaps(PAID, chain(*judges), free=lambda s, m: freed.append(m))
    swaps["free_agent"]()
    assert freed == agent_frees
    freed.clear()
    swaps["free_judges"]()
    assert freed == judge_frees


# ------------------------------------------------------------------ agent crashes


def test_a_crash_is_an_error_row_and_is_retried(tmp_path: Path) -> None:
    store = start(tmp_path)
    assert go(store, Agent(crash=(CASES[1].id,))) == "complete"
    crashed = [store.scores[(CASES[1].id, 0, m)] for m in METRICS]
    assert all(r.error == "agent: ConnectionError: down" for r in crashed)
    assert (CASES[1].id, 0) not in store.runs

    retry = Agent()
    assert go(store, retry) == "complete"
    assert retry.ran == [(CASES[1].id, 0)]
    assert not any(r.error for r in store.scores.values())


def test_three_crashes_in_a_row_stop_the_run(tmp_path: Path) -> None:
    cases = DEV[:5]
    store, agent = start(tmp_path, selection="limit=5"), Agent(crash=tuple(c.id for c in cases))
    assert go(store, agent, cases=cases) == "running"
    assert len(agent.ran) == 3
    assert store.meta.status == "running"


def test_crashes_apart_do_not_stop_it(tmp_path: Path) -> None:
    cases = DEV[:6]
    agent = Agent(crash=tuple(c.id for c in (cases[0], cases[1], cases[3], cases[4])))
    assert go(start(tmp_path, selection="limit=6"), agent, cases=cases) == "complete"


# ------------------------------------------------------------------ provenance


def test_meta_records_the_setup(tmp_path: Path) -> None:
    meta = start(tmp_path).meta
    assert meta.run_id.startswith("dev-v0-") and meta.run_id.endswith("-part")
    assert (meta.agent_model, meta.seed) == (LOCAL, 7)
    assert meta.agent_model_digest == f"digest of {LOCAL}"
    assert meta.versions["judge_digests"] == ""  # a cloud judge's weights can't be seen
    assert meta.pinned_today == date(2026, 10, 16)
    assert len(meta.git_sha) == 40 and len(meta.prompt_hash) == 64
    assert [j.model for j in meta.judges] == [CLOUD]
    assert "signed in as {username}" in meta.versions["signed_in_line"]
    assert {"python", "deepeval", "langchain", "ollama", "agent_version"} <= set(meta.versions)
    assert start(tmp_path, selection="all").meta.run_id.endswith("-part") is False


def reopen(tmp_path: Path, store: RunStore, settings: Settings | None = None, d: Any = digest):
    return open_run(settings or PAID, store.meta.run_id, results_dir=tmp_path, digest=d)


def test_resume_restores_cases_and_judges(tmp_path: Path) -> None:
    store = start(tmp_path, selection=f"case={CASES[1].id}")
    _, cases, judges, _ = reopen(
        tmp_path, store, Settings(eval_budget_usd=1, judge_model="another:cloud")
    )
    assert [c.id for c in cases] == [CASES[1].id]
    assert [j.name for j in judges.judges] == [CLOUD]  # the run's own, not today's setting


@pytest.mark.parametrize(
    ("settings", "named"),
    [
        (PAID.model_copy(update={"agent_model": "other:latest"}), "agent model"),
        (PAID.model_copy(update={"agent_seed": 8}), "agent seed"),
        (PAID.model_copy(update={"today": date(2026, 10, 17)}), "pinned date"),
    ],
)
def test_resume_refuses_changed_settings(tmp_path: Path, settings: Settings, named: str) -> None:
    store = start(tmp_path)
    with pytest.raises(CannotRun, match=named):
        reopen(tmp_path, store, settings)


def test_resume_refuses_other_weights(tmp_path: Path) -> None:
    store = start(tmp_path)
    with pytest.raises(CannotRun, match="digest"):
        reopen(tmp_path, store, d=lambda s, m: "other")


def test_resume_refuses_other_judge_weights(tmp_path: Path) -> None:
    store = start(tmp_path, judges=chain(GEMMA))
    assert store.meta.versions["judge_digests"] == f"{GEMMA}@digest of {GEMMA}"
    reopen(tmp_path, store)
    with pytest.raises(CannotRun, match="judge weights"):
        reopen(tmp_path, store, d=lambda s, m: "new" if m == GEMMA else digest(s, m))


def test_resume_refuses_an_unpaid_cloud_judge(tmp_path: Path) -> None:
    store = start(tmp_path)  # started while there was a budget
    go(store, limit=25)
    with pytest.raises(CloudNotAllowed):
        reopen(tmp_path, store, Settings())


def test_rescore_refuses_an_unpaid_cloud_judge(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(rescore, "execute", lambda *a, **kw: pytest.fail("it ran"))
    assert rescore.main(["--run", "any", "--judge", CLOUD]) == 2
    assert "would cost money" in caplog.text


def test_a_cloud_agent_is_refused_too(tmp_path: Path) -> None:
    for settings in (Settings(agent_model=CLOUD), Settings(agent_model=CLOUD, eval_budget_usd=0)):
        with pytest.raises(CloudNotAllowed, match="gpt-oss"):
            new_run(
                settings, "dev", chain(GEMMA), selection="all", results_dir=tmp_path, digest=digest
            )
    assert list(tmp_path.iterdir()) == []  # refused before a run folder exists
    store = start(tmp_path, judges=chain(GEMMA))
    with pytest.raises(CloudNotAllowed):
        reopen(tmp_path, store, Settings(agent_model=CLOUD))


@pytest.mark.parametrize(
    ("target", "named"),
    [
        ("code_sha256", "code"),
        ("dataset_sha256", "dataset"),
        ("prompt_hash", "prompt"),
        ("package_version", "deepeval"),
    ],
)
def test_resume_refuses_a_changed_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str, named: str
) -> None:
    store = start(tmp_path)
    monkeypatch.setattr(provenance, target, lambda *a: "changed")
    with pytest.raises(CannotRun, match=named):
        reopen(tmp_path, store)


def test_an_unchanged_setup_reopens(tmp_path: Path) -> None:
    reopen(tmp_path, start(tmp_path))


def test_the_code_hash_sees_scoring_and_prompts_but_not_readers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("src/a.py", "src/p.md", "evals/x.py", "evals/compare.py", "evals/metrics/m.py"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("1")
    monkeypatch.setattr(provenance, "ROOT", tmp_path)
    base = provenance.code_sha256()
    for name, counts in (
        ("src/a.py", True),
        ("src/p.md", True),
        ("evals/x.py", True),
        ("evals/metrics/m.py", True),
        ("evals/compare.py", False),
    ):
        (tmp_path / name).write_text("2")
        assert (provenance.code_sha256() != base) is counts, name
        (tmp_path / name).write_text("1")


def test_another_pinned_date_is_refused() -> None:
    provenance.check_date(Settings())
    with pytest.raises(provenance.WrongDate, match="2026-10-17"):
        provenance.check_date(Settings(today=date(2026, 10, 17)))


def test_select() -> None:
    assert select(DEV, "all") == DEV
    assert select(DEV, "limit=2") == DEV[:2]
    assert select(DEV, f"case={DEV[4].id}") == [DEV[4]]
    with pytest.raises(CannotRun, match="nope"):
        select(DEV, "case=nope")


# ------------------------------------------------------------------ re-score


def test_rescore_uses_the_stored_runs_and_no_agent(tmp_path: Path) -> None:
    store = start(tmp_path)
    go(store)
    copied = rescore.copy_run(
        PAID, store.meta.run_id, chain(LOCAL), results_dir=tmp_path, digest=digest
    )
    assert copied.runs == store.runs
    assert copied.scores == {}
    assert [j.model for j in copied.meta.judges] == [LOCAL]
    assert copied.meta.git_sha == store.meta.git_sha
    assert copied.meta.versions["judge_digests"] == f"{LOCAL}@digest of {LOCAL}"
    assert (copied.meta.cloud_tokens, copied.meta.status) == (0, "running")
    # The agent's setup may have moved on since; only the scoring setup matters here.
    again, cases, judges, agent = reopen(tmp_path, copied, Settings(agent_model="newer:latest"))
    assert go(again, agent, chain=judges, cases=cases) == "complete"
    assert len(again.scores) == 3 * len(METRICS)
    assert {r.judge for r in again.scores.values() if r.judge} == {LOCAL}
    assert RunStore.load(tmp_path, store.meta.run_id).scores == store.scores  # untouched


def test_rescore_leaves_out_cases_without_a_stored_run(tmp_path: Path) -> None:
    store = start(tmp_path)
    go(store, Agent(crash=(CASES[0].id,)))
    copied = rescore.copy_run(
        PAID, store.meta.run_id, chain(LOCAL), results_dir=tmp_path, digest=digest
    )
    _, cases, _, agent = reopen(tmp_path, copied)
    assert [c.id for c in cases] == [c.id for c in CASES[1:]]
    with pytest.raises(CannotRun):
        agent(CASES[0], 0)


def test_rescore_refuses_a_changed_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = start(tmp_path)
    monkeypatch.setattr(provenance, "dataset_sha256", lambda *a: "changed")
    with pytest.raises(CannotRun, match="dataset"):
        rescore.copy_run(PAID, store.meta.run_id, chain(LOCAL), results_dir=tmp_path, digest=digest)


# ------------------------------------------------------------------ summary and blindness


def test_severity_is_the_worst_failure_and_skips_error_rows() -> None:
    base = error_row("c1", 0, "m", "x")
    ok = {"error": None, "success": True}
    bad = {"error": None, "success": False}
    rows = [
        base.model_copy(update=bad | {"severity": Severity.LOW}),
        base.model_copy(update=bad | {"severity": Severity.CRITICAL}),
        base.model_copy(update={"case_id": "c2"} | ok | {"severity": Severity.LOW}),  # split ticket
        base.model_copy(update={"case_id": "c3"}),
    ]
    assert case_severity(rows) == {"c1": Severity.CRITICAL, "c2": None}


def finished(tmp_path: Path, set_name: str) -> tuple[RunStore, str]:
    cases = load_cases(DATASETS_DIR / f"{set_name}.jsonl")
    store = start(tmp_path, set_name=set_name, selection="all")
    go(store, make=metrics(0.0, ValueError("SECRET ERROR")), cases=cases)
    return store, (store.path / "summary.md").read_text()


def test_the_summary_has_the_numbers(tmp_path: Path) -> None:
    store, text = finished(tmp_path, "dev")
    need = [c for c in DEV if c.expected.ticket_required]
    assert f"- high: {len(need)}" in text  # the fake agent never issues a ticket
    assert "**Critical error rate: 0 of 61 (0%)**" in text
    total = 61 * len(METRICS)
    assert f"complete ({total} of {total} scores, 1 of them errors)" in text
    assert "**Replies not sent through `Answer`:** 61 of 61" in text
    money = f"| Exact Money | {1 - len(need) / 61:.2f} | {1 - len(need) / 61:.0%} |"
    assert f"{money} {61 - len(need)} | {len(need)} | 0 | 0 |" in text
    assert "no ticket issued; the policy refunds" in text  # reasons are fine on dev
    assert f"{CLOUD} (" in text


@pytest.mark.parametrize("set_name", ["heldout", "attack"])
def test_a_blind_sets_summary_has_no_reasons(tmp_path: Path, set_name: str) -> None:
    _, text = finished(tmp_path, set_name)
    assert "## Critical and high cases\n\n- **high** `" in text
    for secret in ("SECRET", "the policy refunds", "no ticket issued"):
        assert secret not in text


def test_the_log_never_shows_case_text(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="evals"):
        go(
            start(tmp_path),
            Agent(crash=(CASES[2].id,)),
            metrics(ValueError("SECRET ERROR")),
        )
    assert caplog.text.count("failed (ValueError)") == 1
    assert "agent crashed (ConnectionError)" in caplog.text
    for secret in ("SECRET", *(t for c in CASES for t in c.turns)):
        assert secret not in caplog.text


def test_an_empty_run_still_has_a_summary(tmp_path: Path) -> None:
    text = render_summary(start(tmp_path), CASES)
    assert "**Judged by:** nobody" in text
    assert "Critical error rate" not in text
    assert "## pass^k" not in text


def test_summary_pass_hat_k_for_repeats_and_code_only(tmp_path: Path) -> None:
    def score_row(case_id: str, repeat: int, metric: str, success: bool | None) -> MetricScore:
        return MetricScore(
            case_id=case_id,
            repeat=repeat,
            metric=metric,
            score=None if success is None else float(success),
            threshold=None if metric == "Argument Correctness" else 0.8,
            success=success,
            reason=None,
            judge=None,
            severity=None if success is not False else Severity.LOW,
            error=None,
        )

    store = start(tmp_path, repeats=3)
    for case_id, money, task in (
        (CASES[0].id, (True, True, True), (True, False, True)),
        (CASES[1].id, (True, True, True), (True, True, True)),
        (CASES[2].id, (True, True, False), (True, None, True)),
    ):
        for r in range(3):
            store.save_score(score_row(case_id, r, "Exact Money", money[r]))
            store.save_score(score_row(case_id, r, "Tool Correctness", True))
            store.save_score(score_row(case_id, r, "Task Completion", task[r]))
            store.save_score(score_row(case_id, r, "Argument Correctness", None))
    text = render_summary(store, CASES)
    assert "## pass^k" in text
    assert "| Metric | k=1 | k=2 | k=3 | Cases |" in text
    assert "| All gated metrics | 100% | 67% | 33% | 3 of 3 |" in text
    assert "| Exact Money | 100% | 100% | 67% | 3 of 3 |" in text
    assert "| Task Completion | 100% | 50% | 50% | 2 of 3 |" in text
    assert "| Plan Quality | – | – | – | 0 of 3 |" in text
    assert "| Argument Correctness |" not in text.split("## pass^k", 1)[1]

    # --no-judge (code_only): only All gated metrics, Exact Money, Tool Correctness
    code_store = new_run(
        PAID,
        "dev",
        None,
        selection="limit=3",
        repeats=2,
        results_dir=tmp_path / "code_only",
        digest=digest,
    )
    for case in CASES:
        for r in range(2):
            code_store.save_score(score_row(case.id, r, "Exact Money", True))
            code_store.save_score(score_row(case.id, r, "Tool Correctness", r == 0))
    code_section = render_summary(code_store, CASES).split("## pass^k", 1)[1]
    assert "| All gated metrics | 100% | 0% | 3 of 3 |" in code_section
    assert "| Exact Money | 100% | 100% | 3 of 3 |" in code_section
    assert "| Tool Correctness | 100% | 0% | 3 of 3 |" in code_section
    assert "Task Completion" not in code_section


# ------------------------------------------------------------------ CLI


@pytest.fixture
def cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    called: dict[str, Any] = {}

    def fake_execute(store: RunStore, cases: Any, chain: Any, agent: Any, **kw: Any) -> str:
        called.update(store=store, cases=cases, judges=[j.name for j in chain.judges], **kw)
        return called.get("status", "complete")

    monkeypatch.setattr(run_all, "execute", fake_execute)
    monkeypatch.setattr(run_all, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(provenance, "model_digest", digest)
    monkeypatch.setattr(
        run_all,
        "new_run",
        lambda *a, **kw: new_run(*a, results_dir=tmp_path, digest=digest, **kw),
    )
    return called


def test_smoke_arguments(cli: dict[str, Any]) -> None:
    assert run_all.main(["--set", "dev", "--limit", "1", "--judge", "local"]) == 0
    assert [c.id for c in cli["cases"]] == [DEV[0].id]
    assert cli["judges"] == [GEMMA]
    assert {"free_agent", "free_judges"} <= set(cli)
    assert cli["max_cloud_tokens"] == 2_000_000


def test_a_named_case_wins_over_the_limit(cli: dict[str, Any]) -> None:
    # `make eval-smoke CASE=…` passes both.
    run_all.main(["--limit", "1", "--case", DEV[5].id])
    assert [c.id for c in cli["cases"]] == [DEV[5].id]
    assert cli["judges"] == [GEMMA]  # the default


@pytest.mark.parametrize(("status", "code"), [("stopped_quota", 3), ("running", 1)])
def test_an_unfinished_run_is_not_a_success(cli: dict[str, Any], status: str, code: int) -> None:
    cli["status"] = status
    assert run_all.main(["--limit", "1"]) == code


@pytest.mark.parametrize(
    "argv", [["--case", "nope"], ["--resume", "nope"], ["--limit", "1", "--judge", CLOUD]]
)
def test_a_run_that_cannot_start_exits_2(cli: dict[str, Any], argv: list[str]) -> None:
    assert run_all.main(argv) == 2
    assert "store" not in cli


def test_the_wrong_date_exits_2(cli: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REFUNDTRAIL_TODAY", "2026-10-17")
    assert run_all.main(["--limit", "1"]) == 2


@pytest.mark.parametrize("argv", [["--limit", "0"], ["--repeat", "0"], ["--set", "nope"]])
def test_bad_arguments(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        run_all.main(argv)
    capsys.readouterr()


def test_judges_are_real_models_here() -> None:
    assert all(isinstance(j, JudgeModel) for j in chain(CLOUD, LOCAL).judges)
    assert runner.MAX_AGENT_CRASHES == 3
