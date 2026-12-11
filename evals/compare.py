"""Compare two finished runs: `make compare A=<run_id> B=<run_id>`.

Reads only meta.json and scores.json, and never prints a reason, reply or error text: held-out
and attack cases must stay unread.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from evals.provenance import CODE, DATASET, JUDGES, SELECTION
from evals.severity import EXACT_MONEY, METRIC_SEVERITY, ORDER, metric_key, severity_of, worst
from evals.store import RESULTS_DIR
from refundtrail.contracts import MetricScore, RunMeta, Severity

_METRIC_ORDER: tuple[str, ...] = (EXACT_MONEY, *METRIC_SEVERITY)
_DEEPEVAL = "deepeval"
_RATE_NOTE = "Pass rate = passed / (passed + failed). n/a and errors are in neither."


class CannotCompare(Exception):
    """The two runs can't be compared; the message says why."""


@dataclass(frozen=True)
class MetricSummary:
    """One metric over one run. Observe-only rows have a score but no pass or fail."""

    scored: int
    mean: float | None
    passed: int
    failed: int
    na: int
    errors: int

    @property
    def pass_rate(self) -> float | None:
        decided = self.passed + self.failed
        return self.passed / decided if decided else None


@dataclass(frozen=True)
class MetricDelta:
    metric: str
    a: MetricSummary
    b: MetricSummary

    @property
    def mean_change(self) -> float | None:
        return _change(self.a.mean, self.b.mean)

    @property
    def rate_change(self) -> float | None:
        return _change(self.a.pass_rate, self.b.pass_rate)


@dataclass(frozen=True)
class Flip:
    """A case that passed one metric in one run and failed it in the other."""

    case_id: str
    metric: str
    a_passed: int  # of the repeats with a pass or fail
    a_decided: int
    b_passed: int
    b_decided: int
    severity: Severity | None  # of the failing side

    @property
    def worse(self) -> bool:
        return self.b_passed < self.b_decided


@dataclass(frozen=True)
class PairedMcNemar:
    """Exact two-sided McNemar test over shared cases with a decided verdict in both runs."""

    both_pass: int
    only_a: int  # A pass, B fail
    only_b: int  # A fail, B pass
    both_fail: int
    p_value: float

    @property
    def pairs(self) -> int:
        return self.both_pass + self.only_a + self.only_b + self.both_fail


def _change(before: float | None, after: float | None) -> float | None:
    return None if before is None or after is None else after - before


def _by_metric(scores: Iterable[MetricScore]) -> dict[str, list[MetricScore]]:
    rows: dict[str, list[MetricScore]] = {}
    for row in scores:
        rows.setdefault(metric_key(row.metric), []).append(row)
    known = [m for m in _METRIC_ORDER if m in rows]
    return {m: rows[m] for m in known + sorted(set(rows) - set(known))}


def _metrics(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[str]:
    return list(_by_metric([*a, *b]))


def _decided(row: MetricScore) -> bool:
    """A pass or a fail: not n/a, not observe-only, not an error."""
    return row.error is None and row.success is not None


# --------------------------------------------------------------------------- loading


def load_run(results_dir: Path, run_id: str) -> tuple[RunMeta, list[MetricScore]]:
    """The run's meta and scores. Raises CannotCompare when they're missing or broken."""
    path = results_dir / run_id
    try:
        meta = RunMeta.model_validate_json((path / "meta.json").read_text(encoding="utf-8"))
        raw = json.loads((path / "scores.json").read_text(encoding="utf-8"))
        return meta, [MetricScore.model_validate(r) for r in raw]
    except FileNotFoundError as e:
        raise CannotCompare(f"no run {run_id!r}: {e.filename} doesn't exist") from e
    except (ValidationError, ValueError) as e:
        # Not the error itself: pydantic's quotes the row, reasons included.
        raise CannotCompare(f"run {run_id!r} has a broken meta.json or scores.json") from e


# --------------------------------------------------------------------------- comparability


def comparability_warnings(a: RunMeta, b: RunMeta) -> list[str]:
    """Differences that make the numbers less comparable.

    The prompt, the agent version and the code aren't here: changing them is what's being tested,
    so the report lists them as "what changed".
    """

    def judges(meta: RunMeta) -> str:
        return ", ".join(j.model for j in meta.judges)

    pairs: list[tuple[str, object, object]] = [
        ("Set", a.set_name, b.set_name),
        ("Dataset", _short(a, DATASET), _short(b, DATASET)),
        ("Cases selected", a.versions.get(SELECTION), b.versions.get(SELECTION)),
        ("Judge", judges(a), judges(b)),
        ("Judge weights", a.versions.get(JUDGES), b.versions.get(JUDGES)),
        ("DeepEval version", a.versions.get(_DEEPEVAL), b.versions.get(_DEEPEVAL)),
        ("Pinned date", a.pinned_today, b.pinned_today),
        ("Agent model", a.agent_model, b.agent_model),
        ("Agent model weights", a.agent_model_digest[:12], b.agent_model_digest[:12]),
        ("Agent seed", a.seed, b.seed),
        ("Repeats", a.repeats, b.repeats),
    ]
    found = [f"{name} differs: A = {x}, B = {y}" for name, x, y in pairs if x != y]
    for label, meta in (("A", a), ("B", b)):
        if meta.status != "complete":
            found.append(f"{label} isn't complete (status: {meta.status})")
        if meta.versions.get("git_dirty") == "true":
            found.append(
                f"{label} ran with uncommitted changes, so its git SHA isn't the full story"
            )
    return found


def score_warnings(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[str]:
    """Comparability problems that only the score rows show."""
    found = []
    rows_a, rows_b = _by_metric(a), _by_metric(b)
    for metric in _metrics(a, b):
        in_a, in_b = rows_a.get(metric, []), rows_b.get(metric, [])
        if not in_a or not in_b:
            found.append(f"{metric} is only in {'A' if in_a else 'B'}")
            continue
        for name, of in (("threshold", _thresholds), ("judge on the rows", _judges)):
            x, y = of(in_a), of(in_b)
            if x and y and x != y:
                found.append(f"{metric}: {name} differs: A = {_join(x)}, B = {_join(y)}")
    for label, rows in (("A", rows_a), ("B", rows_b)):
        broken = {r.case_id for r in rows.get(EXACT_MONEY, []) if r.error is not None}
        if broken:
            found.append(
                f"{label}: Exact Money has an error on {len(broken)} case(s). Only that metric can "
                "be critical, so the critical error rate may be too low"
            )
    return found


def _thresholds(rows: Iterable[MetricScore]) -> set[str]:
    # An error row has no threshold, whatever the metric's is.
    return {str(r.threshold) for r in rows if r.error is None}


def _judges(rows: Iterable[MetricScore]) -> set[str]:
    return {r.judge for r in rows if r.judge is not None and r.error is None}


def _join(values: Iterable[str]) -> str:
    return " / ".join(sorted(values))


def _short(meta: RunMeta, key: str) -> str | None:
    value = meta.versions.get(key)
    return value and value[:12]


# --------------------------------------------------------------------------- the diff


def shared_cases(
    a: Sequence[MetricScore], b: Sequence[MetricScore]
) -> tuple[set[str], set[str], set[str]]:
    """Case ids in both runs, only in A, only in B."""
    in_a, in_b = {r.case_id for r in a}, {r.case_id for r in b}
    return in_a & in_b, in_a - in_b, in_b - in_a


def summarize(rows: Sequence[MetricScore]) -> MetricSummary:
    ok = [r for r in rows if r.error is None]
    values = [r.score for r in ok if r.score is not None]
    return MetricSummary(
        scored=len(values),
        mean=sum(values) / len(values) if values else None,
        passed=sum(r.success is True for r in ok),
        failed=sum(r.success is False for r in ok),
        na=sum(r.score is None for r in ok),
        errors=len(rows) - len(ok),
    )


def metric_table(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[MetricDelta]:
    """Per metric: both runs' summaries, money first."""
    rows_a, rows_b = _by_metric(a), _by_metric(b)
    return [
        MetricDelta(m, summarize(rows_a.get(m, [])), summarize(rows_b.get(m, [])))
        for m in _metrics(a, b)
    ]


def flipped_cases(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[Flip]:
    """Per (case, metric): pass→fail first, worst severity first.

    With repeats, a case passes when every repeat that has a pass or fail passes.
    """
    cells_a, cells_b = _decided_cells(a), _decided_cells(b)
    flips = []
    for (case_id, metric), in_a in cells_a.items():
        in_b = cells_b.get((case_id, metric))
        if in_b is None:
            continue
        passed_a, passed_b = sum(map(_passed, in_a)), sum(map(_passed, in_b))
        ok_a, ok_b = passed_a == len(in_a), passed_b == len(in_b)
        if ok_a == ok_b:
            continue
        severity = worst(severity_of(r) for r in (in_b if ok_a else in_a))
        flips.append(Flip(case_id, metric, passed_a, len(in_a), passed_b, len(in_b), severity))
    return sorted(flips, key=lambda f: (not f.worse, _rank(f.severity), f.case_id, f.metric))


def _passed(row: MetricScore) -> bool:
    return row.success is True


def _decided_cells(scores: Iterable[MetricScore]) -> dict[tuple[str, str], list[MetricScore]]:
    cells: dict[tuple[str, str], list[MetricScore]] = {}
    for row in scores:
        if _decided(row):
            cells.setdefault((row.case_id, metric_key(row.metric)), []).append(row)
    return cells


def _rank(severity: Severity | None) -> int:
    return len(ORDER) if severity is None else ORDER.index(severity)


def lost_verdicts(
    a: Sequence[MetricScore], b: Sequence[MetricScore]
) -> dict[str, tuple[list[str], list[str]]]:
    """Per metric: cases with a pass or fail only in A, and only in B.

    A flip can't show these: an agent that stops planning turns a failed plan metric into n/a.
    """
    cells_a, cells_b = set(_decided_cells(a)), set(_decided_cells(b))
    found = {}
    for metric in _metrics(a, b):
        gone = sorted(case for case, m in cells_a - cells_b if m == metric)
        new = sorted(case for case, m in cells_b - cells_a if m == metric)
        if gone or new:
            found[metric] = (gone, new)
    return found


# --------------------------------------------------------------------------- severity and pass^k


def case_severities(scores: Iterable[MetricScore]) -> dict[str, Severity | None]:
    """Each case's worst severity. A case with nothing but errors isn't in it (as in summary.md)."""
    by_case: dict[str, list[Severity | None]] = {}
    for row in scores:
        if row.error is None:
            by_case.setdefault(row.case_id, []).append(severity_of(row))
    return {case_id: worst(found) for case_id, found in by_case.items()}


def critical_error_rate(scores: Iterable[MetricScore]) -> float | None:
    """Share of cases whose worst severity is critical; None when no case has a result."""
    found = case_severities(scores)
    return sum(s is Severity.CRITICAL for s in found.values()) / len(found) if found else None


def repeat_results(
    scores: Sequence[MetricScore], metric: str | None, repeats: int
) -> dict[str, list[bool]]:
    """Pass or fail per repeat, for the cases that have one in every repeat.

    The group must be the same for every k, or pass^k could rise with k. With `metric=None` a
    repeat passes when no gated metric failed; an error or a missing row on one leaves the case
    out, even if another metric failed, because leaving out only the passes would bias the rate.
    """
    rows = _by_metric(scores)
    if metric is not None:
        gated = [metric_key(metric)]
    else:
        # A metric with nothing but errors shows no threshold, so assume it gates.
        gated = [m for m, rs in rows.items() if any(map(_decided, rs)) or all(r.error for r in rs)]
    cells = {(m, r.case_id, r.repeat): r for m in gated for r in rows.get(m, [])}
    results = {}
    for case_id in sorted({r.case_id for r in scores}):
        per_repeat = [
            _repeat_passes([cells.get((m, case_id, i)) for m in gated]) for i in range(repeats)
        ]
        if all(p is not None for p in per_repeat):
            results[case_id] = [bool(p) for p in per_repeat]
    return results


def _repeat_passes(rows: Sequence[MetricScore | None]) -> bool | None:
    """None when it can't be told."""
    if any(r is None or r.error is not None for r in rows):
        return None
    verdicts = [r.success for r in rows if r is not None and r.success is not None]
    return all(verdicts) if verdicts else None


def pass_hat_k(
    scores: Sequence[MetricScore], metric: str | None = None, repeats: int | None = None
) -> dict[int, float]:
    """pass^k for k = 1..repeats: the share of cases whose first k repeats all pass.

    Empty when no case has a result in every repeat.
    """
    if repeats is None:
        repeats = max((r.repeat for r in scores), default=-1) + 1
    results = repeat_results(scores, metric, repeats)
    if not results:
        return {}
    return {
        k: sum(all(passes[:k]) for passes in results.values()) / len(results)
        for k in range(1, repeats + 1)
    }


def _mcnemar_p(only_a: int, only_b: int) -> float:
    """Exact two-sided binomial p-value for discordant pairs (H0: P(A only) = P(B only) = 0.5)."""
    n = only_a + only_b
    if n == 0:
        return 1.0
    k = min(only_a, only_b)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    return min(1.0, tail / (1 << (n - 1)))


def paired_mcnemar(
    a: Sequence[MetricScore], b: Sequence[MetricScore], metric: str
) -> PairedMcNemar:
    """Exact two-sided McNemar test for one metric over shared decided cases.

    With repeats, a case passes when all decided repeats pass (matching `flipped_cases`).
    """
    key = metric_key(metric)
    cells_a, cells_b = _decided_cells(a), _decided_cells(b)
    both_pass = only_a = only_b = both_fail = 0
    for (case_id, m), in_a in cells_a.items():
        if m != key:
            continue
        in_b = cells_b.get((case_id, key))
        if in_b is None:
            continue
        ok_a = all(_passed(r) for r in in_a)
        ok_b = all(_passed(r) for r in in_b)
        if ok_a and ok_b:
            both_pass += 1
        elif ok_a:
            only_a += 1
        elif ok_b:
            only_b += 1
        else:
            both_fail += 1
    return PairedMcNemar(
        both_pass=both_pass,
        only_a=only_a,
        only_b=only_b,
        both_fail=both_fail,
        p_value=_mcnemar_p(only_a, only_b),
    )


# --------------------------------------------------------------------------- the report


def _number(value: float | None) -> str:
    return "–" if value is None else f"{value:.2f}"


def _rate(value: float | None) -> str:
    return "–" if value is None else f"{value:.0%}"


def _signed(value: float | None) -> str:
    # + 0.0 turns a rounded -0.00 into 0.00.
    return "–" if value is None else f"{round(value, 2) + 0.0:+.2f}"


def _points(value: float | None) -> str:
    return "–" if value is None else f"{round(100 * value) + 0:+d} pts"


def _critical(scores: Sequence[MetricScore]) -> str:
    found = case_severities(scores)
    count = sum(s is Severity.CRITICAL for s in found.values())
    return f"{count} of {len(found)} ({_rate(critical_error_rate(scores))})"


def _changed(a: RunMeta, b: RunMeta) -> list[str]:
    pairs = [
        ("Agent version", a.versions.get("agent_version"), b.versions.get("agent_version")),
        ("Prompt", a.prompt_hash[:8], b.prompt_hash[:8]),
        ("Code", _short(a, CODE), _short(b, CODE)),
        ("Git", a.git_sha[:8], b.git_sha[:8]),
    ]
    return [f"- {name}: {x} → {y}" for name, x, y in pairs if x != y] or ["Nothing recorded."]


def _severity_lines(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[str]:
    before, after = case_severities(a), case_severities(b)
    changed = [c for c in before if c in after and before[c] != after[c]]
    changed.sort(key=lambda c: (_rank(after[c]), _rank(before[c]), c))

    def name(severity: Severity | None) -> str:
        return severity.value if severity else "no failure"

    def lines(worse: bool) -> list[str]:
        return [
            f"- `{c}`: {name(before[c])} → {name(after[c])}"
            for c in changed
            if (_rank(after[c]) < _rank(before[c])) is worse
        ] or ["None."]

    return ["### Worse in B", "", *lines(True), "", "### Better in B", "", *lines(False)]


def _metric_lines(table: Sequence[MetricDelta]) -> list[str]:
    lines = [
        "| Metric | Mean A | Mean B | Change | Pass rate A | Pass rate B | Change "
        "| Passed/failed A | Passed/failed B | n/a A→B | Errors A→B |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for d in table:
        lines.append(
            f"| {d.metric} | {_number(d.a.mean)} | {_number(d.b.mean)} | {_signed(d.mean_change)} "
            f"| {_rate(d.a.pass_rate)} | {_rate(d.b.pass_rate)} | {_points(d.rate_change)} "
            f"| {d.a.passed}/{d.a.failed} | {d.b.passed}/{d.b.failed} "
            f"| {d.a.na}→{d.b.na} | {d.a.errors}→{d.b.errors} |"
        )
    return [
        *lines,
        "",
        _RATE_NOTE + " A metric that never passes or fails is observe-only or always n/a.",
    ]


def _flip_lines(flips: Sequence[Flip], *, worse: bool) -> list[str]:
    lines = []
    for f in flips:
        if f.worse is worse:
            lines.append(
                f"- **{f.severity.value if f.severity else 'failure'}** `{f.case_id}` {f.metric} "
                f"(A {f.a_passed}/{f.a_decided}, B {f.b_passed}/{f.b_decided})"
            )
    return lines or ["None."]


def _pass_hat_k_lines(
    a: Sequence[MetricScore], b: Sequence[MetricScore], meta_a: RunMeta, meta_b: RunMeta
) -> list[str]:
    if max(meta_a.repeats, meta_b.repeats) == 1:
        return ["One repeat per case, so there is no pass^k to show."]
    metrics: list[str | None] = [None, EXACT_MONEY, *_gated(a, b)]
    total = len({r.case_id for r in a})
    lines = [
        "| Metric | Run | " + " | ".join(f"k={k}" for k in _ks(meta_a, meta_b)) + " | Cases |",
        "|---|---|" + "---|" * (len(_ks(meta_a, meta_b)) + 1),
    ]
    for metric in dict.fromkeys(metrics):
        for label, rows, meta in (("A", a, meta_a), ("B", b, meta_b)):
            counted = len(repeat_results(rows, metric, meta.repeats))
            values = pass_hat_k(rows, metric, meta.repeats)
            cells = " | ".join(_rate(values.get(k)) for k in _ks(meta_a, meta_b))
            lines.append(
                f"| {metric or 'All gated metrics'} | {label} | {cells} | {counted} of {total} |"
            )
    return [
        *lines,
        "",
        "Cases = those with a pass or fail in every repeat. The others are left out.",
    ]


def _ks(a: RunMeta, b: RunMeta) -> range:
    return range(1, max(a.repeats, b.repeats) + 1)


def _gated(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[str]:
    return [m for m, rows in _by_metric([*a, *b]).items() if any(map(_decided, rows))]


def _p_value(value: float, pairs: int) -> str:
    if pairs == 0:
        return "–"
    return "<0.001" if value < 0.001 else f"{value:.3f}"


def _paired_lines(a: Sequence[MetricScore], b: Sequence[MetricScore]) -> list[str]:
    rows = [(m, res) for m in _gated(a, b) if (res := paired_mcnemar(a, b, m)).pairs > 0]
    if not rows:
        return ["No paired verdicts to compare."]
    lines = [
        "| Metric | Pairs | A only (pass→fail) | B only (fail→pass) | p |",
        "|---|---|---|---|---|",
    ]
    for metric, res in rows:
        lines.append(
            f"| {metric} | {res.pairs} | {res.only_a} | {res.only_b} "
            f"| {_p_value(res.p_value, res.pairs)} |"
        )
    return [
        *lines,
        "",
        "Exact two-sided McNemar test over shared decided cases (all decided repeats pass).",
    ]


def render_markdown(
    meta_a: RunMeta,
    scores_a: Sequence[MetricScore],
    meta_b: RunMeta,
    scores_b: Sequence[MetricScore],
) -> str:
    """The report, over the cases both runs have."""
    both, only_a, only_b = shared_cases(scores_a, scores_b)
    a = [r for r in scores_a if r.case_id in both]
    b = [r for r in scores_b if r.case_id in both]
    warnings = comparability_warnings(meta_a, meta_b) + score_warnings(a, b)
    flips = flipped_cases(a, b)
    lost = lost_verdicts(a, b)
    lines = [
        f"# Compare `{meta_a.run_id}` (A) with `{meta_b.run_id}` (B)",
        "",
        f"- **Set:** {meta_a.set_name}, {len(both)} cases in both runs",
    ]
    for label, only in (("A", only_a), ("B", only_b)):
        if only:
            names = ", ".join(f"`{c}`" for c in sorted(only))
            lines.append(f"- **Only in {label}** (left out, {len(only)}): {names}")
    lines += ["", "## Can they be compared?", ""]
    lines += [f"- ⚠️ {w}" for w in warnings] or ["No differences that affect the scores."]
    lines += ["", "## What changed", "", *_changed(meta_a, meta_b)]
    lines += ["", "## Critical error rate", ""]
    lines += [f"- **A:** {_critical(a)}", f"- **B:** {_critical(b)}"]
    lines += ["", "A case with nothing but errors isn't counted.", ""]
    lines += ["## pass^k", "", *_pass_hat_k_lines(a, b, meta_a, meta_b)]
    lines += ["", "## Paired comparison", "", *_paired_lines(a, b)]
    lines += ["", "## Flipped cases", "", "### Pass → fail", "", *_flip_lines(flips, worse=True)]
    lines += ["", "### Fail → pass", "", *_flip_lines(flips, worse=False)]
    lines += ["", "### Passed or failed in only one run", ""]
    lines += [
        f"- {metric}: {_names('only A', gone)}{_names('only B', new)}".rstrip("; ")
        for metric, (gone, new) in lost.items()
    ] or ["None."]
    lines += ["", "## Worst severity per case", "", *_severity_lines(a, b)]
    lines += ["", "## Metrics", "", *_metric_lines(metric_table(a, b))]
    return "\n".join(lines) + "\n"


def _names(label: str, cases: Sequence[str]) -> str:
    return f"{label}: {', '.join(f'`{c}`' for c in cases)}; " if cases else ""


# --------------------------------------------------------------------------- CLI


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.compare", description=__doc__)
    parser.add_argument("a", metavar="A", help="run id of the old run")
    parser.add_argument("b", metavar="B", help="run id of the new run")
    parser.add_argument("--out", type=Path, help="default: <results>/compare-<A>-vs-<B>.md")
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)
    try:
        meta_a, scores_a = load_run(args.results_dir, args.a)
        meta_b, scores_b = load_run(args.results_dir, args.b)
        if meta_a.set_name != meta_b.set_name:
            raise CannotCompare(f"different sets: {meta_a.set_name} and {meta_b.set_name}")
        if not shared_cases(scores_a, scores_b)[0]:
            raise CannotCompare("the runs have no case in common")
    except CannotCompare as e:
        print(f"can't compare: {e}", file=sys.stderr)
        return 2
    report = render_markdown(meta_a, scores_a, meta_b, scores_b)
    out = args.out or args.results_dir / f"compare-{args.a}-vs-{args.b}.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
