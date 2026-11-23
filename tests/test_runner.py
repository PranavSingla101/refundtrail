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
from evals.judges import JudgeChain, JudgeModel, QuotaExhausted, chain_of
from evals.metrics.money import ExactMoneyMetric
from evals.run_all import CannotRun, new_run, open_run, select
from evals.runner import case_severity, execute, render_summary
from evals.scoring import CODE_METRICS, METRICS, error_row
from evals.store import RunStore
from refundtrail.config import Settings
from refundtrail.contracts import Severity

DEV = load_cases(DATASETS_DIR / "dev.jsonl")
CASES = DEV[:3]
CLOUD, LOCAL = "gpt-oss:120b-cloud", "qwen3.6-35b-iq3:latest"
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
    return chain_of(Settings(), names or (CLOUD,))


def digest(settings: Settings) -> str:
    return "digest"


def start(tmp_path: Path, **kw: Any) -> RunStore:
    defaults: dict[str, Any] = {"selection": "limit=3", "results_dir": tmp_path, "digest": digest}
    return new_run(Settings(), kw.pop("set_name", "dev"), chain(), **(defaults | kw))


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
    assert first.ran == [(c.id, 0) for c in CASES[:2]]
    saved = dict(RunStore.load(tmp_path, store.meta.run_id).scores)
    tokens = store.meta.cloud_tokens
    assert tokens == (JUDGED + 2) * 10
    assert store.meta.finished_at is None
    assert (CASES[1].id, 0, "Exact Money") in saved  # code checks come before the judge

    again, cases, chain_, _ = open_run(
        Settings(), store.meta.run_id, results_dir=tmp_path, digest=digest
    )
    second = Agent()
    assert go(again, second, cases=cases, chain=chain_) == "complete"
    assert second.ran == [(CASES[2].id, 0)]  # case 2 was scored from its stored run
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
    assert (again.meta.status, again.meta.cloud_tokens) == ("running", JUDGED * 10)
    assert len(again.scores) == len(METRICS)
    assert (store.path / "summary.md").is_file()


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
    assert (meta.agent_model, meta.agent_model_digest, meta.seed) == (LOCAL, "digest", 7)
    assert meta.pinned_today == date(2026, 10, 16)
    assert len(meta.git_sha) == 40 and len(meta.prompt_hash) == 64
    assert [j.model for j in meta.judges] == [CLOUD]
    assert "signed in as {username}" in meta.versions["signed_in_line"]
    assert {"python", "deepeval", "langchain", "ollama", "agent_version"} <= set(meta.versions)
    assert start(tmp_path, selection="all").meta.run_id.endswith("-part") is False


def reopen(tmp_path: Path, store: RunStore, settings: Settings | None = None, d: Any = digest):
    return open_run(settings or Settings(), store.meta.run_id, results_dir=tmp_path, digest=d)


def test_resume_restores_cases_and_judges(tmp_path: Path) -> None:
    store = start(tmp_path, selection=f"case={CASES[1].id}")
    _, cases, judges, _ = reopen(tmp_path, store, Settings(judge_model="another:cloud"))
    assert [c.id for c in cases] == [CASES[1].id]
    assert [j.name for j in judges.judges] == [CLOUD]  # the run's own, not today's setting


@pytest.mark.parametrize(
    ("settings", "named"),
    [
        (Settings(agent_model="other:latest"), "agent model"),
        (Settings(agent_seed=8), "agent seed"),
        (Settings(today=date(2026, 10, 17)), "pinned date"),
    ],
)
def test_resume_refuses_changed_settings(tmp_path: Path, settings: Settings, named: str) -> None:
    store = start(tmp_path)
    with pytest.raises(CannotRun, match=named):
        reopen(tmp_path, store, settings)


def test_resume_refuses_other_weights(tmp_path: Path) -> None:
    store = start(tmp_path)
    with pytest.raises(CannotRun, match="digest"):
        reopen(tmp_path, store, d=lambda s: "other")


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
    copied = rescore.copy_run(store.meta.run_id, chain(LOCAL), results_dir=tmp_path)
    assert copied.runs == store.runs
    assert copied.scores == {}
    assert [j.model for j in copied.meta.judges] == [LOCAL]
    assert copied.meta.git_sha == store.meta.git_sha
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
    copied = rescore.copy_run(store.meta.run_id, chain(LOCAL), results_dir=tmp_path)
    _, cases, _, agent = reopen(tmp_path, copied)
    assert [c.id for c in cases] == [c.id for c in CASES[1:]]
    with pytest.raises(CannotRun):
        agent(CASES[0], 0)


def test_rescore_refuses_a_changed_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = start(tmp_path)
    monkeypatch.setattr(provenance, "dataset_sha256", lambda *a: "changed")
    with pytest.raises(CannotRun, match="dataset"):
        rescore.copy_run(store.meta.run_id, chain(LOCAL), results_dir=tmp_path)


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
    assert cli["judges"] == [LOCAL]
    assert cli["max_cloud_tokens"] == 2_000_000


def test_a_named_case_wins_over_the_limit(cli: dict[str, Any]) -> None:
    # `make eval-smoke CASE=…` passes both.
    run_all.main(["--limit", "1", "--case", DEV[5].id])
    assert [c.id for c in cli["cases"]] == [DEV[5].id]
    assert LOCAL not in cli["judges"]


@pytest.mark.parametrize(("status", "code"), [("stopped_quota", 3), ("running", 1)])
def test_an_unfinished_run_is_not_a_success(cli: dict[str, Any], status: str, code: int) -> None:
    cli["status"] = status
    assert run_all.main(["--limit", "1"]) == code


@pytest.mark.parametrize("argv", [["--case", "nope"], ["--resume", "nope"]])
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
