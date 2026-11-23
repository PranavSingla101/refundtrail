"""The results store: round trips, resuming, and files left half-written."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from evals.agent_run import AgentRun
from evals.scoring import error_row
from evals.store import RunStore
from refundtrail.config import DEFAULT_TODAY
from refundtrail.contracts import JudgeInfo, MetricScore, RunMeta


def meta(**kw: Any) -> RunMeta:
    defaults: dict[str, Any] = {
        "run_id": "r1",
        "set_name": "dev",
        "git_sha": "abc",
        "prompt_hash": "def",
        "agent_model": "m",
        "agent_model_digest": "d",
        "judges": (JudgeInfo(model="j", role="local"),),
        "versions": {},
        "pinned_today": DEFAULT_TODAY,
        "seed": 7,
        "repeats": 1,
        "status": "running",
    }
    return RunMeta(**(defaults | kw))


def run(case_id: str = "c1", repeat: int = 0) -> AgentRun:
    return AgentRun(
        case_id=case_id,
        repeat=repeat,
        signed_in_as=None,
        replies=("café  …",),  # U+2028 is a line break to str.splitlines
        structured=(True,),
        out_of_steps=False,
        tools=({"name": "t", "args": {"a": 1}, "output": "line\nbreak"},),
        trace={"type": "agent", "children": []},
        duration_s=1.5,
    )


def row(metric: str = "Exact Money", case_id: str = "c1", **kw: Any) -> MetricScore:
    base = error_row(case_id, 0, metric, "x")
    return base.model_copy(update={"error": None, "score": 1.0, "success": True} | kw)


def load(tmp_path: Path) -> RunStore:
    return RunStore.load(tmp_path, "r1")


def test_everything_comes_back(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_run(run())
    store.save_run(run("c2", 1))
    store.save_score(row())
    store.save_score(row("Task Completion", score=None, success=None))
    again = load(tmp_path)
    assert again.meta == store.meta
    assert again.scores == store.scores
    assert again.runs == store.runs
    assert list(again.runs) == [("c1", 0), ("c2", 1)]


def test_the_files_t033_reads(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_score(row())
    raw = json.loads((tmp_path / "r1" / "scores.json").read_text())
    assert [MetricScore.model_validate(r) for r in raw] == [row()]
    assert RunMeta.model_validate_json((tmp_path / "r1" / "meta.json").read_text()) == meta()


def test_scores_are_on_disk_as_soon_as_they_exist(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    assert load(tmp_path).scores == {}
    store.save_score(row())
    assert len(load(tmp_path).scores) == 1
    assert not list((tmp_path / "r1").glob("*.tmp"))


def test_a_new_score_replaces_the_old_row(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_score(error_row("c1", 0, "Exact Money", "boom"))
    assert not store.done("c1", 0, "Exact Money")
    store.save_score(row())
    assert list(load(tmp_path).scores.values()) == [row()]


def test_done_means_scored_or_na(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_score(row("A"))
    store.save_score(row("B", score=None, success=None))
    store.save_score(error_row("c1", 0, "C", "boom"))
    assert [store.done("c1", 0, m) for m in "ABCD"] == [True, True, False, False]
    assert not store.done("c1", 1, "A")
    assert not store.done("c2", 0, "A")


def test_a_run_is_never_written_over(tmp_path: Path) -> None:
    RunStore.create(tmp_path, meta())
    with pytest.raises(FileExistsError):
        RunStore.create(tmp_path, meta())


def test_an_unknown_run_is_named(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="nope"):
        RunStore.load(tmp_path, "nope")


def test_a_half_written_last_trace_is_dropped_and_repaired(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_run(run("c1"))
    path = tmp_path / "r1" / "traces.jsonl"
    path.write_text(path.read_text() + run("c2").model_dump_json()[:40])
    again = load(tmp_path)
    assert list(again.runs) == [("c1", 0)]
    again.save_run(run("c2"))
    assert list(load(tmp_path).runs) == [("c1", 0), ("c2", 0)]


def test_a_missing_final_newline_is_repaired(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_run(run("c1"))
    path = tmp_path / "r1" / "traces.jsonl"
    path.write_text(path.read_text().rstrip("\n"))
    again = load(tmp_path)
    again.save_run(run("c2"))
    assert list(load(tmp_path).runs) == [("c1", 0), ("c2", 0)]


def test_a_broken_line_in_the_middle_is_an_error(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    path = tmp_path / "r1" / "traces.jsonl"
    path.write_text("{broken\n")
    store.save_run(run("c1"))
    with pytest.raises(ValidationError):
        load(tmp_path)


def test_loading_does_not_rewrite_a_good_file(tmp_path: Path) -> None:
    store = RunStore.create(tmp_path, meta())
    store.save_run(run("c1"))
    path = tmp_path / "r1" / "traces.jsonl"
    before = path.stat().st_ino
    load(tmp_path)
    assert path.stat().st_ino == before
