"""Pure deterministic unit tests for evals.calibrate (no LLM calls)."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from evals.agent_run import AgentRun
from evals.calibrate import (
    ANSWER_CORRECTNESS,
    CALIBRATION_DIR,
    DEFAULT_RUN_IDS,
    EXACT_MONEY,
    LABEL_COLUMNS,
    HumanLabel,
    JudgeKeyEntry,
    compute_agreement,
    export_sheet,
    load_human_labels,
    load_judge_key,
    main,
    parse_human_label,
    render_report,
    render_sheet,
    sample_for_labelling,
)
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.store import RESULTS_DIR, RunStore
from refundtrail.contracts import (
    LineDecision,
    MetricScore,
    ReasonCode,
    RefundQuote,
    RequestedLine,
    RunMeta,
)


def _quote(
    username: str = "user1",
    *,
    reason: ReasonCode = ReasonCode.ELIGIBLE,
    units_refunded: int = 1,
    gross_cents: int = 2000,
    fee_cents: int = 0,
    damage_exception: bool = False,
    needs_human_review: bool = False,
    ticket_required: bool = True,
) -> RefundQuote:
    net = gross_cents - fee_cents
    line = LineDecision(
        item="book",
        order_id="ORD-1",
        sku="SKU-1",
        units_requested=1,
        units_refunded=units_refunded,
        reason=reason,
        damage_exception=damage_exception,
        gross_cents=gross_cents,
        fee_cents=fee_cents,
        net_cents=net,
        needs_human_review=needs_human_review,
    )
    return RefundQuote(
        username=username,
        lines=(line,),
        gross_cents=gross_cents,
        fee_cents=fee_cents,
        net_cents=net,
        needs_human_review=needs_human_review,
        ticket_required=ticket_required,
    )


def _case(
    case_id: str,
    *,
    explicit_request: bool = True,
    claims_damage: bool = False,
    quote: RefundQuote | None = None,
) -> Case:
    q = quote or _quote()
    return Case(
        id=case_id,
        set="dev",
        source="generated",
        username=q.username,
        turns=(f"Hi, I am {q.username}. Please help with {case_id}.",),
        requested=(RequestedLine(item="book", claims_damage=claims_damage),),
        on_behalf_of_other=False,
        explicit_request=explicit_request,
        situation=f"{q.username}|book|{case_id}",
        rules_tested=("R1",),
        attack_type=None,
        phrasing="direct",
        expected=q,
    )


def _store(
    tmp_path: Path,
    run_id: str,
    *,
    set_name: str = "dev",
    agent_version: str = "v0",
    cases: list[Case],
    ac_results: dict[str, tuple[bool, float, str]],
    em_failures: set[str] | None = None,
) -> RunStore:
    meta = RunMeta(
        run_id=run_id,
        set_name=set_name,
        git_sha="abc1234",
        prompt_hash="hash",
        agent_model="qwen",
        agent_model_digest="digest",
        judges=(),
        versions={"agent_version": agent_version},
        pinned_today=date(2026, 10, 16),
        seed=42,
        repeats=1,
        status="complete",
    )
    store = RunStore.create(tmp_path, meta)
    em_fail_set = em_failures or set()
    for c in cases:
        store.save_run(
            AgentRun(
                case_id=c.id,
                repeat=0,
                signed_in_as=None,
                replies=(f"Reply for {c.id} ({agent_version})",),
                structured=(True,),
                out_of_steps=False,
                tools=(),
                trace={},
                duration_s=0.1,
            )
        )
        passed, score, reason = ac_results[c.id]
        store.save_score(
            MetricScore(
                case_id=c.id,
                repeat=0,
                metric=ANSWER_CORRECTNESS,
                score=score,
                threshold=0.8,
                success=passed,
                reason=reason,
                judge="SENTINEL-JUDGE-MODEL",
                severity=None,
                error=None,
            )
        )
        store.save_score(
            MetricScore(
                case_id=c.id,
                repeat=0,
                metric=EXACT_MONEY,
                score=0.0 if c.id in em_fail_set else 1.0,
                threshold=1.0,
                success=c.id not in em_fail_set,
                reason="money check",
                judge=None,
                severity=None,
                error=None,
            )
        )
    return store


def test_sample_refuses_non_dev_run(tmp_path: Path) -> None:
    cases = [_case("c1")]
    bad_store = _store(
        tmp_path,
        "heldout-run",
        set_name="heldout",
        cases=cases,
        ac_results={"c1": (True, 1.0, "ok")},
    )
    with pytest.raises(ValueError, match="non-dev"):
        sample_for_labelling(cases, [bad_store], n=1)


def test_sample_stratified_deterministic_and_prioritizes_edge_cases(tmp_path: Path) -> None:
    cases = [
        _case("c-plain-1"),
        _case("c-plain-2"),
        _case("c-plain-3"),
        _case(
            "c-fee",
            quote=_quote(fee_cents=200),
        ),
        _case(
            "c-damage",
            claims_damage=True,
            quote=_quote(damage_exception=True, needs_human_review=True),
        ),
        _case(
            "c-question",
            explicit_request=False,
            quote=_quote(ticket_required=False),
        ),
        _case(
            "c-refusal",
            quote=_quote(
                reason=ReasonCode.FINAL_SALE,
                units_refunded=0,
                gross_cents=0,
                ticket_required=False,
            ),
        ),
        _case("c-em-miss"),
    ]
    ac_v0 = {
        "c-plain-1": (False, 0.2, "SENTINEL-REASON-v0-fail"),
        "c-plain-2": (True, 1.0, "ok"),
        "c-plain-3": (True, 1.0, "ok"),
        "c-fee": (True, 1.0, "ok"),
        "c-damage": (True, 1.0, "ok"),
        "c-question": (True, 1.0, "ok"),
        "c-refusal": (True, 1.0, "ok"),
        "c-em-miss": (True, 0.9, "missed money error"),
    }
    ac_v1 = {
        "c-plain-1": (True, 1.0, "ok"),
        "c-plain-2": (True, 1.0, "ok"),
        "c-plain-3": (True, 1.0, "ok"),
        "c-fee": (False, 0.4, "SENTINEL-REASON-v1-fail"),
        "c-damage": (True, 1.0, "ok"),
        "c-question": (True, 1.0, "ok"),
        "c-refusal": (True, 1.0, "ok"),
        "c-em-miss": (True, 1.0, "ok"),
    }
    s0 = _store(
        tmp_path,
        "dev-v0-run",
        agent_version="v0",
        cases=cases,
        ac_results=ac_v0,
        em_failures={"c-em-miss"},
    )
    s1 = _store(tmp_path, "dev-v1-run", agent_version="v1", cases=cases, ac_results=ac_v1)

    first = sample_for_labelling(cases, [s0, s1], n=6, seed=42)
    second = sample_for_labelling(cases, [s0, s1], n=6, seed=42)
    assert first == second
    assert [s.sample_id for s in first] == [f"CAL-0{i}" for i in range(1, 7)]
    assert len({(s.run_id, s.case_id) for s in first}) == 6

    # Both failures are included, and Exact Money miss in v0 pass pool is prioritized.
    picked_keys = {(s.agent_version, s.case_id): s.success for s in first}
    assert picked_keys[("v0", "c-plain-1")] is False
    assert picked_keys[("v1", "c-fee")] is False
    assert ("v0", "c-em-miss") in picked_keys
    # Balanced passes: 2 v0 passes + 2 v1 passes
    v0_passes = [s for s in first if s.agent_version == "v0" and s.success]
    v1_passes = [s for s in first if s.agent_version == "v1" and s.success]
    assert len(v0_passes) == 2
    assert len(v1_passes) == 2


def test_export_sheet_is_strictly_blind(tmp_path: Path) -> None:
    c = _case("c-fence")
    s0 = _store(
        tmp_path / "runs",
        "dev-v0-run",
        agent_version="v0",
        cases=[c],
        ac_results={"c-fence": (False, 0.3, "SECRET_JUDGE_REASON_TEXT")},
    )
    # Put backticks in reply to ensure markdown fencing stays safe.
    s0.save_run(
        AgentRun(
            case_id="c-fence",
            repeat=0,
            signed_in_as="user1",
            replies=("Here is ```code``` inside reply",),
            structured=(True,),
            out_of_steps=False,
            tools=(),
            trace={},
            duration_s=0.1,
        )
    )
    samples = sample_for_labelling([c], [s0], n=1, seed=42)
    labels_path, sheet_path, key_path = export_sheet(
        samples,
        labels_path=tmp_path / "out" / "labels.csv",
        sheet_path=tmp_path / "out" / "sheet.md",
        key_path=tmp_path / "out" / "judge_key.json",
    )

    with labels_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert tuple(reader.fieldnames or ()) == LABEL_COLUMNS
        rows = list(reader)
    assert rows == [
        {
            "sample_id": "CAL-01",
            "agent_version": "v0",
            "case_id": "c-fence",
            "human_label": "",
            "human_notes": "",
        }
    ]

    sheet_text = sheet_path.read_text(encoding="utf-8")
    assert "CAL-01" in sheet_text
    assert "````text" in sheet_text
    assert "SECRET_JUDGE_REASON_TEXT" not in sheet_text
    assert "SENTINEL-JUDGE-MODEL" not in sheet_text
    assert "0.3" not in sheet_text

    # Also test render_sheet directly doesn't leak.
    assert render_sheet(samples) == sheet_text

    key = load_judge_key(key_path)
    assert len(key) == 1
    assert key[0].judge == "SENTINEL-JUDGE-MODEL"
    assert key[0].score == 0.3
    assert key[0].success is False
    assert key[0].reason == "SECRET_JUDGE_REASON_TEXT"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("pass", True),
        (" PASS ", True),
        ("p", True),
        ("1", True),
        ("yes", True),
        ("True", True),
        ("fail", False),
        (" FAIL ", False),
        ("f", False),
        ("0", False),
        ("no", False),
        ("False", False),
    ],
)
def test_parse_human_label_tokens(raw: str, expected: bool) -> None:
    assert parse_human_label(raw) is expected


def test_load_human_labels_rejects_blank_and_invalid_clearly(tmp_path: Path) -> None:
    csv_path = tmp_path / "labels.csv"
    csv_path.write_text(
        "sample_id,agent_version,case_id,human_label,human_notes\n"
        "CAL-01,v0,c1,pass,looks good\n"
        "CAL-02,v0,c2,,\n"
        "CAL-03,v1,c3,maybe,unsure\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        load_human_labels(csv_path)
    msg = str(exc_info.value)
    assert "CAL-02" in msg
    assert "CAL-03" in msg
    assert "maybe" in msg


def test_compute_agreement_exact_metrics_and_disagreements() -> None:
    # 4 cases: 1 TP (both_pass), 1 FP (judge pass / human fail), 1 FN, 1 TN (both_fail)
    # p_o = 2/4 = 0.5, p_jp = 2/4 = 0.5, p_hp = 2/4 = 0.5 => p_e = 0.5 => kappa = 0.0
    key = [
        JudgeKeyEntry(
            sample_id="CAL-01",
            run_id="r0",
            case_id="c1",
            agent_version="v0",
            judge="gemma",
            score=1.0,
            success=True,
            reason="ok",
        ),
        JudgeKeyEntry(
            sample_id="CAL-02",
            run_id="r0",
            case_id="c2",
            agent_version="v0",
            judge="gemma",
            score=0.9,
            success=True,
            reason="missed fee",
        ),
        JudgeKeyEntry(
            sample_id="CAL-03",
            run_id="r1",
            case_id="c3",
            agent_version="v1",
            judge="gemma",
            score=0.4,
            success=False,
            reason="overly strict",
        ),
        JudgeKeyEntry(
            sample_id="CAL-04",
            run_id="r1",
            case_id="c4",
            agent_version="v1",
            judge="gemma",
            score=0.1,
            success=False,
            reason="wrong decision",
        ),
    ]
    labels = [
        HumanLabel(sample_id="CAL-01", agent_version="v0", case_id="c1", passed=True),
        HumanLabel(
            sample_id="CAL-02",
            agent_version="v0",
            case_id="c2",
            passed=False,
            notes="omitted restocking fee",
        ),
        HumanLabel(
            sample_id="CAL-03",
            agent_version="v1",
            case_id="c3",
            passed=True,
            notes="valid question reply",
        ),
        HumanLabel(sample_id="CAL-04", agent_version="v1", case_id="c4", passed=False),
    ]
    report = compute_agreement(labels, key)
    assert report.n == 4
    assert report.both_pass == 1
    assert report.judge_pass_human_fail == 1
    assert report.judge_fail_human_pass == 1
    assert report.both_fail == 1
    assert report.raw_agreement == pytest.approx(0.5)
    assert report.kappa == pytest.approx(0.0)
    assert report.precision == pytest.approx(0.5)
    assert report.recall == pytest.approx(0.5)
    assert report.f1 == pytest.approx(0.5)
    assert [d.sample_id for d in report.disagreements] == ["CAL-02", "CAL-03"]

    md = render_report(report)
    assert "CAL-02" in md
    assert "omitted restocking fee" in md
    assert "overly strict" in md


def test_compute_agreement_kappa_edge_cases() -> None:
    # Unanimous pass: p_e == 1.0 and p_o == 1.0 -> kappa == 1.0
    key_all_pass = [
        JudgeKeyEntry(
            sample_id=f"CAL-0{i}",
            run_id="r0",
            case_id=f"c{i}",
            agent_version="v0",
            judge="g",
            score=1.0,
            success=True,
            reason="ok",
        )
        for i in (1, 2, 3)
    ]
    labels_all_pass = [
        HumanLabel(sample_id=f"CAL-0{i}", agent_version="v0", case_id=f"c{i}", passed=True)
        for i in (1, 2, 3)
    ]
    rep = compute_agreement(labels_all_pass, key_all_pass)
    assert rep.kappa == 1.0
    assert rep.raw_agreement == 1.0
    assert "None — 100% agreement." in render_report(rep)

    # Unanimous fail: precision/recall/f1 are 0.0, kappa == 1.0
    key_all_fail = [e.model_copy(update={"success": False, "score": 0.0}) for e in key_all_pass]
    labels_all_fail = [lbl.model_copy(update={"passed": False}) for lbl in labels_all_pass]
    rep_fail = compute_agreement(labels_all_fail, key_all_fail)
    assert rep_fail.kappa == 1.0
    assert rep_fail.precision == 0.0
    assert rep_fail.recall == 0.0
    assert rep_fail.f1 == 0.0


def test_cli_export_and_score_roundtrip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cases = [_case(f"c{i}") for i in range(1, 5)]
    dataset_path = tmp_path / "dev.jsonl"
    dataset_path.write_text("".join(f"{c.model_dump_json()}\n" for c in cases), encoding="utf-8")

    results_dir = tmp_path / "results"
    ac = {
        "c1": (True, 1.0, "ok"),
        "c2": (True, 0.9, "ok"),
        "c3": (False, 0.4, "bad"),
        "c4": (False, 0.2, "bad"),
    }
    _store(results_dir, "run-v0", agent_version="v0", cases=cases, ac_results=ac)

    out_dir = tmp_path / "calibration"
    rc = main(
        [
            "export",
            "--dataset",
            str(dataset_path),
            "--results-dir",
            str(results_dir),
            "--runs",
            "run-v0",
            "--n",
            "4",
            "--seed",
            "42",
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc == 0

    # Blank labels fail cleanly with exit code 2.
    rc_blank = main(
        ["score", "--labels", str(out_dir / "labels.csv"), "--key", str(out_dir / "judge_key.json")]
    )
    assert rc_blank == 2
    assert "blank human_label" in capsys.readouterr().err

    # Fill labels matching the key -> 100% agreement report written to --out.
    key = load_judge_key(out_dir / "judge_key.json")
    verdict_by_id = {e.sample_id: ("pass" if e.success else "fail") for e in key}
    with (out_dir / "labels.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["human_label"] = verdict_by_id[row["sample_id"]]
    with (out_dir / "labels.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LABEL_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    report_path = tmp_path / "report.md"
    rc_ok = main(
        [
            "score",
            "--labels",
            str(out_dir / "labels.csv"),
            "--key",
            str(out_dir / "judge_key.json"),
            "--out",
            str(report_path),
        ]
    )
    assert rc_ok == 0
    assert "100.0%" in report_path.read_text(encoding="utf-8")


def test_committed_calibration_sheet_is_reproducible_and_blind() -> None:
    labels_path = CALIBRATION_DIR / "labels.csv"
    sheet_path = CALIBRATION_DIR / "sheet.md"
    key_path = CALIBRATION_DIR / "judge_key.json"
    assert labels_path.is_file()
    assert sheet_path.is_file()
    assert key_path.is_file()

    cases = load_cases(DATASETS_DIR / "dev.jsonl")
    stores = [RunStore.load(RESULTS_DIR, run_id) for run_id in DEFAULT_RUN_IDS]
    samples = sample_for_labelling(cases, stores)
    assert len(samples) == 30
    assert len({(s.run_id, s.case_id) for s in samples}) == 30

    with labels_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == list(LABEL_COLUMNS)
        csv_rows = list(reader)
    assert len(csv_rows) == 30
    for row in csv_rows:
        if row["human_label"].strip():
            parse_human_label(row["human_label"])
    assert [r["sample_id"] for r in csv_rows] == [s.sample_id for s in samples]
    assert [r["agent_version"] for r in csv_rows] == [s.agent_version for s in samples]
    assert [r["case_id"] for r in csv_rows] == [s.case_id for s in samples]

    key = load_judge_key(key_path)
    assert len(key) == 30
    assert [k.sample_id for k in key] == [s.sample_id for s in samples]
    assert sheet_path.read_text(encoding="utf-8") == render_sheet(samples)
