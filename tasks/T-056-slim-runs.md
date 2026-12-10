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
- [ ] `select` handles `cases=…`; unknown ids raise `CannotRun`
- [ ] `--failed-from` picks exactly the failing or errored cases of a stored run (test on a small fake run in `tmp_path`)
- [ ] `--no-judge` scores only Exact Money and Tool Correctness, and never calls `make_judge` (test with a monkeypatch that fails if called)
- [ ] `make compare` still works between a full run and a subset run (shared cases only, or a clear refusal)
- [ ] `make verify` passes
- [ ] No LLM calls in tests; no eval runs by the worker beyond `make eval-smoke JUDGE=local NO_JUDGE=1` if Ollama is free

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
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
