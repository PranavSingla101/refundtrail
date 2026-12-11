# T-050 · Repeats (`N=3`), `pass^k` in summary, paired comparison, and repeat-subset flags

| | |
|---|---|
| **Phase / sitting** | 5 / S7 |
| **Suggested tool + model** | Antigravity worker, fresh subagent session |
| **Branch / worktree** | `task/T-050` · `../refundtrail-wt/T-050` (made by `make task T=T-050`) |
| **Depends on** | T-056, `v1` (`4967cef`), `D-050` |
| **Size** | M: about 45 min |

## Goal
Support reproducible `N=3` repeat evaluations on case subsets (`D-048`, `D-050`): vary the Ollama seed per repeat (`agent_seed + repeat` at `temperature=0`), surface `pass^k` in `summary.md` when `repeats > 1`, add a paired comparison section (discordant pairs and exact two-sided McNemar p-value) to `evals/compare.py`, and forward subset/no-judge flags to `make eval-repeat`.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` (`D-040`, `D-048`, `D-050`)
- `src/refundtrail/agent.py` (`build_model`, `build_agent`)
- `evals/agent_run.py` (`run_case`), `tests/test_agent_run.py` (fake `build` signature!)
- `evals/runner.py` (`render_summary`, `_active_metrics`)
- `evals/compare.py` (`pass_hat_k`, `repeat_results`, `_pass_hat_k_lines`, `render_markdown`)
- `Makefile` (`eval-repeat`), `docs/runbooks/eval-run.md`

## Owned files (edit ONLY these)
- `src/refundtrail/agent.py` (modify: optional `seed: int | None = None` on `build_model` and `build_agent`)
- `evals/agent_run.py` (modify: pass `seed=get_settings().agent_seed + repeat` to `build` when accepted)
- `evals/runner.py` (modify: add `## pass^k` section to `render_summary` when `meta.repeats > 1`)
- `evals/compare.py` (modify: add paired comparison table — discordant counts + exact two-sided McNemar p-value)
- `Makefile` (modify: forward `$(CASE_ARG) $(CASES_ARG) $(FAILED_FROM_ARG) $(NO_JUDGE_ARG)` to `eval-repeat`)
- `docs/runbooks/eval-run.md` (modify: document `make eval-repeat` with `CASES=` / `FAILED_FROM=` / `NO_JUDGE=1`)
- `tests/test_agent_wiring.py` (modify), `tests/test_agent_run.py` (modify), `tests/test_runner.py` (modify), `tests/test_compare.py` (modify)

## Interfaces to use (don't change)
- `src/refundtrail/contracts.py`, as it is
- Existing `pass_hat_k` / `repeat_results` API in `evals/compare.py`
- Existing `builder(...)` helpers in tests that define `def build(version, *, signed_in_as)` without `seed`

## Steps (suggested)
1. **Per-repeat seed (`D-050`):**
   - `build_model(settings=None, *, seed: int | None = None)` uses `s.agent_seed if seed is None else seed` at `temperature=0`.
   - `build_agent(..., seed: int | None = None)` passes `seed=seed` to `build_model` when `model is None`.
   - In `evals/agent_run.py`, `run_case` computes `repeat_seed = get_settings().agent_seed + repeat` and passes `seed=repeat_seed` only when `"seed"` is in `inspect.signature(build).parameters` (so existing fake `build` fixtures continue to work unchanged, and real `build_agent` gets `42`, `43`, `44`).
2. **`pass^k` in `summary.md` (`evals/runner.py`):**
   - When `meta.repeats > 1`, `render_summary` appends a `## pass^k` table over `All gated metrics` and each active gated metric (`k=1..meta.repeats`, `Cases = counted of total`) reusing `pass_hat_k` and `repeat_results` from `evals/compare.py`.
3. **Paired comparison (`evals/compare.py`):**
   - Add a `paired_mcnemar(a, b, metric)` helper (pure stdlib `math.comb`: exact two-sided binomial / McNemar test over shared cases where both runs have a decided case-level verdict — all decided repeats pass — returning `both_pass`, `only_a` (A pass, B fail), `only_b` (A fail, B pass), `both_fail`, `p_value`).
   - Add a `## Paired comparison` section to `render_markdown` showing per-metric `Pairs`, `A only (pass→fail)`, `B only (fail→pass)`, and exact McNemar `p` (never printing case reasons or replies, preserving hidden-set safety).
4. **`Makefile` & runbook (`R10`):**
   - Update `eval-repeat` to pass `$(CASE_ARG) $(CASES_ARG) $(FAILED_FROM_ARG) $(NO_JUDGE_ARG)` inside `scripts/with_lock.sh`.
   - Update `docs/runbooks/eval-run.md` line 15 / Iterating section to show `make eval-repeat SET=dev AGENT=v1 FAILED_FROM=<run_id> N=3` (and `CASES=`).
5. **Tests (no LLMs, deterministic):**
   - `test_agent_wiring.py`: verify `build_model(seed=44)` and `build_agent(..., seed=44)` pass `seed=44` and keep `temperature=0`.
   - `test_agent_run.py`: verify `run_case(..., repeat=2)` passes `seed = agent_seed + 2` to a `build` accepting `seed` and still works with `build` omitting `seed`.
   - `test_runner.py`: verify `render_summary` shows `## pass^k` when `repeats > 1` (and omits or notes single-repeat when `repeats == 1`), honoring `code_only` (`--no-judge`).
   - `test_compare.py`: verify exact McNemar counts and p-values (including `only_a == only_b == 0 -> p=1.0`, asymmetric flips, and `repeats > 1`), plus `## Paired comparison` in `render_markdown`.

## Acceptance criteria
- [ ] `build_model` and `build_agent` accept optional `seed`; `run_case` passes `agent_seed + repeat` when `build` accepts `seed`
- [ ] `render_summary` includes `## pass^k` when `meta.repeats > 1`
- [ ] `evals/compare.py` includes `## Paired comparison` with exact two-sided McNemar `p`-values over shared cases (stdlib `math.comb`, no extra dependencies, no reasons/replies printed)
- [ ] `make eval-repeat` forwards `CASE=`, `CASES=`, `FAILED_FROM=`, and `NO_JUDGE=` behind `scripts/with_lock.sh`
- [ ] `make verify` passes (no LLM calls in tests; no eval runs by the worker)

## Out of scope
- Running the `N=3` repeat eval itself (coordinator/user runs it after merge)
- Modifying `src/refundtrail/contracts.py`, `src/refundtrail/tools/`, or `src/refundtrail/policy.py`

## Concepts to document (in Handoff → Concepts)
- `pass^k` vs `pass@k` for agent reliability
- Exact McNemar's test for paired before/after eval comparisons
- Per-repeat deterministic seeding at `temperature=0`

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
