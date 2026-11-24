# T-033 · `compare`: diff two eval runs

| | |
|---|---|
| **Phase / sitting** | 3 / S5 |
| **Suggested tool + model** | Claude Code (the coordinator, in S5) |
| **Branch / worktree** | `task/T-033` · `../refundtrail-wt/T-033` (made by `make task T=T-033`) |
| **Depends on** | T-002 (contracts: `RunMeta`, `MetricScore`), T-023 (severity), T-030–T-032, T-034, T-035 merged |
| **Size** | M (about 1 hr) |

## Goal
`make compare A=<run_id> B=<run_id>` reads two runs from `evals/results/<run_id>/` and writes a markdown report: per-metric mean and pass-rate changes, the cases that flipped pass↔fail, the critical error rate of each run, and pass^k when runs have repeats. It refuses runs of different sets, and warns when the two runs aren't comparable in another way (judge, judge weights, pinned date, agent model, dataset, thresholds…).

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-033, D-037 to D-039
- `evals/runner.py` (`case_severity`, `render_summary`), `evals/provenance.py` (the keys in `versions`)
- `src/refundtrail/contracts.py` (`RunMeta`, `MetricScore`, `JudgeInfo`, `Severity`)
- `evals/severity.py` (`severity_of`, `worst`), `docs/severity.md`
- `docs/runbooks/` (the eval-compare runbook), `Makefile` (`compare` target)

## Results layout (written by T-032; code against this)
```
evals/results/<run_id>/
  meta.json      # one RunMeta
  scores.json    # a JSON list of MetricScore
```
Build your test fixtures with these two files only. Ignore `traces.jsonl` and `summary.md`.

## Owned files (edit ONLY these)
- `evals/compare.py` (create): `python -m evals.compare A B [--out PATH] [--results-dir DIR]`
- `tests/test_compare.py` (create)
- `tests/fixtures/runs/` (create): small hand-written runs

## Interfaces to provide
```python
def load_run(results_dir: Path, run_id: str) -> tuple[RunMeta, list[MetricScore]]
def comparability_warnings(a: RunMeta, b: RunMeta) -> list[str]
def metric_table(a: list[MetricScore], b: list[MetricScore]) -> list[MetricDelta]
def flipped_cases(a, b) -> list[Flip]            # per (case, metric): pass→fail and fail→pass
def critical_error_rate(scores) -> float          # share of cases whose worst severity is critical
def pass_hat_k(scores, metric: str | None) -> dict[int, float]   # pass^k for k = 1..repeats
def render_markdown(...) -> str
```

## Rules
- `success=None` (observe-only or n/a) and rows with `error` set are **not** passes or fails: count them separately and show them.
- Every pass rate is shown with its n/a and error counts beside it (D-039: n/a shrinks the group a rate is taken over).
- A case with nothing but errors is left out of the critical error rate, as in `summary.md` (`case_severity`). Warn when an Exact Money row has an error: only that metric can be critical.
- Judge weights (`versions["judge_digests"]`), the judges recorded on the rows and the DeepEval version are compared too; a difference is a warning (D-038).
- A metric whose threshold differs between A and B is a warning: its flips may come from the threshold.
- Different sets: exit 2 and no report. Everything else: warn and report.
- No reasons, replies or error texts in the report, on any set: held-out and attack must stay unread.
- Only cases in both runs are diffed; list the ones only in A or only in B.
- pass^k: a case passes at k only if its first k repeats all pass (on that metric, or on all gated metrics when `metric=None`). One fixed group of cases for every k: those with a pass or fail in every repeat. With `metric=None`, n/a is ignored, but an error or a missing row on a gated metric leaves the case out. Report how many are left out.
- Critical error rate uses `worst(severity_of(row) …)` per case (see T-023 Handoff).
- Default output: `evals/results/compare-<A>-vs-<B>.md`, also printed.

## Acceptance criteria
- [x] `make verify` passes; no network, no LLM
- [x] Tests cover: flips both ways, n/a and error rows, missing cases, pass^k with 3 repeats, critical rate (with error-only cases), each comparability warning, different sets refused, no reason text in the report
- [x] `uv run python -m evals.compare <a> <b> --results-dir tests/fixtures/runs` prints a readable report

## Out of scope
- Writing runs, the runner, the results store (T-032). Charts. Statistical tests (later, T-050).

## Concepts to document (in Handoff → Concepts)
- Regression testing for LLM apps (flipped cases)
- pass^k vs pass@k
- Why comparability checks matter (judge or date changed = not a fair diff)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/compare.py`: loads two runs, warns or refuses, and writes the report (critical rate, pass^k, flips, verdicts in only one run, severity changes, metric table).
  - `tests/fixtures/runs/`: three small runs (`old`, `new`, `attack`). `tests/test_compare.py`: 69 tests.
- **Check results:**
  - `make verify`: ruff passes; pytest **800 passed** (731 + 69). No network, no LLM.
  - **Mutation check** (script, not committed): 48 of 48 one-line bugs caught. The first pass caught 45; three tests were added for the others (a verdict on an error row, GEval names in flips, "-0.00").
  - **Not run on real runs yet:** there are no results in `evals/results/`. The first chance is after two full runs.
- **Deviations from the card:**
  - `critical_error_rate` returns `None` (not 0) when no case has a result.
  - `pass_hat_k` also takes `repeats`, so a run that stopped early isn't read as a run with fewer repeats.
  - Added: `score_warnings`, `lost_verdicts`, `repeat_results` and the "Worst severity per case" section, because a flip can't show high → critical.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - `Code` under "What changed" is one hash over the agent and the scoring code, so a scoring change shows there and isn't a warning. Read the git diff between the two SHAs when it changed.
  - `pass_hat_k` leaves out cases with an error, so resume a run until it has none before quoting pass^k.
- **Concepts:**
  - **Regression testing for LLM apps.** *What:* list the cases that went pass→fail, not only the averages. *Why:* an average can rise while a critical case breaks. *Where:* `flipped_cases` in `evals/compare.py`. *Gotcha:* one repeat can flip by chance, because the agent isn't fully repeatable at temperature 0; T-050 measures that noise.
  - **pass^k vs pass@k.** *What:* pass^k = all of the first k tries pass; pass@k = at least one does. *Why:* a customer gets one try, so consistency is what matters. *Where:* `pass_hat_k`. *Gotcha:* use the same cases for every k, or the number can rise with k.
  - **Comparability checks.** *What:* compare the judge, its weights, the thresholds, the date, the dataset and the agent model before the scores. *Why:* with a different judge, a changed score may say nothing about the agent. *Where:* `comparability_warnings`, `score_warnings`. *Gotcha:* a loosened threshold makes fail→pass flips with no change in the agent.
