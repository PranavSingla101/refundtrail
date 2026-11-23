"""One eval run on disk: evals/results/<run_id>/{meta.json, scores.json, traces.jsonl, summary.md}.

Everything is written as soon as it exists, so a run that stops loses at most the step it was in.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import ValidationError

from evals.agent_run import AgentRun
from refundtrail.contracts import MetricScore, RunMeta

RESULTS_DIR = Path(__file__).parent / "results"

ScoreKey = tuple[str, int, str]  # case id, repeat, metric
RunKey = tuple[str, int]


def _write(path: Path, text: str) -> None:
    """Replace the file in one step: a reader never sees half of it."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class RunStore:
    """Reads and writes one run's files."""

    def __init__(self, path: Path, meta: RunMeta) -> None:
        self.path = path
        self.meta = meta
        self.scores: dict[ScoreKey, MetricScore] = {}
        self.runs: dict[RunKey, AgentRun] = {}

    @classmethod
    def create(cls, results_dir: Path, meta: RunMeta) -> RunStore:
        path = results_dir / meta.run_id
        path.mkdir(parents=True, exist_ok=False)  # never write over another run
        store = cls(path, meta)
        store.save_meta(meta)
        store._save_scores()
        (path / "traces.jsonl").touch()
        return store

    @classmethod
    def load(cls, results_dir: Path, run_id: str) -> RunStore:
        path = results_dir / run_id
        if not (path / "meta.json").is_file():
            raise FileNotFoundError(f"no run {run_id!r} in {results_dir}")
        meta = RunMeta.model_validate_json((path / "meta.json").read_text(encoding="utf-8"))
        store = cls(path, meta)
        for raw in json.loads((path / "scores.json").read_text(encoding="utf-8")):
            row = MetricScore.model_validate(raw)
            store.scores[(row.case_id, row.repeat, row.metric)] = row
        store._load_runs()
        return store

    def _load_runs(self) -> None:
        path = self.path / "traces.jsonl"
        raw = path.read_bytes() if path.is_file() else b""
        lines = [line for line in raw.split(b"\n") if line.strip()]
        for i, line in enumerate(lines):
            try:
                run = AgentRun.model_validate_json(line)
            except ValidationError:
                if i != len(lines) - 1:
                    raise
                break  # the process died while writing the last line: that case runs again
            self.runs[(run.case_id, run.repeat)] = run
        if not raw or (raw.endswith(b"\n") and len(self.runs) == len(lines)):
            return
        # Without this, the next run would be appended to the broken line.
        _write(path, "".join(f"{r.model_dump_json()}\n" for r in self.runs.values()))

    def save_meta(self, meta: RunMeta) -> None:
        self.meta = meta
        _write(self.path / "meta.json", meta.model_dump_json(indent=2) + "\n")

    def save_run(self, run: AgentRun) -> None:
        self.runs[(run.case_id, run.repeat)] = run
        with (self.path / "traces.jsonl").open("a", encoding="utf-8") as f:
            f.write(run.model_dump_json() + "\n")
            f.flush()
            os.fsync(f.fileno())

    def save_score(self, row: MetricScore) -> None:
        self.scores[(row.case_id, row.repeat, row.metric)] = row
        self._save_scores()

    def _save_scores(self) -> None:
        rows = [r.model_dump(mode="json") for r in self.scores.values()]
        _write(self.path / "scores.json", json.dumps(rows, indent=1, ensure_ascii=False) + "\n")

    def save_summary(self, text: str) -> None:
        _write(self.path / "summary.md", text)

    def done(self, case_id: str, repeat: int, metric: str) -> bool:
        """Scored or n/a. A row with an error isn't done: a resume tries it again."""
        row = self.scores.get((case_id, repeat, metric))
        return row is not None and row.error is None
