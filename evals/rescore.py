"""Score a stored run again with another judge, without running the agent: `make rescore`."""

from __future__ import annotations

import argparse
import logging
import re
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

from evals import provenance
from evals.judges import CloudNotAllowed, JudgeChain, judge_infos, make_judge
from evals.run_all import CannotRun, finish, memory_swaps, open_run, setup_logging
from evals.runner import execute, utc_now
from evals.store import RESULTS_DIR, RunStore
from refundtrail.config import Settings, get_settings

logger = logging.getLogger("evals.rescore")


def copy_run(
    settings: Settings,
    run_id: str,
    chain: JudgeChain,
    *,
    results_dir: Path = RESULTS_DIR,
    digest: provenance.Digest = provenance.model_digest,
) -> RunStore:
    """A new run with the same agent runs and no scores.

    The agent's own provenance (prompt, model, git SHA) is kept; the code hash becomes today's,
    because that's the code that scores.
    """
    try:
        source = RunStore.load(results_dir, run_id)
    except FileNotFoundError as e:
        raise CannotRun(str(e)) from e
    meta = source.meta
    if meta.versions.get(provenance.DATASET) != provenance.dataset_sha256(meta.set_name):
        raise CannotRun(f"can't re-score {run_id}: the {meta.set_name} dataset has changed")
    judges = provenance.judge_digests(settings, [j.name for j in chain.judges], digest)
    started = utc_now()
    judge = re.sub(r"[^a-z0-9]+", "-", chain.get_model_name().lower()).strip("-")
    new = meta.model_copy(
        update={
            "run_id": f"{run_id}-rescore-{judge}-{started:%Y%m%d-%H%M%S}",
            "judges": judge_infos(chain),
            "versions": {
                **meta.versions,
                provenance.CODE: provenance.code_sha256(),
                provenance.JUDGES: judges,
                provenance.RESCORED_FROM: run_id,
                "rescore_git_sha": provenance.git_sha(),
            },
            "started_at": started,
            "finished_at": None,
            "cloud_tokens": 0,
            "duration_s": None,
            "status": "running",
        }
    )
    store = RunStore.create(results_dir, new)
    shutil.copyfile(source.path / "traces.jsonl", store.path / "traces.jsonl")
    return RunStore.load(results_dir, new.run_id)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.rescore", description=__doc__)
    parser.add_argument("--run", required=True, metavar="RUN_ID")
    parser.add_argument("--judge", help='"local" or a model name (default: JUDGE_MODEL)')
    args = parser.parse_args(argv)
    setup_logging()
    settings = get_settings()
    try:
        provenance.check_date(settings)
        copied = copy_run(settings, args.run, make_judge(settings, args.judge))
        store, cases, chain, run_agent = open_run(settings, copied.meta.run_id)
    except (CannotRun, CloudNotAllowed, provenance.WrongDate, LookupError) as e:
        logger.error("%s", e)
        return 2
    status = execute(
        store,
        cases,
        chain,
        run_agent,
        max_cloud_tokens=settings.eval_max_cloud_tokens_per_run,
        **memory_swaps(settings, chain),
    )
    return finish(store, status)


if __name__ == "__main__":
    sys.exit(main())
