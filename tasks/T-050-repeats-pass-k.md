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
- [x] `build_model` and `build_agent` accept optional `seed`; `run_case` passes `agent_seed + repeat` when `build` accepts `seed`
- [x] `render_summary` includes `## pass^k` when `meta.repeats > 1`
- [x] `evals/compare.py` includes `## Paired comparison` with exact two-sided McNemar `p`-values over shared cases (stdlib `math.comb`, no extra dependencies, no reasons/replies printed)
- [x] `make eval-repeat` forwards `CASE=`, `CASES=`, `FAILED_FROM=`, and `NO_JUDGE=` behind `scripts/with_lock.sh`
- [x] `make verify` passes (no LLM calls in tests; no eval runs by the worker)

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
  - `src/refundtrail/agent.py`: added optional keyword-only `seed: int | None = None` to `build_model` (using `s.agent_seed if seed is None else seed` at `temperature=0`) and `build_agent` (forwarding `seed=seed` to `build_model` when `model is None`).
  - `evals/agent_run.py`: updated `run_case` to compute `get_settings().agent_seed + repeat` and pass `seed=...` only when `"seed"` is in `inspect.signature(build).parameters` (keeping existing fake builders without `seed` working unchanged).
  - `evals/runner.py`: added `_pass_hat_k_section` and appended `## pass^k` to `render_summary` when `meta.repeats > 1`, reporting `All gated metrics` and each active gated metric (`k=1..meta.repeats`, `Cases = counted of total`, excluding `Argument Correctness` and honoring `code_only`) via `pass_hat_k` and `repeat_results` from `evals/compare.py`.
  - `evals/compare.py`: added `PairedMcNemar`, `_mcnemar_p`, `paired_mcnemar` (exact two-sided binomial test over shared decided cases using stdlib `math.comb`, with a case passing when all decided repeats pass), and `_paired_lines` rendering `## Paired comparison` (`Pairs`, `A only (pass→fail)`, `B only (fail→pass)`, `p`) in `render_markdown` without printing reasons or replies.
  - `Makefile` & `docs/runbooks/eval-run.md`: forwarded `$(CASE_ARG) $(CASES_ARG) $(FAILED_FROM_ARG) $(NO_JUDGE_ARG)` in `eval-repeat` behind `scripts/with_lock.sh` and documented `make eval-repeat` with `FAILED_FROM=` and `CASES=` under `## Iterating (D-048)`.
  - `tests/test_agent_wiring.py`, `tests/test_agent_run.py`, `tests/test_runner.py`, `tests/test_compare.py`: added deterministic unit tests (no LLM calls) covering `seed` forwarding, `render_summary` `## pass^k` (`repeats=1`, `repeats=3`, and `--no-judge`), `paired_mcnemar` exact counts/p-values (including `0/0 -> 1.0`, asymmetric flips, and `repeats > 1`), and `## Paired comparison` in `render_markdown`.
- **Check results:**
  - `make verify` passed (`uv run ruff check .`: `All checks passed!`, `uv run ruff format --check .`: `151 files already formatted`, `uv run pytest -q`: exited 0, `[100%]`).
  - `make -n eval-repeat SET=dev AGENT=v1 CASES=c1,c2 FAILED_FROM=r1 CASE=c1 NO_JUDGE=1 N=3 JUDGE=local` printed `scripts/with_lock.sh uv run python -m evals.run_all --set dev --agent v1 --repeat 3 --judge local --case c1 --cases c1,c2 --failed-from r1 --no-judge`.
- **Deviations from the card:**
  - Placed `## Paired comparison` right after `## pass^k` (before `## Metrics`) in `evals/compare.py` so `## Metrics` remains the final metric table in `render_markdown` (existing `test_report_shows_na_and_errors_beside_the_rates` indexes table rows by `| <Metric>`).
- **Requests for other files / contracts:** None. `src/refundtrail/contracts.py` untouched.
- **Follow-ups:** Coordinator/user to run `make eval-repeat SET=dev AGENT=v1 FAILED_FROM=... N=3` (or `CASES=...`) after merge per D-048/D-050.
- **Concepts:**
  - **`pass^k` vs `pass@k` for agent reliability:**
    - *What it is:* `pass@k` measures the probability that at least one of $k$ trials succeeds (optimistic capability), while `pass^k` measures the probability that all $k$ independent trials succeed (consistency/reliability for production use).
    - *Why we used it:* A customer-support refund agent cannot succeed "once out of three tries"; `pass^k` captures whether repeated runs stay reliable across every repeat (`k=1..N`).
    - *Where it lives:* `pass_hat_k` and `repeat_results` in `evals/compare.py`, surfaced in `evals/runner.py` (`_pass_hat_k_section` / `render_summary`) when `meta.repeats > 1` and in `evals/compare.py` (`_pass_hat_k_lines`).
    - *One gotcha:* Changing the denominator as $k$ grows (e.g., dropping cases with an error on repeat 3 only at $k=3$) can make `pass^k` artificially rise with $k$; `repeat_results` fixes that by keeping only cases with a decided verdict in every repeat $0..N-1$.
  - **Exact McNemar's test for paired before/after eval comparisons:**
    - *What it is:* A non-parametric significance test on paired binary outcomes (`both_pass`, `only_a`, `only_b`, `both_fail`), computing the exact two-sided binomial p-value on the discordant pairs ($b = \text{only\_a}$, $c = \text{only\_b}$) under $H_0: P(A \text{ only}) = P(B \text{ only}) = 0.5$.
    - *Why we used it:* Comparing `v0` vs `v1` on the same case set produces paired verdicts, and small sample sizes (e.g. 15–61 cases, often fewer discordant flips) violate asymptotic $\chi^2$ assumptions where an exact binomial test using `math.comb` remains valid.
    - *Where it lives:* `PairedMcNemar`, `_mcnemar_p`, `paired_mcnemar`, and `_paired_lines` in `evals/compare.py`.
    - *One gotcha:* McNemar's test only sees discordant pairs ($b + c$): two runs can differ on only 5 cases (all in B's favor, $p = 0.0625$) and still not reach $p < 0.05$ even if the paired sample has 60 cases total, so report both counts (`only_a`, `only_b`) and `p` rather than treating `p >= 0.05` as proof of no difference.
  - **Per-repeat deterministic seeding at `temperature=0`:**
    - *What it is:* Keeping `temperature=0` across all repeats while offsetting the Ollama RNG seed per repeat (`settings.agent_seed + repeat`, e.g., `42, 43, 44` or `7, 8, 9` with default settings).
    - *Why we used it:* Per D-050, repeat `0` matches single-repeat (`N=1`) runs identically, while repeats `1..N-1` remain reproducible by repeat index instead of repeating the exact same seed (which only probes hardware nondeterminism) or raising `temperature` (which breaks comparability with `temperature=0` baselines).
    - *Where it lives:* `build_model` / `build_agent` in `src/refundtrail/agent.py` and `run_case` in `evals/agent_run.py`.
    - *One gotcha:* Test doubles and custom `AgentBuilder` callables may not accept a `seed` keyword argument, so `run_case` inspects `inspect.signature(build).parameters` before passing `seed`, and `RunMeta.seed` still records the base `settings.agent_seed` (not a list of per-repeat seeds).
