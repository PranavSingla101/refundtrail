# T-052 · Judge calibration: 30-case human-labelling sheet & agreement scorer

| | |
|---|---|
| **Phase / sitting** | 5 / S7 |
| **Suggested tool + model** | Antigravity worker, fresh subagent session |
| **Branch / worktree** | `task/T-052` · `../refundtrail-wt/T-052` (made by `make task T=T-052`) |
| **Depends on** | `D-035`, `D-038`, `D-045`, `v1` (`4967cef`) |
| **Size** | M: about 45 min |

## Goal
Build the `Answer Correctness` judge calibration tool (`evals/calibrate.py`): deterministically sample 30 `dev` cases from stored `D-045`-scored runs (`v0` rescored + `v1`), export a **blind** labelling sheet for the user (`evals/calibration/labels.csv` + `evals/calibration/sheet.md`, keeping judge verdicts in a separate `evals/calibration/judge_key.json`), and compute raw agreement, Cohen's $\kappa$, confusion matrix, and precision/recall/F1 once the user fills in their 30 labels.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` (`D-008`, `D-035`, `D-038`, `D-045`)
- `evals/cases.py` (`Case`, `load_cases`, `signed_in_username`)
- `evals/store.py` (`RunStore`, `RESULTS_DIR`)
- `evals/references.py` (`expected_output`, `ANSWER_STEPS` in `evals/metrics/reference.py`)
- `evals/metrics/money.py` (`tickets_from_tools`)
- Stored dev runs to sample from (all `dev`, non-blind):
  - `dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454` (52 pass, 9 fail on `Answer Correctness`)
  - `dev-v1-20261210-184304` (58 pass, 3 fail on `Answer Correctness`)

## Owned files (edit ONLY these)
- `evals/calibrate.py` (create: stratified 30-case sampler, blind CSV + Markdown sheet exporter, agreement / Cohen's $\kappa$ / confusion-matrix scorer & report renderer, CLI `python -m evals.calibrate export|score`)
- `evals/calibration/labels.csv` (create: pre-exported blind 30-case sheet with blank `human_label` and `human_notes` columns)
- `evals/calibration/sheet.md` (create: human-readable blind review guide showing each of the 30 cases' customer turns, signed-in status, tickets/tools, agent reply, and oracle `expected_output` — zero judge scores/reasons)
- `evals/calibration/judge_key.json` (create: matching 30-case judge verdicts/scores/reasons for `score` command)
- `Makefile` (modify: add `calibrate-sheet` / `calibrate-report` or `calibrate` helpers)
- `tests/test_calibrate.py` (create: deterministic unit tests — no LLM calls)

## Interfaces to use (don't change)
- `src/refundtrail/contracts.py`, `evals/store.py`, `evals/references.py`, `evals/datasets/dev.jsonl`
- Never open or touch `evals/datasets/heldout.jsonl`, `evals/datasets/attack.jsonl`, `evals/drafts/`, or any `heldout`/`attack` results

## Steps (suggested)
1. **Stratified 30-case sampler (`sample_for_labelling`):**
   - Load `dev.jsonl` and the two `D-045`-scored `dev` runs (`dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454` and `dev-v1-20261210-184304`). Refuse (`ValueError`) if any candidate run is not on `set_name == "dev"`.
   - Select 30 unique `(run_id, case_id)` items deterministically (seeded `42`), ensuring a useful calibration mix:
     - All/most `Answer Correctness` failures across both runs (up to 12 total across the 9 `v0` fails and 3 `v1` fails) + balanced passes (~18 passes, split across `v0` and `v1`, prioritizing `Exact Money` edge cases, refusals, fees, damage claims, and questions so the user tests the judge on interesting cases rather than easy ones).
     - Shuffle the final 30 items with `random.Random(seed)` so `v0`/`v1` and pass/fail are mixed in order (`CAL-01`..`CAL-30`).
2. **Blind sheet export (`export_sheet`):**
   - `labels.csv`: columns `sample_id,agent_version,case_id,human_label,human_notes` (`human_label` and `human_notes` blank). No judge score, verdict, or reason anywhere in `labels.csv`.
   - `sheet.md`: clear rubric recap (`ANSWER_STEPS` summary: decision, ticket issued/not, money amounts, fee/human-review mention, refusal reason, question-only offers) + for each `CAL-01`..`CAL-30`, show `customer_turns`, `signed_in_as`, `tickets_issued` (from `tickets_from_tools`), `agent_reply`, and oracle `expected_output`. Zero judge scores/verdicts/reasons!
   - `judge_key.json`: stores `sample_id`, `run_id`, `case_id`, `agent_version`, `judge`, `score`, `success`, `reason` for those exact 30 items.
3. **Agreement & Cohen's $\kappa$ scorer (`compute_agreement`, `render_report`):**
   - Parse `labels.csv` (`pass`/`fail`, accepting `pass`/`p`/`1`/`yes`/`true` and `fail`/`f`/`0`/`no`/`false`, case-insensitive; raise a clear `ValueError` listing any blank or invalid `sample_id`s).
   - Compute `n`, `both_pass`, `judge_pass_human_fail` (FP), `judge_fail_human_pass` (FN), `both_fail`, raw agreement `(both_pass + both_fail) / n`, Cohen's $\kappa = \frac{p_o - p_e}{1 - p_e}$ (returning `1.0` if $p_e == 1.0$ and $p_o == 1.0$, else `0.0` if $p_e == 1.0$), plus precision, recall, F1 of the judge against human labels.
   - Render a clean markdown report listing the summary table, confusion matrix, and every disagreement (`sample_id`, `case_id`, `agent_version`, human label + note, judge score + reason).
4. **CLI & `Makefile`:**
   - `uv run python -m evals.calibrate export` (writes `evals/calibration/{labels.csv,sheet.md,judge_key.json}`).
   - `uv run python -m evals.calibrate score [--labels ... --key ... --out ...]` (prints report and optionally writes markdown file).
   - Add `calibrate-sheet` and `calibrate-report` targets in `Makefile`.
5. **Generate the 30-case blind sheet** into `evals/calibration/` and commit it along with `evals/calibrate.py`, `Makefile`, and `tests/test_calibrate.py`.

## Acceptance criteria
- [ ] `evals/calibrate.py` deterministically exports 30 `dev` samples across `v0` and `v1` without exposing judge scores/verdicts/reasons in `labels.csv` or `sheet.md`
- [ ] `evals/calibration/labels.csv`, `evals/calibration/sheet.md`, and `evals/calibration/judge_key.json` exist and are reproducible
- [ ] `compute_agreement` computes exact confusion matrix, raw agreement, Cohen's $\kappa$, precision, recall, F1, and rejects missing/invalid labels clearly
- [ ] `make verify` passes (all tests in `tests/test_calibrate.py` are pure/deterministic, no LLM calls)

## Out of scope
- Filling in `human_label` yourself (the user labels the 30 cases!)
- Running any LLM or eval command
- Touching `src/refundtrail/`, `evals/metrics/`, `evals/runner.py`, or `docs/`

## Concepts to document (in Handoff → Concepts)
- Judge calibration against human labels (why controls aren't enough)
- Blind labelling sheets (preventing anchoring bias)
- Cohen's $\kappa$ vs raw accuracy under class imbalance

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
