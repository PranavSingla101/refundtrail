"""Run the agent on a set and score it: `make eval-smoke`, `make eval`, `make eval-resume`."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import get_args

from evals import provenance
from evals.agent_run import run_case
from evals.cases import Case, SetName, load_cases
from evals.judges import (
    CloudNotAllowed,
    JudgeChain,
    chain_of,
    is_cloud,
    judge_infos,
    make_judge,
    require_budget,
    unload,
)
from evals.runner import RunAgent, Status, execute, utc_now
from evals.store import RESULTS_DIR, RunStore
from refundtrail.agent import AGENT_VERSIONS
from refundtrail.config import Settings, get_settings
from refundtrail.contracts import RunMeta
from refundtrail.prompts import prompt_hash

logger = logging.getLogger("evals.run_all")

EXIT_CODES: dict[Status, int] = {"complete": 0, "running": 1, "stopped_quota": 3}


class CannotRun(Exception):
    """The run can't start or resume; the message says why."""


def select(cases: Sequence[Case], selection: str) -> list[Case]:
    """The cases a run covers: "all", "limit=N", "case=ID" or "cases=ID1,ID2"."""
    kind, _, value = selection.partition("=")
    if kind == "case":
        found = [c for c in cases if c.id == value]
        if not found:
            raise CannotRun(f"no case {value!r} in this set")
        return found
    if kind == "cases":
        ids = list(dict.fromkeys(cid.strip() for cid in value.split(",") if cid.strip()))
        if not ids:
            raise CannotRun("no case ids given")
        by_id = {c.id: c for c in cases}
        missing = [cid for cid in ids if cid not in by_id]
        if missing:
            raise CannotRun(f"unknown case id(s) in this set: {', '.join(missing)}")
        return [by_id[cid] for cid in ids]
    return list(cases[: int(value)]) if kind == "limit" else list(cases)


def failed_cases_from(run_id: str, set_name: str, *, results_dir: Path | None = None) -> list[str]:
    """Case ids that had any failing or errored metric in `run_id`."""
    try:
        source = RunStore.load(results_dir or RESULTS_DIR, run_id)
    except FileNotFoundError as e:
        raise CannotRun(str(e)) from e
    if source.meta.set_name != set_name:
        raise CannotRun(f"{run_id} is on set {source.meta.set_name!r}, not {set_name!r}")
    failed = sorted(
        {
            row.case_id
            for row in source.scores.values()
            if row.success is False or row.error is not None
        }
    )
    if not failed:
        raise CannotRun(f"{run_id} has no failing or errored cases")
    return failed


def new_run(
    settings: Settings,
    set_name: str,
    chain: JudgeChain | None,
    *,
    selection: str,
    repeats: int = 1,
    version: str = "v0",
    results_dir: Path = RESULTS_DIR,
    digest: provenance.Digest = provenance.model_digest,
) -> RunStore:
    """Check the setup and create the run's folder."""
    require_budget(settings, [settings.agent_model])
    judges = (
        provenance.judge_digests(settings, [j.name for j in chain.judges], digest)
        if chain is not None
        else ""
    )
    started = utc_now()
    tail = "" if selection == "all" and chain is not None else "-part"
    meta = RunMeta(
        run_id=f"{set_name}-{version}-{started:%Y%m%d-%H%M%S}{tail}",
        set_name=set_name,
        git_sha=provenance.git_sha(),
        prompt_hash=prompt_hash(version),
        agent_model=settings.agent_model,
        agent_model_digest=digest(settings, settings.agent_model),
        judges=judge_infos(chain) if chain is not None else (),
        versions=provenance.run_versions(set_name, version, selection, judges),
        pinned_today=settings.today,
        seed=settings.agent_seed,
        repeats=repeats,
        started_at=started,
        status="running",
    )
    return RunStore.create(results_dir, meta)


def _no_agent(case: Case, repeat: int) -> None:
    raise CannotRun(f"{case.id} has no stored agent run, and a re-score never runs the agent")


def open_run(
    settings: Settings,
    run_id: str,
    *,
    results_dir: Path = RESULTS_DIR,
    digest: provenance.Digest = provenance.model_digest,
) -> tuple[RunStore, list[Case], JudgeChain | None, RunAgent]:
    """Load a stopped run, refusing when its setup has changed: half a run each isn't a run."""
    try:
        store = RunStore.load(results_dir, run_id)
    except FileNotFoundError as e:
        raise CannotRun(str(e)) from e
    meta = store.meta
    version = meta.versions[provenance.AGENT_VERSION]
    rescored = provenance.RESCORED_FROM in meta.versions
    models = [j.model for j in meta.judges]
    chain = chain_of(settings, models) if models else None
    if not rescored:
        require_budget(settings, [settings.agent_model])
    now = provenance.run_versions(
        meta.set_name,
        version,
        meta.versions[provenance.SELECTION],
        provenance.judge_digests(settings, models, digest),
    )
    agent_digest = "" if rescored else digest(settings, settings.agent_model)
    changed = provenance.mismatches(meta, settings, agent_digest, now, agent=not rescored)
    if changed:
        raise CannotRun(f"can't resume {run_id}: changed since it started: {', '.join(changed)}")
    cases = select(
        load_cases(provenance.dataset_path(meta.set_name)), meta.versions[provenance.SELECTION]
    )
    if rescored:
        cases = [c for c in cases if (c.id, 0) in store.runs]
        return store, cases, chain, _no_agent
    return store, cases, chain, partial(run_case, version=version)


def memory_swaps(
    settings: Settings, chain: JudgeChain | None, free: Callable[[Settings, str], None] = unload
) -> dict[str, Callable[[], None]]:
    """How the runner frees the agent's and the judges' memory. Nothing to do for a cloud judge,
    in `--no-judge` mode, or when the judge is the agent's own model."""
    if chain is None:
        return {"free_agent": lambda: None, "free_judges": lambda: None}
    judges = [j.name for j in chain.judges if not is_cloud(j.name)]
    judges = [m for m in judges if m != settings.agent_model]

    def free_agent() -> None:
        if judges:
            free(settings, settings.agent_model)

    def free_judges() -> None:
        for model in judges:
            free(settings, model)

    return {"free_agent": free_agent, "free_judges": free_judges}


def finish(store: RunStore, status: Status) -> int:
    logger.info("%s: %s", status, store.path / "summary.md")
    if status != "complete":
        logger.info("resume with: make eval-resume RUN=%s", store.meta.run_id)
    return EXIT_CODES[status]


def setup_logging() -> None:
    # Only our own INFO lines: the agent's tools log their arguments, which would show case text.
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s | %(levelname)s | %(message)s")
    logging.getLogger("evals").setLevel(logging.INFO)


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals.run_all", description=__doc__)
    parser.add_argument("--set", dest="set_name", choices=get_args(SetName), default="dev")
    parser.add_argument("--judge", help='"local" or a model name (default: JUDGE_MODEL)')
    parser.add_argument("--repeat", type=_positive, default=1)
    parser.add_argument("--limit", type=_positive, help="only the first N cases")
    parser.add_argument("--case", help="only this case id (wins over --limit)")
    parser.add_argument("--cases", help="comma-separated case ids (wins over --limit)")
    parser.add_argument(
        "--failed-from",
        metavar="RUN_ID",
        help="only the cases that failed or errored in RUN_ID",
    )
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="score code metrics only (Exact Money, Tool Correctness); never load a judge",
    )
    parser.add_argument("--resume", metavar="RUN_ID", help="finish a stopped run")
    parser.add_argument(
        "--agent",
        choices=AGENT_VERSIONS,
        default="v0",
        help="agent version: tools and prompt (a resume uses the run's own)",
    )
    return parser.parse_args(argv)


def _selection(args: argparse.Namespace, *, results_dir: Path) -> str:
    chosen = [args.case is not None, args.cases is not None, args.failed_from is not None]
    if sum(chosen) > 1:
        raise CannotRun("pass only one of --case, --cases, or --failed-from")
    if args.case is not None:
        return f"case={args.case}"
    if args.cases is not None:
        ids = list(dict.fromkeys(cid.strip() for cid in args.cases.split(",") if cid.strip()))
        if not ids:
            raise CannotRun("no case ids given")
        return f"cases={','.join(ids)}"
    if args.failed_from is not None:
        ids = failed_cases_from(args.failed_from, args.set_name, results_dir=results_dir)
        return f"cases={','.join(ids)}"
    if args.limit is not None:
        return f"limit={args.limit}"
    return "all"


def main(argv: Sequence[str] | None = None) -> int:
    args = _args(argv)
    setup_logging()
    settings = get_settings()
    try:
        provenance.check_date(settings)
        if args.resume:
            store, cases, chain, run_agent = open_run(settings, args.resume)
        else:
            selection = _selection(args, results_dir=RESULTS_DIR)
            cases = select(load_cases(provenance.dataset_path(args.set_name)), selection)
            chain = None if args.no_judge else make_judge(settings, args.judge)
            store = new_run(
                settings,
                args.set_name,
                chain,
                selection=selection,
                repeats=args.repeat,
                version=args.agent,
            )
            run_agent = partial(run_case, version=args.agent)
    except (CannotRun, CloudNotAllowed, provenance.WrongDate, LookupError) as e:
        logger.error("%s", e)
        return 2
    logger.info("run %s: %d cases × %d", store.meta.run_id, len(cases), store.meta.repeats)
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
