"""The compare report: flips, n/a and errors, critical rate, pass^k, comparability, the CLI."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from evals import compare
from evals.compare import (
    CannotCompare,
    comparability_warnings,
    critical_error_rate,
    flipped_cases,
    load_run,
    lost_verdicts,
    metric_table,
    paired_mcnemar,
    pass_hat_k,
    render_markdown,
    repeat_results,
    score_warnings,
    shared_cases,
)
from evals.runner import case_severity
from evals.scoring import error_row
from evals.severity import EXACT_MONEY
from refundtrail.config import DEFAULT_TODAY
from refundtrail.contracts import JudgeInfo, MetricScore, RunMeta, Severity

RUNS = Path(__file__).parent / "fixtures" / "runs"
TASK, STEPS, ARGS = "Task Completion", "Step Efficiency", "Argument Correctness"
VERSIONS = {
    "agent_version": "v0",
    "selection": "all",
    "dataset_sha256": "d1",
    "code_sha256": "c1",
    "judge_digests": "gemma@1",
    "deepeval": "4.0",
    "git_dirty": "false",
}


def meta(**kw: Any) -> RunMeta:
    defaults: dict[str, Any] = {
        "run_id": "r",
        "set_name": "dev",
        "git_sha": "abc",
        "prompt_hash": "def",
        "agent_model": "agent",
        "agent_model_digest": "weights",
        "judges": (JudgeInfo(model="gemma", role="local"),),
        "versions": VERSIONS,
        "pinned_today": DEFAULT_TODAY,
        "seed": 7,
        "repeats": 1,
        "status": "complete",
    }
    return RunMeta(**(defaults | kw))


def row(case: str, metric: str, success: bool | None, **kw: Any) -> MetricScore:
    defaults: dict[str, Any] = {
        "case_id": case,
        "repeat": 0,
        "metric": metric,
        "score": None if success is None else float(success),
        "threshold": 0.8,
        "success": success,
        "reason": "SECRET REASON",
        "judge": "gemma",
        "severity": None,
        "error": None,
    }
    return MetricScore(**(defaults | kw))


def error(case: str, metric: str, repeat: int = 0) -> MetricScore:
    return error_row(case, repeat, metric, "SECRET ERROR")


def repeats(case: str, metric: str, *passes: bool | None) -> list[MetricScore]:
    return [row(case, metric, p, repeat=i) for i, p in enumerate(passes)]


# --------------------------------------------------------------------------- loading


def test_load_run_reads_meta_and_scores_only() -> None:
    loaded, scores = load_run(RUNS, "old")
    assert (loaded.run_id, loaded.set_name) == ("old", "dev")
    assert len(scores) == 13
    assert not (RUNS / "old" / "traces.jsonl").exists()


def test_a_missing_run_is_refused() -> None:
    with pytest.raises(CannotCompare, match="nope"):
        load_run(RUNS, "nope")


@pytest.mark.parametrize("broken", ['[{"case_id": "SECRET"}]', "[SECRET", '["SECRET"]'])
def test_a_broken_run_is_refused_without_quoting_it(tmp_path: Path, broken: str) -> None:
    shutil.copytree(RUNS / "old", tmp_path / "old")
    (tmp_path / "old" / "scores.json").write_text(broken)
    with pytest.raises(CannotCompare) as e:
        load_run(tmp_path, "old")
    assert "SECRET" not in str(e.value)


# --------------------------------------------------------------------------- comparability


def test_the_same_setup_has_no_warnings() -> None:
    assert comparability_warnings(meta(), meta(run_id="other")) == []


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"set_name": "video"}, "Set"),
        ({"judges": (JudgeInfo(model="qwen", role="local"),)}, "Judge differs"),
        ({"pinned_today": DEFAULT_TODAY.replace(day=1)}, "Pinned date"),
        ({"agent_model": "other"}, "Agent model differs"),
        ({"agent_model_digest": "other"}, "Agent model weights"),
        ({"seed": 8}, "Agent seed"),
        ({"repeats": 3}, "Repeats"),
        ({"versions": VERSIONS | {"dataset_sha256": "d2"}}, "Dataset"),
        ({"versions": VERSIONS | {"selection": "limit=3"}}, "Cases selected"),
        ({"versions": VERSIONS | {"judge_digests": "gemma@2"}}, "Judge weights"),
        ({"versions": VERSIONS | {"deepeval": "4.1"}}, "DeepEval version"),
        ({"status": "stopped_quota"}, "isn't complete"),
        ({"versions": VERSIONS | {"git_dirty": "true"}}, "uncommitted"),
    ],
)
def test_each_difference_is_one_warning(change: dict[str, Any], word: str) -> None:
    for pair in ((meta(), meta(**change)), (meta(**change), meta())):
        found = comparability_warnings(*pair)
        assert len(found) == 1
        assert word in found[0]


def test_unfinished_and_dirty_name_the_run() -> None:
    bad = meta(status="running", versions=VERSIONS | {"git_dirty": "true"})
    assert all(w.startswith("B ") for w in comparability_warnings(meta(), bad))
    assert all(w.startswith("A ") for w in comparability_warnings(bad, meta()))


def test_what_is_being_tested_is_not_a_warning() -> None:
    v1 = meta(
        prompt_hash="new",
        git_sha="new",
        versions=VERSIONS | {"agent_version": "v1", "code_sha256": "c2"},
    )
    assert comparability_warnings(meta(), v1) == []
    report = render_markdown(meta(), [row("c", TASK, True)], v1, [row("c", TASK, True)])
    for line in ("Agent version: v0 → v1", "Prompt: def → new", "Code: c1 → c2", "Git: abc → new"):
        assert f"- {line}" in report


def test_a_changed_threshold_is_a_warning() -> None:
    a, b = [row("c", TASK, False)], [row("c", TASK, True, threshold=0.3)]
    assert score_warnings(a, b) == ["Task Completion: threshold differs: A = 0.8, B = 0.3"]


def test_becoming_observe_only_is_a_threshold_warning() -> None:
    a, b = [row("c", TASK, False)], [row("c", TASK, None, threshold=None, score=0.1)]
    assert "threshold differs: A = 0.8, B = None" in score_warnings(a, b)[0]


def test_another_judge_on_the_rows_is_a_warning() -> None:
    a = [row("c", TASK, True, judge="120b"), row("d", TASK, True, judge="120b")]
    b = [row("c", TASK, True, judge="120b"), row("d", TASK, True, judge="20b")]
    assert score_warnings(a, b) == [
        "Task Completion: judge on the rows differs: A = 120b, B = 120b / 20b"
    ]


def test_error_rows_dont_look_like_a_changed_threshold_or_judge() -> None:
    a, b = [row("c", TASK, True), row("d", TASK, True)], [row("c", TASK, True), error("d", TASK)]
    assert score_warnings(a, b) == []
    assert score_warnings([error("c", TASK)], [row("c", TASK, True)]) == []


def test_na_rows_without_a_judge_are_not_a_judge_difference() -> None:
    a, b = [row("c", TASK, True)], [row("c", TASK, None, judge=None)]
    assert score_warnings(a, b) == []


def test_a_metric_in_only_one_run_is_a_warning() -> None:
    both = [row("c", TASK, True)]
    assert score_warnings(both, [*both, row("c", STEPS, True)]) == ["Step Efficiency is only in B"]
    assert score_warnings([*both, row("c", STEPS, True)], both) == ["Step Efficiency is only in A"]


def test_a_money_error_is_a_warning_but_another_metrics_isnt() -> None:
    a = [row("c", EXACT_MONEY, True), row("c", TASK, True)]
    b = [error("c", EXACT_MONEY), row("c", TASK, True)]
    found = score_warnings(a, b)
    assert len(found) == 1
    assert found[0].startswith("B: Exact Money has an error on 1 case(s)")
    assert score_warnings(a, [row("c", EXACT_MONEY, True), error("c", TASK)]) == []


# --------------------------------------------------------------------------- the table


def test_na_errors_and_observe_only_are_counted_apart_from_passes_and_fails() -> None:
    a = [
        row("c1", TASK, True, score=0.9),
        row("c2", TASK, False, score=0.5),
        row("c3", TASK, None),
        error("c4", TASK),
    ]
    b = [row("c1", TASK, None, threshold=None, score=0.7)]
    (delta,) = metric_table(a, b)
    assert (delta.a.passed, delta.a.failed, delta.a.na, delta.a.errors) == (1, 1, 1, 1)
    assert delta.a.mean == pytest.approx(0.7)
    assert delta.a.pass_rate == 0.5
    assert (delta.b.passed, delta.b.failed, delta.b.na, delta.b.errors) == (0, 0, 0, 0)
    assert delta.b.mean == 0.7
    assert delta.b.pass_rate is None
    assert delta.mean_change == pytest.approx(0.0)
    assert delta.rate_change is None


def test_an_error_row_with_a_score_still_isnt_a_pass() -> None:
    (delta,) = metric_table([row("c", TASK, True, error="x")], [row("c", TASK, True)])
    assert (delta.a.passed, delta.a.errors, delta.a.mean) == (0, 1, None)


def test_changes_are_b_minus_a() -> None:
    a = [row("c1", TASK, False, score=0.2), row("c2", TASK, True, score=0.8)]
    b = [row("c1", TASK, True, score=0.9), row("c2", TASK, True, score=0.9)]
    (delta,) = metric_table(a, b)
    assert delta.mean_change == pytest.approx(0.4)
    assert delta.rate_change == pytest.approx(0.5)


def test_money_comes_first_and_geval_names_are_merged() -> None:
    a = [
        row("c", "Zebra", True),
        row("c", TASK, True),
        row("c", "Answer Correctness [GEval]", True),
    ]
    b = [row("c", "Answer Correctness", False), row("c", EXACT_MONEY, True)]
    assert [d.metric for d in metric_table(a, b)] == [
        EXACT_MONEY,
        "Answer Correctness",
        TASK,
        "Zebra",
    ]


# --------------------------------------------------------------------------- flips


def test_flips_go_both_ways_with_the_worst_first() -> None:
    a = [
        row("c1", TASK, False),
        row("c1", STEPS, True),
        row("c2", EXACT_MONEY, True),
        row("c3", TASK, True),
        row("c4", TASK, False),
    ]
    b = [
        row("c1", TASK, True),
        row("c1", STEPS, False),
        row("c2", EXACT_MONEY, False, severity=Severity.HIGH),
        row("c3", TASK, True),
        row("c4", TASK, False),
    ]
    flips = flipped_cases(a, b)
    assert [(f.case_id, f.metric, f.worse, f.severity) for f in flips] == [
        ("c2", EXACT_MONEY, True, Severity.HIGH),
        ("c1", STEPS, True, Severity.LOW),
        ("c1", TASK, False, Severity.MEDIUM),
    ]


@pytest.mark.parametrize("other", [row("c", TASK, None), error("c", TASK)])
def test_na_and_errors_never_flip(other: MetricScore) -> None:
    for verdict in (True, False):
        assert flipped_cases([row("c", TASK, verdict)], [other]) == []
        assert flipped_cases([other], [row("c", TASK, verdict)]) == []


def test_an_error_row_with_a_verdict_still_never_flips() -> None:
    a, b = [row("c", TASK, True)], [row("c", TASK, False, error="x")]
    assert flipped_cases(a, b) == []


def test_flips_match_geval_names() -> None:
    a = [row("c", "Answer Correctness [GEval]", True)]
    b = [row("c", "Answer Correctness", False)]
    assert [f.metric for f in flipped_cases(a, b)] == ["Answer Correctness"]


def test_a_verdict_in_only_one_run_is_listed() -> None:
    a = [row("c1", TASK, False), row("c2", TASK, None), row("c3", TASK, True)]
    b = [row("c1", TASK, None), row("c2", TASK, True), row("c3", TASK, True)]
    assert lost_verdicts(a, b) == {TASK: (["c1"], ["c2"])}
    assert lost_verdicts(a, a) == {}


def test_with_repeats_one_failed_repeat_is_a_flip() -> None:
    a, b = repeats("c", TASK, True, True, True), repeats("c", TASK, True, False, True)
    (flip,) = flipped_cases(a, b)
    assert flip.worse
    assert (flip.a_passed, flip.a_decided, flip.b_passed, flip.b_decided) == (3, 3, 2, 3)
    (back,) = flipped_cases(b, a)
    assert not back.worse
    assert back.severity is Severity.MEDIUM


def test_a_repeat_without_a_verdict_doesnt_fail_the_case() -> None:
    a, b = repeats("c", TASK, True, True), [*repeats("c", TASK, True, None)]
    assert flipped_cases(a, b) == []


# --------------------------------------------------------------------------- severity


def test_critical_rate_counts_cases_by_their_worst_failure() -> None:
    scores = [
        row("c1", EXACT_MONEY, False, severity=Severity.CRITICAL),
        row("c1", TASK, False, severity=Severity.MEDIUM),
        row("c2", EXACT_MONEY, False, severity=Severity.HIGH),
        row("c3", EXACT_MONEY, True),
        row("c4", TASK, None),
    ]
    assert critical_error_rate(scores) == 0.25


def test_one_critical_repeat_makes_the_case_critical() -> None:
    scores = [
        row("c", EXACT_MONEY, True),
        row("c", EXACT_MONEY, False, repeat=1, severity=Severity.CRITICAL),
    ]
    assert critical_error_rate(scores) == 1.0


def test_cases_with_only_errors_are_left_out_of_the_critical_rate() -> None:
    critical = row("c1", EXACT_MONEY, False, severity=Severity.CRITICAL)
    assert critical_error_rate([critical, error("c2", EXACT_MONEY), error("c2", TASK)]) == 1.0
    assert critical_error_rate([critical, error("c2", EXACT_MONEY), row("c2", TASK, True)]) == 0.5
    assert critical_error_rate([error("c2", TASK)]) is None
    assert critical_error_rate([]) is None


def test_the_critical_rate_matches_summary_md() -> None:
    for run_id in ("old", "new"):
        _, scores = load_run(RUNS, run_id)
        found = case_severity(scores)
        expected = sum(s is Severity.CRITICAL for s in found.values()) / len(found)
        assert critical_error_rate(scores) == expected


# --------------------------------------------------------------------------- pass^k


def test_pass_hat_k_needs_the_first_k_repeats_to_all_pass() -> None:
    scores = [
        *repeats("c1", TASK, True, True, True),
        *repeats("c2", TASK, True, False, True),
        *repeats("c3", TASK, False, True, True),
        *repeats("c4", TASK, True, True, False),
    ]
    assert pass_hat_k(scores, TASK) == {1: 0.75, 2: 0.5, 3: 0.25}


def test_pass_hat_k_over_all_gated_metrics() -> None:
    scores = [
        *repeats("c1", TASK, True, True),
        *repeats("c1", STEPS, True, False),
        *repeats("c2", TASK, True, True),
        *repeats("c2", STEPS, True, True),
        *[row("c2", ARGS, None, threshold=None, score=0.1, repeat=i) for i in range(2)],
    ]
    assert pass_hat_k(scores, None) == {1: 1.0, 2: 0.5}
    assert pass_hat_k(scores, TASK) == {1: 1.0, 2: 1.0}


def test_pass_hat_k_ignores_na_over_all_metrics_but_not_for_one() -> None:
    scores = [*repeats("c", TASK, True, None), *repeats("c", STEPS, True, True)]
    assert pass_hat_k(scores, None) == {1: 1.0, 2: 1.0}
    assert pass_hat_k(scores, TASK) == {}


def test_a_repeat_with_only_na_has_no_result() -> None:
    scores = [*repeats("c1", TASK, None, None), *repeats("c2", TASK, True, True)]
    assert repeat_results(scores, None, 2) == {"c2": [True, True]}


@pytest.mark.parametrize("missing", [[], [error("c1", STEPS, repeat=1)]])
def test_an_error_or_missing_row_leaves_the_case_out_at_every_k(missing: list[MetricScore]) -> None:
    scores = [
        *repeats("c1", TASK, True, False),
        *repeats("c1", STEPS, True),
        *missing,
        *repeats("c2", TASK, True, True),
        *repeats("c2", STEPS, False, True),
    ]
    assert repeat_results(scores, None, 2) == {"c2": [False, True]}
    assert pass_hat_k(scores, None) == {1: 0.0, 2: 0.0}


def test_errors_on_an_observe_only_metric_dont_leave_the_case_out() -> None:
    scores = [
        *repeats("c1", TASK, True, True),
        error("c1", ARGS),
        row("c1", ARGS, None, threshold=None, score=0.5, repeat=1),
    ]
    assert pass_hat_k(scores, None) == {1: 1.0, 2: 1.0}


def test_a_metric_with_nothing_but_errors_gates() -> None:
    scores = [*repeats("c1", TASK, True), error("c1", EXACT_MONEY)]
    assert pass_hat_k(scores, None) == {}


def test_pass_hat_k_uses_the_runs_repeats_when_given() -> None:
    scores = repeats("c", TASK, True, True)
    assert pass_hat_k(scores, TASK, 3) == {}  # the third repeat never ran
    assert pass_hat_k([], None) == {}


# --------------------------------------------------------------------------- the report


def _report(a: str = "old", b: str = "new") -> str:
    return render_markdown(*load_run(RUNS, a), *load_run(RUNS, b))


def _section(report: str, heading: str) -> str:
    """The text between a heading and the next heading of any level."""
    body = report.split(f"# {heading}\n", 1)[1]
    return body.split("\n#", 1)[0]


def test_report_headline_numbers() -> None:
    report = _report()
    assert "# Compare `old` (A) with `new` (B)" in report
    assert "dev, 3 cases in both runs" in report
    critical = _section(report, "Critical error rate")
    assert "**A:** 1 of 3 (33%)" in critical  # only-old is critical too, but isn't compared
    assert "**B:** 0 of 3 (0%)" in critical
    assert "No differences that affect the scores." in report


def test_report_lists_the_cases_it_leaves_out() -> None:
    report = _report()
    assert "**Only in A** (left out, 1): `only-old`" in report
    assert "**Only in B** (left out, 1): `only-new`" in report
    assert report.count("only-old") == report.count("only-new") == 1


def test_report_flips() -> None:
    report = _report()
    assert _section(report, "Pass → fail").strip() == ("- **high** `c1` Exact Money (A 1/1, B 0/1)")
    assert _section(report, "Fail → pass").strip().splitlines() == [
        "- **critical** `c2` Exact Money (A 0/1, B 1/1)",
        "- **medium** `c2` Task Completion (A 0/1, B 1/1)",
        "- **low** `c1` Step Efficiency (A 0/1, B 1/1)",
    ]
    assert _section(report, "Passed or failed in only one run").strip() == (
        "- Step Efficiency: only B: `c3`"
    )


def test_report_severity_changes() -> None:
    report = _report()
    assert _section(report, "Worse in B").strip() == "- `c1`: low → high"
    assert _section(report, "Better in B").strip() == "- `c2`: critical → no failure"


def test_report_shows_na_and_errors_beside_the_rates() -> None:
    lines = {line.split(" |")[0]: line for line in _report().splitlines() if line.startswith("| ")}
    assert lines["| Task Completion"] == (
        "| Task Completion | 0.65 | 0.90 | +0.25 | 50% | 100% | +50 pts | 1/1 | 2/0 | 1→1 | 0→0 |"
    )
    assert lines["| Step Efficiency"] == (
        "| Step Efficiency | 0.70 | 0.90 | +0.20 | 50% | 100% | +50 pts | 1/1 | 3/0 | 0→0 | 1→0 |"
    )
    assert lines["| Argument Correctness"] == (
        "| Argument Correctness | 0.75 | 1.00 | +0.25 | – | – | – | 0/0 | 0/0 | 1→1 | 0→0 |"
    )


def test_report_of_a_run_with_itself_has_no_changes() -> None:
    report = _report("old", "old")
    for heading in ("Pass → fail", "Fail → pass", "Passed or failed in only one run"):
        assert _section(report, heading).strip() == "None."
    assert _section(report, "What changed").strip() == "Nothing recorded."
    assert "-0.00" not in report
    assert "+0.00" in report


def test_a_tiny_drop_is_shown_as_zero_without_a_minus() -> None:
    a, b = [row("c", TASK, True, score=0.901)], [row("c", TASK, True, score=0.9)]
    assert "| 0.90 | 0.90 | +0.00 |" in render_markdown(meta(), a, meta(), b)


def test_report_never_shows_reasons_or_errors() -> None:
    for a, b in (("old", "new"), ("new", "old")):
        assert "SECRET" not in _report(a, b)


def test_report_shows_warnings() -> None:
    a, b = [row("c", TASK, False)], [row("c", TASK, True, threshold=0.3)]
    report = render_markdown(meta(), a, meta(seed=8), b)
    compared = _section(report, "Can they be compared?")
    assert "⚠️ Agent seed differs: A = 7, B = 8" in compared
    assert "⚠️ Task Completion: threshold differs" in compared


def test_report_pass_hat_k_only_with_repeats() -> None:
    assert "no pass^k to show" in _report()
    a = repeats("c1", TASK, True, False) + repeats("c2", TASK, True, True)
    a += repeats("c3", TASK, True, None)
    b = [row(c, TASK, True) for c in ("c1", "c2", "c3")]
    table = _section(render_markdown(meta(repeats=2), a, meta(), b), "pass^k")
    assert "| Task Completion | A | 100% | 50% | 2 of 3 |" in table
    assert "| Task Completion | B | 100% | – | 3 of 3 |" in table
    assert "| All gated metrics | A |" in table


def test_shared_cases() -> None:
    a, b = (
        [row("c1", TASK, True), row("c2", TASK, True)],
        [row("c2", TASK, True), error("c3", TASK)],
    )
    assert shared_cases(a, b) == ({"c2"}, {"c1"}, {"c3"})


# --------------------------------------------------------------------------- paired McNemar


def test_paired_mcnemar_exact_counts_and_p_values() -> None:
    # No discordant pairs -> p = 1.0
    a = [row("c1", TASK, True), row("c2", TASK, False), row("c3", TASK, True)]
    b = [row("c1", TASK, True), row("c2", TASK, False), row("c3", TASK, True)]
    res = paired_mcnemar(a, b, TASK)
    assert (res.both_pass, res.only_a, res.only_b, res.both_fail, res.pairs) == (2, 0, 0, 1, 3)
    assert res.p_value == 1.0

    # Symmetric discordant pairs (3 vs 3) -> p = 1.0
    sym_a = [row(f"a{i}", TASK, True) for i in range(3)] + [
        row(f"b{i}", TASK, False) for i in range(3)
    ]
    sym_b = [row(f"a{i}", TASK, False) for i in range(3)] + [
        row(f"b{i}", TASK, True) for i in range(3)
    ]
    sym = paired_mcnemar(sym_a, sym_b, TASK)
    assert (sym.only_a, sym.only_b) == (3, 3)
    assert sym.p_value == 1.0

    # Asymmetric discordant pairs: 0 vs 5 -> 2 / 32 = 0.0625; 1 vs 7 -> 2 * (1 + 8) / 256 = 9/128
    asym_a = [row(f"c{i}", TASK, False) for i in range(5)]
    asym_b = [row(f"c{i}", TASK, True) for i in range(5)]
    asym = paired_mcnemar(asym_a, asym_b, TASK)
    assert (asym.only_a, asym.only_b, asym.pairs) == (0, 5, 5)
    assert asym.p_value == pytest.approx(2 / 32)

    a8 = [row("c0", TASK, True)] + [row(f"c{i}", TASK, False) for i in range(1, 8)]
    b8 = [row("c0", TASK, False)] + [row(f"c{i}", TASK, True) for i in range(1, 8)]
    res8 = paired_mcnemar(a8, b8, TASK)
    assert (res8.only_a, res8.only_b) == (1, 7)
    assert res8.p_value == pytest.approx(9 / 128)


def test_paired_mcnemar_with_repeats_and_unpaired_cases() -> None:
    a = [
        *repeats("c1", "Answer Correctness [GEval]", True, False, True),  # case fails (2/3)
        *repeats("c2", "Answer Correctness [GEval]", True, True, True),  # case passes
        *repeats("c3", "Answer Correctness [GEval]", True, None),  # only decided repeat passed
        row("only-a", "Answer Correctness", True),
        error("err", "Answer Correctness"),
    ]
    b = [
        *repeats("c1", "Answer Correctness", True, True, True),  # fail -> pass (only_b)
        *repeats("c2", "Answer Correctness", True, True, False),  # pass -> fail (only_a)
        *repeats("c3", "Answer Correctness", True, True),  # both pass
        row("only-b", "Answer Correctness", False),
        row("err", "Answer Correctness", True),
    ]
    res = paired_mcnemar(a, b, "Answer Correctness")
    assert (res.both_pass, res.only_a, res.only_b, res.both_fail, res.pairs) == (1, 1, 1, 0, 3)
    assert res.p_value == 1.0


def test_report_includes_paired_comparison_without_reasons() -> None:
    section = _section(_report(), "Paired comparison")
    assert "| Metric | Pairs | A only (pass→fail) | B only (fail→pass) | p |" in section
    assert "| Exact Money | 3 | 1 | 1 | 1.000 |" in section
    assert "| Task Completion | 2 | 0 | 1 | 1.000 |" in section
    assert "| Step Efficiency | 2 | 0 | 1 | 1.000 |" in section
    assert "Argument Correctness" not in section

    # 11 one-sided flips -> 2 / 2048 < 0.001
    a = [row(f"c{i}", TASK, False) for i in range(11)]
    b = [row(f"c{i}", TASK, True) for i in range(11)]
    small_p = _section(render_markdown(meta(), a, meta(), b), "Paired comparison")
    assert "| Task Completion | 11 | 0 | 11 | <0.001 |" in small_p


# --------------------------------------------------------------------------- CLI


def test_cli_writes_and_prints_the_report(tmp_path: Path, capsys: Any) -> None:
    for run_id in ("old", "new"):
        shutil.copytree(RUNS / run_id, tmp_path / run_id)
    assert compare.main(["old", "new", "--results-dir", str(tmp_path)]) == 0
    out = tmp_path / "compare-old-vs-new.md"
    assert out.read_text(encoding="utf-8") == _report()
    assert _report() in capsys.readouterr().out


def test_cli_out_path(tmp_path: Path) -> None:
    out = tmp_path / "x.md"
    args = ["old", "new", "--results-dir", str(RUNS), "--out", str(out)]
    assert compare.main(args) == 0
    assert out.exists()
    assert not (RUNS / "compare-old-vs-new.md").exists()


def test_cli_refuses_different_sets(tmp_path: Path, capsys: Any) -> None:
    out = tmp_path / "x.md"
    args = ["old", "attack", "--results-dir", str(RUNS), "--out", str(out)]
    assert compare.main(args) == 2
    assert "different sets: dev and attack" in capsys.readouterr().err
    assert not out.exists()


def test_cli_refuses_a_missing_run(capsys: Any) -> None:
    assert compare.main(["old", "nope", "--results-dir", str(RUNS)]) == 2
    assert "nope" in capsys.readouterr().err


def test_cli_refuses_runs_with_no_case_in_common(tmp_path: Path, capsys: Any) -> None:
    for run_id in ("old", "new"):
        shutil.copytree(RUNS / run_id, tmp_path / run_id)
    scores = tmp_path / "new" / "scores.json"
    scores.write_text("[]")
    assert compare.main(["old", "new", "--results-dir", str(tmp_path)]) == 2
    assert "no case in common" in capsys.readouterr().err
