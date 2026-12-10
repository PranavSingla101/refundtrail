# T-056 · Slim runs: case subsets and a no-judge mode

| | |
|---|---|
| **Phase / sitting** | 5 / S7 |
| **Suggested tool + model** | Claude Code (Sonnet), fresh session |
| **Branch / worktree** | `task/T-056` · `../refundtrail-wt/T-056` (made by `make task T=T-056`) |
| **Depends on** | — (main at `5473816`) |
| **Size** | S–M: about 45 min |

## Goal
Make small eval runs easy (D-048): run only chosen cases, or only the cases that failed in an earlier run, and optionally skip the LLM judge so only the code metrics (Exact Money, Tool Correctness) are scored.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-048
- `evals/run_all.py` (`select`, `_args`, `main`; the stored `selection` string is what lets `--resume` match)
- `evals/scoring.py` (`CODE_METRICS`, `build_metrics`, `score`)
- `evals/runner.py` (`execute`), `evals/judges.py` (`make_judge`, `memory_swaps` in `run_all.py`)
- `docs/runbooks/eval-run.md`

## Owned files (edit ONLY these)
- `evals/run_all.py` (modify)
- `evals/scoring.py` (modify)
- `evals/runner.py` (modify, only if `NO_JUDGE` needs it)
- `Makefile` (modify: the `eval` and `eval-smoke` targets)
- `docs/runbooks/eval-run.md` (modify: a short "Iterating" section)
- `tests/test_run_all.py` (create), `tests/test_scoring.py` (modify)

## Interfaces to use (don't change)
- `src/refundtrail/contracts.py`, as it is
- The results layout in `evals/store.py` (`meta.json`, `scores.json`, `traces.jsonl`, `summary.md`); `compare` must keep working on the new runs

## Steps (suggested)
1. `--cases a,b,c` → selection `cases=a,b,c`. Unknown ids fail with `CannotRun`, naming them.
2. `--failed-from RUN_ID` → read that run's scores, take the case ids with any failing or errored metric, store them as `cases=…` (so resume and provenance stay exact). Same set required; refuse otherwise.
3. `--no-judge` → build only `CODE_METRICS`; no judge chain is built or loaded (no Ollama judge in memory). Record it in `meta.json` (for example in `selection` or `judges: []`), and have `summary.md` say "code metrics only".
4. Makefile: `CASES=`, `FAILED_FROM=`, `NO_JUDGE=1` pass through to `make eval` (and `eval-smoke` may take `NO_JUDGE`). Keep the lock.
5. Runbook: when to use each (iterate on a subset, full dev at milestones, `rescore` when only scoring changed).

## Acceptance criteria
- [x] `select` handles `cases=…`; unknown ids raise `CannotRun`
- [x] `--failed-from` picks exactly the failing or errored cases of a stored run (test on a small fake run in `tmp_path`)
- [x] `--no-judge` scores only Exact Money and Tool Correctness, and never calls `make_judge` (test with a monkeypatch that fails if called)
- [x] `make compare` still works between a full run and a subset run (shared cases only, or a clear refusal)
- [x] `make verify` passes
- [x] No LLM calls in tests; no eval runs by the worker beyond `make eval-smoke JUDGE=local NO_JUDGE=1` if Ollama is free (no LLM calls in tests; live `make eval-smoke` skipped and left for coordinator/user approval)

## Out of scope
- Changing any metric, threshold or rubric
- Running full evals, rescoring, T-042 or T-050
- Touching `rescore.py` or `compare.py` (write a request in Handoff if they need changes)

## Concepts to document (in Handoff → Concepts)
- Eval subsets and why selection is stored in the run (reproducible resume)
- Code metrics vs LLM-judged metrics: what each catches, cost
- Iterate small, confirm full: milestone runs vs inner-loop runs

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/run_all.py`: extended `select` to support `cases=ID1,ID2,…` (deduplicated, stripped, raising `CannotRun` on empty or unknown ids); added `failed_cases_from` and `--failed-from RUN_ID` (enforcing same `set_name` and storing resolved ids as `cases=…`); added `--cases` and `--no-judge` (`chain=None`, `judges=()` in `meta.json`, `-part` suffix on `run_id`, `make_judge` skipped, `--no-judge` wins even if `--judge` is passed); updated `new_run`, `open_run`, and `memory_swaps` to accept `JudgeChain | None`.
  - `evals/scoring.py`: added `_NoJudge(DeepEvalBaseLLM)` placeholder so `RequiredToolCorrectness` initializes without OpenAI/Ollama when `chain is None`; updated `build_metrics` and `score` to accept `JudgeChain | None` and build/score only `CODE_METRICS` (`Exact Money`, `Tool Correctness`) in no-judge mode.
  - `evals/runner.py`: updated `execute` and `render_summary` to accept `chain: JudgeChain | None` and `meta.judges == ()`, scoping pending/crash cells to `CODE_METRICS`, skipping the judge phase, showing `"code metrics only"` under `Judged by:`, and counting only active metrics in `summary.md`.
  - `Makefile`: added `CASES`, `FAILED_FROM`, and `NO_JUDGE` variables and wired them into `eval` and `eval-smoke` (preserving `scripts/with_lock.sh`; `NO_JUDGE=0`/`false`/`no` stays off).
  - `docs/runbooks/eval-run.md`: added `## Iterating (D-048)` covering `CASES=`, `FAILED_FROM=`, `NO_JUDGE=1`, `make rescore`, milestone full runs, and `make compare`.
  - `tests/test_scoring.py` & `tests/test_run_all.py`: added 15 deterministic unit tests (no LLMs) covering `select("cases=…")`, `--failed-from`, `--no-judge` (including `make_judge` never called, summary, crash/resume), and `compare` between full and subset/`--no-judge` runs.
- **Check results:**
  - `make verify` (`uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest -q`): passed — 144 files formatted, 0 lint errors, **2,606 passed** (6.14s, verified with `uv run pytest -o addopts="-p no:deepeval"`).
  - `make -n eval SET=dev AGENT=v1 CASES=c1,c2 NO_JUDGE=1`, `make -n eval SET=dev FAILED_FROM=r1 NO_JUDGE=0`, `make -n eval-smoke JUDGE=local NO_JUDGE=1`: verified expected CLI flags and `scripts/with_lock.sh` wrapping.
  - Live `make eval-smoke JUDGE=local NO_JUDGE=1` was intentionally not run by the worker and is left for coordinator/user approval.
- **Deviations from the card:**
  - None. `evals/runner.py` was modified as permitted ("only if `NO_JUDGE` needs it") so no-judge runs skip the judge phase, only create code-metric error rows on agent crash, and render `summary.md` as `"code metrics only"` over active metrics.
- **Requests for other files / contracts:**
  - None (`contracts.py`, `compare.py`, `rescore.py` needed no changes; `compare.py` already handles shared-case filtering and missing-metric warnings).
- **Follow-ups:**
  - Run `make eval-smoke JUDGE=local NO_JUDGE=1` (with user/coordinator go-ahead) to smoke-test against local Ollama.
  - When implementing T-050 (`eval-repeat`), consider also passing `$(CASES_ARG) $(FAILED_FROM_ARG) $(NO_JUDGE_ARG)` to the `eval-repeat` target in `Makefile` (kept out of T-056 since the card scoped `Makefile` edits to `eval` and `eval-smoke`).
- **Concepts:**
  - **Eval subsets and why selection is stored in the run (reproducible resume):**
    - *What it is:* Running an eval over a named slice of cases (`--cases a,b,c` or `--failed-from RUN_ID`) instead of the full dataset, and persisting the resolved `cases=…` string in `meta.json` (`versions["selection"]`).
    - *Why we used it:* Keeps inner-loop iteration fast (minutes instead of ~35 min) and lets `--resume` reload the exact same case list without re-evaluating `--failed-from` (whose source run might even be gone or noisy).
    - *Where it lives:* `select`, `failed_cases_from`, `_selection`, `new_run`, `open_run` in `evals/run_all.py`.
    - *Gotcha:* Storing `failed_from=RUN_ID` instead of resolving it to `cases=…` would break provenance if the prior run changed or would hide which cases were actually selected; also `--limit` + `--case`/`--cases` must resolve deterministically so resume sees one canonical `selection`.
  - **Code metrics vs LLM-judged metrics: what each catches, cost:**
    - *What it is:* Deterministic Python checks (`CODE_METRICS`: `Exact Money` against the oracle and `Tool Correctness` against expected tool calls) vs LLM-as-a-judge metrics (`Answer Correctness`, `Task Completion`, `Step Efficiency`, `Argument Correctness`, `Plan Quality`, `Plan Adherence`).
    - *Why we used it:* Code metrics catch critical/high money bugs (overpayments, outside-window tickets, missing tickets) and wrong tool calls at $0 judge cost and zero judge latency, leaving only agent inference time; judged metrics catch wording, tone, refusal explanations, and reasoning quality.
    - *Where it lives:* `CODE_METRICS`, `build_metrics`, `_NoJudge` in `evals/scoring.py`; `active_metrics` in `evals/runner.py`.
    - *Gotcha:* DeepEval's `ToolCorrectnessMetric` calls `initialize_model(model)` in `__init__` and defaults to `OpenAIModel` when `model=None` (failing without `OPENAI_API_KEY`), even when `available_tools` is `None` and no judge call is ever made — hence `_NoJudge(DeepEvalBaseLLM)` is needed in `--no-judge` mode.
  - **Iterate small, confirm full: milestone runs vs inner-loop runs:**
    - *What it is:* A two-tier eval workflow (D-048) where day-to-day changes run on targeted subsets (`CASES=` / `FAILED_FROM=`, optionally `NO_JUDGE=1`) or `make rescore` for rubric tweaks, while full 61-case judged dev runs are reserved for milestones.
    - *Why we used it:* Full local runs take ~35 minutes each on a single Mac; running the whole set after every small prompt/tool tweak wastes hours for little extra signal on already-passing cases.
    - *Where it lives:* `Makefile` (`eval`, `eval-smoke`), `docs/runbooks/eval-run.md` (`## Iterating (D-048)`), `DECISIONS.md` (D-048).
    - *Gotcha:* Subset and no-judge runs can mask regressions on untouched cases or prose/refusal quality, so they must never replace a full judged milestone run (`-part` in `run_id` and `compare.py` warnings prevent mistaking a partial run for a milestone baseline).
