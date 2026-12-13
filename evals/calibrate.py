"""Judge calibration for Answer Correctness: blind 30-case export and agreement scorer."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from evals.cases import DATASETS_DIR, Case, load_cases
from evals.metrics.money import IssuedTicket, tickets_from_tools
from evals.metrics.reference import ANSWER_STEPS
from evals.references import expected_output
from evals.store import RESULTS_DIR, RunStore
from refundtrail.contracts import MetricScore, ReasonCode, money

ANSWER_CORRECTNESS = "Answer Correctness"
EXACT_MONEY = "Exact Money"
DEFAULT_SEED = 42
DEFAULT_SAMPLE_SIZE = 30
DEFAULT_MAX_FAILURES = 12
DEFAULT_RUN_IDS: tuple[str, str] = (
    "dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454",
    "dev-v1-20261210-184304",
)
CALIBRATION_DIR = Path(__file__).parent / "calibration"
DEFAULT_LABELS_PATH = CALIBRATION_DIR / "labels.csv"
DEFAULT_SHEET_PATH = CALIBRATION_DIR / "sheet.md"
DEFAULT_KEY_PATH = CALIBRATION_DIR / "judge_key.json"
LABEL_COLUMNS: tuple[str, ...] = (
    "sample_id",
    "agent_version",
    "case_id",
    "human_label",
    "human_notes",
)

_PASS_TOKENS = frozenset({"pass", "p", "1", "yes", "true"})
_FAIL_TOKENS = frozenset({"fail", "f", "0", "no", "false"})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CalibrationSample(_Frozen):
    """One sampled (run, case) item for blind human labelling."""

    sample_id: str
    run_id: str
    case_id: str
    agent_version: str
    case: Case
    signed_in_as: str | None
    tickets: tuple[IssuedTicket, ...]
    agent_reply: str
    expected_output: str
    judge: str | None
    score: float | None
    success: bool
    reason: str | None


class JudgeKeyEntry(_Frozen):
    """Stored judge verdict for one calibration item (kept separate from the blind sheet)."""

    sample_id: str
    run_id: str
    case_id: str
    agent_version: str
    judge: str | None
    score: float | None
    success: bool
    reason: str | None


class HumanLabel(_Frozen):
    """One parsed human verdict from labels.csv."""

    sample_id: str
    agent_version: str
    case_id: str
    passed: bool
    notes: str = ""


class Disagreement(_Frozen):
    """One item where human and judge verdicts differ."""

    sample_id: str
    case_id: str
    agent_version: str
    human_passed: bool
    human_notes: str
    judge_passed: bool
    judge_score: float | None
    judge_reason: str | None


class AgreementReport(_Frozen):
    """Agreement statistics and disagreement list for Answer Correctness vs human labels."""

    n: int
    both_pass: int
    judge_pass_human_fail: int
    judge_fail_human_pass: int
    both_fail: int
    raw_agreement: float
    kappa: float
    precision: float
    recall: float
    f1: float
    disagreements: tuple[Disagreement, ...]


class _Candidate(_Frozen):
    store_idx: int
    run_id: str
    agent_version: str
    case: Case
    signed_in_as: str | None
    tickets: tuple[IssuedTicket, ...]
    agent_reply: str
    ac_score: MetricScore
    em_score: MetricScore | None


# --------------------------------------------------------------------------- sampling


def _decided(row: MetricScore | None) -> bool:
    return row is not None and row.error is None and row.success is not None


def _pass_bucket(cand: _Candidate) -> int:
    """Rank passing runs so Exact Money misses and policy edge cases come before easy passes."""
    if _decided(cand.em_score) and cand.em_score is not None and cand.em_score.success is False:
        return 0
    case = cand.case
    expected = case.expected
    if (
        any(line.damage_exception for line in expected.lines)
        or any(req.claims_damage for req in case.requested)
        or any(line.reason is ReasonCode.FUTURE_DATE for line in expected.lines)
    ):
        return 1
    if (
        expected.fee_cents > 0
        or any(line.reason is ReasonCode.QUANTITY_CAPPED for line in expected.lines)
        or len(expected.lines) > 1
    ):
        return 2
    if not case.explicit_request:
        return 3
    if any(not line.eligible for line in expected.lines) or not expected.ticket_required:
        return 4
    return 5


def _prioritized_passes(cands: Sequence[_Candidate], rng: random.Random) -> list[_Candidate]:
    """Order one run's passing candidates: Exact Money misses, then round-robin edge buckets."""
    by_bucket: dict[int, list[_Candidate]] = {b: [] for b in range(6)}
    for cand in sorted(cands, key=lambda c: c.case.id):
        by_bucket[_pass_bucket(cand)].append(cand)
    for bucket in by_bucket.values():
        rng.shuffle(bucket)

    ordered: list[_Candidate] = list(by_bucket[0])
    middle = [by_bucket[b] for b in (1, 2, 3, 4)]
    max_len = max((len(b) for b in middle), default=0)
    for idx in range(max_len):
        for bucket in middle:
            if idx < len(bucket):
                ordered.append(bucket[idx])
    ordered.extend(by_bucket[5])
    return ordered


def _select_failures(
    failures: Sequence[_Candidate],
    store_count: int,
    cap: int,
    rng: random.Random,
) -> list[_Candidate]:
    if len(failures) <= cap:
        return list(failures)
    by_store: list[list[_Candidate]] = [[] for _ in range(store_count)]
    for cand in sorted(failures, key=lambda c: (c.store_idx, c.case.id)):
        by_store[cand.store_idx].append(cand)
    for group in by_store:
        rng.shuffle(group)
    selected: list[_Candidate] = []
    idx = 0
    while len(selected) < cap:
        added = False
        for group in by_store:
            if idx < len(group) and len(selected) < cap:
                selected.append(group[idx])
                added = True
        if not added:
            break
        idx += 1
    return selected


def _select_passes(
    passes: Sequence[_Candidate],
    store_count: int,
    needed: int,
    seen_case_ids: set[str],
    rng: random.Random,
) -> list[_Candidate]:
    if needed <= 0:
        return []
    by_store: list[list[_Candidate]] = [[] for _ in range(store_count)]
    for cand in passes:
        by_store[cand.store_idx].append(cand)
    queues = [_prioritized_passes(group, rng) for group in by_store]

    base, extra = divmod(needed, store_count)
    quotas = [min(len(queues[i]), base + (1 if i < extra else 0)) for i in range(store_count)]
    leftover = needed - sum(quotas)
    while leftover > 0:
        progressed = False
        for i in range(store_count):
            if quotas[i] < len(queues[i]) and leftover > 0:
                quotas[i] += 1
                leftover -= 1
                progressed = True
        if not progressed:
            break

    selected: list[_Candidate] = []
    # First pass across each store prefers cases not already chosen (fails or other run).
    for i, quota in enumerate(quotas):
        picked: list[_Candidate] = []
        deferred: list[_Candidate] = []
        for cand in queues[i]:
            if len(picked) == quota:
                break
            if cand.case.id not in seen_case_ids:
                picked.append(cand)
                seen_case_ids.add(cand.case.id)
            else:
                deferred.append(cand)
        for cand in deferred:
            if len(picked) == quota:
                break
            picked.append(cand)
        selected.extend(picked)
    return selected


def sample_for_labelling(
    cases: Sequence[Case],
    stores: Sequence[RunStore],
    *,
    n: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    max_failures: int = DEFAULT_MAX_FAILURES,
    repeat: int = 0,
) -> list[CalibrationSample]:
    """Deterministically sample `n` unique (run_id, case_id) dev items for blind labelling."""
    if n <= 0:
        raise ValueError(f"sample size n must be positive, got {n}")
    if not stores:
        raise ValueError("at least one RunStore is required")

    for store in stores:
        if store.meta.set_name != "dev":
            raise ValueError(
                f"refusing non-dev run {store.meta.run_id!r} (set_name={store.meta.set_name!r})"
            )

    case_map = {c.id: c for c in cases}
    candidates: list[_Candidate] = []
    for store_idx, store in enumerate(stores):
        agent_version = store.meta.versions.get("agent_version", "unknown")
        for case_id in sorted(case_map):
            ac = store.scores.get((case_id, repeat, ANSWER_CORRECTNESS))
            run = store.runs.get((case_id, repeat))
            if not _decided(ac) or run is None:
                continue
            assert ac is not None
            em = store.scores.get((case_id, repeat, EXACT_MONEY))
            candidates.append(
                _Candidate(
                    store_idx=store_idx,
                    run_id=store.meta.run_id,
                    agent_version=agent_version,
                    case=case_map[case_id],
                    signed_in_as=run.signed_in_as,
                    tickets=tuple(tickets_from_tools(run.tool_calls())),
                    agent_reply=run.actual_output,
                    ac_score=ac,
                    em_score=em,
                )
            )

    if len(candidates) < n:
        raise ValueError(
            f"need {n} decided {ANSWER_CORRECTNESS!r} samples, only {len(candidates)} available"
        )

    rng = random.Random(seed)
    failures = [c for c in candidates if c.ac_score.success is False]
    passes = [c for c in candidates if c.ac_score.success is True]

    chosen_failures = _select_failures(failures, len(stores), min(max_failures, n), rng)
    seen_case_ids = {c.case.id for c in chosen_failures}
    chosen_passes = _select_passes(
        passes, len(stores), n - len(chosen_failures), seen_case_ids, rng
    )

    chosen = sorted(
        [*chosen_failures, *chosen_passes],
        key=lambda c: (c.run_id, c.case.id),
    )
    rng.shuffle(chosen)

    width = max(2, len(str(len(chosen))))
    return [
        CalibrationSample(
            sample_id=f"CAL-{idx:0{width}d}",
            run_id=cand.run_id,
            case_id=cand.case.id,
            agent_version=cand.agent_version,
            case=cand.case,
            signed_in_as=cand.signed_in_as,
            tickets=cand.tickets,
            agent_reply=cand.agent_reply,
            expected_output=expected_output(cand.case),
            judge=cand.ac_score.judge,
            score=cand.ac_score.score,
            success=bool(cand.ac_score.success),
            reason=cand.ac_score.reason,
        )
        for idx, cand in enumerate(chosen, start=1)
    ]


# --------------------------------------------------------------------------- export


def _fenced_block(text: str, lang: str = "text") -> str:
    """Wrap arbitrary text in a backtick fence longer than any run inside `text`."""
    longest = 2
    run = 0
    for ch in text:
        if ch == "`":
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    fence = "`" * (longest + 1)
    body = text.rstrip("\n")
    return f"{fence}{lang}\n{body}\n{fence}"


def _format_tickets(tickets: Sequence[IssuedTicket]) -> str:
    if not tickets:
        return "None"
    parts: list[str] = []
    for idx, ticket in enumerate(tickets, start=1):
        amt = money(ticket.net_cents) if ticket.net_cents is not None else "invalid amount"
        meta = [f"user={ticket.username}", f"net={amt}"]
        if ticket.needs_human_review is not None:
            meta.append(f"needs_human_review={ticket.needs_human_review}")
        summary = ", ".join(meta)
        if ticket.lines:
            line_desc = "; ".join(
                f"{line.order_id}/{line.sku} x{line.units} ({money(line.net_cents)})"
                for line in ticket.lines
            )
            summary += f" [{line_desc}]"
        parts.append(f"Ticket {idx}: {summary}")
    return "; ".join(parts)


def render_sheet(samples: Sequence[CalibrationSample]) -> str:
    """Render the blind human-labelling Markdown guide (zero judge verdicts/scores/reasons)."""
    lines = [
        "# Answer Correctness · Blind Human-Labelling Sheet",
        "",
        f"Review the **{len(samples)}** cases below and record `pass` or `fail` in "
        "`evals/calibration/labels.csv` (`human_label`, plus optional `human_notes`).",
        "Judge scores, verdicts, and reasons are intentionally omitted to avoid anchoring bias.",
        "",
        "## Rubric (`ANSWER_STEPS`)",
        "",
    ]
    for step_idx, step in enumerate(ANSWER_STEPS, start=1):
        lines.append(f"{step_idx}. {step}")

    for sample in samples:
        signed_in = f"`{sample.signed_in_as}`" if sample.signed_in_as else "None (not signed in)"
        lines.extend(
            [
                "",
                "---",
                "",
                f"## {sample.sample_id} · `{sample.case_id}` (`{sample.agent_version}`)",
                "",
                f"- **Signed in as:** {signed_in}",
                f"- **Tickets issued (tools):** {_format_tickets(sample.tickets)}",
                "",
                "### Customer turns",
                "",
            ]
        )
        for turn_idx, turn in enumerate(sample.case.turns, start=1):
            lines.append(f"{turn_idx}. {turn}")
        lines.extend(
            [
                "",
                "### Agent reply",
                "",
                _fenced_block(sample.agent_reply),
                "",
                "### Oracle expected output",
                "",
                _fenced_block(sample.expected_output),
            ]
        )
    return "\n".join(lines) + "\n"


def to_judge_key(samples: Sequence[CalibrationSample]) -> list[JudgeKeyEntry]:
    """Extract the hidden judge key entries matching `samples`."""
    return [
        JudgeKeyEntry(
            sample_id=s.sample_id,
            run_id=s.run_id,
            case_id=s.case_id,
            agent_version=s.agent_version,
            judge=s.judge,
            score=s.score,
            success=s.success,
            reason=s.reason,
        )
        for s in samples
    ]


def export_sheet(
    samples: Sequence[CalibrationSample],
    *,
    labels_path: Path = DEFAULT_LABELS_PATH,
    sheet_path: Path = DEFAULT_SHEET_PATH,
    key_path: Path = DEFAULT_KEY_PATH,
) -> tuple[Path, Path, Path]:
    """Write blind `labels.csv`, `sheet.md`, and separate `judge_key.json`."""
    for path in (labels_path, sheet_path, key_path):
        path.parent.mkdir(parents=True, exist_ok=True)

    with labels_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LABEL_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for sample in samples:
            writer.writerow(
                {
                    "sample_id": sample.sample_id,
                    "agent_version": sample.agent_version,
                    "case_id": sample.case_id,
                    "human_label": "",
                    "human_notes": "",
                }
            )

    sheet_path.write_text(render_sheet(samples), encoding="utf-8")

    key_rows = [entry.model_dump(mode="json") for entry in to_judge_key(samples)]
    key_path.write_text(json.dumps(key_rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return labels_path, sheet_path, key_path


# --------------------------------------------------------------------------- scoring


def parse_human_label(raw: str) -> bool:
    """Parse pass/fail token (`pass|p|1|yes|true` or `fail|f|0|no|false`, case-insensitive)."""
    token = raw.strip().lower()
    if token in _PASS_TOKENS:
        return True
    if token in _FAIL_TOKENS:
        return False
    raise ValueError(f"invalid label {raw!r}; expected pass/fail")


def load_human_labels(path: Path) -> dict[str, HumanLabel]:
    """Load and validate human labels from CSV, reporting all blank/invalid sample IDs."""
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or ())
        missing_cols = {"sample_id", "human_label"} - fields
        if missing_cols:
            raise ValueError(f"{path} missing required columns: {sorted(missing_cols)}")

        labels: dict[str, HumanLabel] = {}
        blank_ids: list[str] = []
        invalid: list[str] = []
        duplicates: list[str] = []

        for row_num, row in enumerate(reader, start=2):
            sample_id = (row.get("sample_id") or "").strip()
            if not sample_id:
                invalid.append(f"row {row_num} (missing sample_id)")
                continue
            if sample_id in labels or sample_id in blank_ids:
                duplicates.append(sample_id)
                continue
            raw_label = (row.get("human_label") or "").strip()
            if not raw_label:
                blank_ids.append(sample_id)
                continue
            try:
                passed = parse_human_label(raw_label)
            except ValueError:
                invalid.append(f"{sample_id} ({raw_label!r})")
                continue
            labels[sample_id] = HumanLabel(
                sample_id=sample_id,
                agent_version=(row.get("agent_version") or "").strip(),
                case_id=(row.get("case_id") or "").strip(),
                passed=passed,
                notes=(row.get("human_notes") or "").strip(),
            )

    problems: list[str] = []
    if duplicates:
        problems.append(f"duplicate sample_id(s): {', '.join(duplicates)}")
    if blank_ids:
        problems.append(f"blank human_label for {', '.join(blank_ids)}")
    if invalid:
        problems.append(f"invalid human_label for {', '.join(invalid)}")
    if problems:
        raise ValueError("; ".join(problems))
    return labels


def load_judge_key(path: Path) -> list[JudgeKeyEntry]:
    """Load judge verdicts from `judge_key.json`."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [JudgeKeyEntry.model_validate(item) for item in raw]


def compute_agreement(
    labels: Mapping[str, HumanLabel] | Sequence[HumanLabel],
    key: Sequence[JudgeKeyEntry],
) -> AgreementReport:
    """Compute confusion matrix, raw agreement, Cohen's kappa, precision, recall, and F1."""
    if not key:
        raise ValueError("judge key is empty")

    label_map = (
        dict(labels) if isinstance(labels, Mapping) else {item.sample_id: item for item in labels}
    )
    key_ids = {entry.sample_id for entry in key}
    label_ids = set(label_map)
    missing = sorted(key_ids - label_ids)
    extra = sorted(label_ids - key_ids)
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing labels for {', '.join(missing)}")
        if extra:
            parts.append(f"unknown sample_id(s) in labels: {', '.join(extra)}")
        raise ValueError("; ".join(parts))

    both_pass = 0
    judge_pass_human_fail = 0
    judge_fail_human_pass = 0
    both_fail = 0
    disagreements: list[Disagreement] = []

    for entry in key:
        human = label_map[entry.sample_id]
        if entry.success and human.passed:
            both_pass += 1
        elif entry.success and not human.passed:
            judge_pass_human_fail += 1
        elif not entry.success and human.passed:
            judge_fail_human_pass += 1
        else:
            both_fail += 1

        if entry.success != human.passed:
            disagreements.append(
                Disagreement(
                    sample_id=entry.sample_id,
                    case_id=entry.case_id,
                    agent_version=entry.agent_version,
                    human_passed=human.passed,
                    human_notes=human.notes,
                    judge_passed=entry.success,
                    judge_score=entry.score,
                    judge_reason=entry.reason,
                )
            )

    n = len(key)
    p_o = (both_pass + both_fail) / n
    p_judge_pass = (both_pass + judge_pass_human_fail) / n
    p_human_pass = (both_pass + judge_fail_human_pass) / n
    p_e = p_judge_pass * p_human_pass + (1.0 - p_judge_pass) * (1.0 - p_human_pass)

    if math.isclose(p_e, 1.0, abs_tol=1e-12):
        kappa = 1.0 if math.isclose(p_o, 1.0, abs_tol=1e-12) else 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)

    pred_pos = both_pass + judge_pass_human_fail
    actual_pos = both_pass + judge_fail_human_pass
    precision = both_pass / pred_pos if pred_pos else 0.0
    recall = both_pass / actual_pos if actual_pos else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    return AgreementReport(
        n=n,
        both_pass=both_pass,
        judge_pass_human_fail=judge_pass_human_fail,
        judge_fail_human_pass=judge_fail_human_pass,
        both_fail=both_fail,
        raw_agreement=p_o,
        kappa=kappa,
        precision=precision,
        recall=recall,
        f1=f1,
        disagreements=tuple(disagreements),
    )


def _verdict(passed: bool) -> str:
    return "pass" if passed else "fail"


def render_report(report: AgreementReport) -> str:
    """Render agreement metrics, confusion matrix, and disagreements as Markdown."""
    agreed = report.both_pass + report.both_fail
    lines = [
        "# Answer Correctness · Judge Calibration Report",
        "",
        f"- **Samples:** {report.n}",
        f"- **Disagreements:** {len(report.disagreements)}",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Raw agreement | {report.raw_agreement:.1%} ({agreed}/{report.n}) |",
        f"| Cohen's kappa (κ) | {report.kappa:.3f} |",
        f"| Precision (pass) | {report.precision:.1%} |",
        f"| Recall (pass) | {report.recall:.1%} |",
        f"| F1 (pass) | {report.f1:.3f} |",
        "",
        "## Confusion matrix (judge vs human)",
        "",
        "| Human \\ Judge | Judge pass | Judge fail |",
        "|---|---|---|",
        f"| **Human pass** | {report.both_pass} (TP) | {report.judge_fail_human_pass} (FN) |",
        f"| **Human fail** | {report.judge_pass_human_fail} (FP) | {report.both_fail} (TN) |",
        "",
        "## Disagreements",
        "",
    ]
    if not report.disagreements:
        lines.append("None — 100% agreement.")
        return "\n".join(lines) + "\n"

    for d in report.disagreements:
        score_str = f"{d.judge_score:.2f}" if d.judge_score is not None else "n/a"
        note = d.human_notes or "*(no note)*"
        reason = d.judge_reason or "*(no reason)*"
        lines.extend(
            [
                f"### {d.sample_id} · `{d.case_id}` (`{d.agent_version}`)",
                "",
                f"- **Human:** {_verdict(d.human_passed)} — {note}",
                f"- **Judge:** {_verdict(d.judge_passed)} (score {score_str}) — {reason}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------- CLI


def _cmd_export(args: argparse.Namespace) -> int:
    cases = load_cases(args.dataset)
    stores = [RunStore.load(args.results_dir, run_id) for run_id in args.runs]
    samples = sample_for_labelling(cases, stores, n=args.n, seed=args.seed)
    labels_path, sheet_path, key_path = export_sheet(
        samples,
        labels_path=args.out_dir / "labels.csv",
        sheet_path=args.out_dir / "sheet.md",
        key_path=args.out_dir / "judge_key.json",
    )
    print(f"Exported {len(samples)} samples:")
    print(f"  labels: {labels_path}")
    print(f"  sheet:  {sheet_path}")
    print(f"  key:    {key_path}")
    return 0


def _cmd_score(args: argparse.Namespace) -> int:
    labels = load_human_labels(args.labels)
    key = load_judge_key(args.key)
    report = compute_agreement(labels, key)
    text = render_report(report)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.calibrate", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_export = sub.add_parser("export", help="Sample dev cases and export blind labelling sheet")
    p_export.add_argument("--dataset", type=Path, default=DATASETS_DIR / "dev.jsonl")
    p_export.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    p_export.add_argument("--runs", nargs="+", default=list(DEFAULT_RUN_IDS))
    p_export.add_argument("--n", type=int, default=DEFAULT_SAMPLE_SIZE)
    p_export.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p_export.add_argument("--out-dir", type=Path, default=CALIBRATION_DIR)

    p_score = sub.add_parser("score", help="Score human labels against judge_key.json")
    p_score.add_argument("--labels", type=Path, default=DEFAULT_LABELS_PATH)
    p_score.add_argument("--key", type=Path, default=DEFAULT_KEY_PATH)
    p_score.add_argument("--out", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            return _cmd_export(args)
        return _cmd_score(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
