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
- [x] `evals/calibrate.py` deterministically exports 30 `dev` samples across `v0` and `v1` without exposing judge scores/verdicts/reasons in `labels.csv` or `sheet.md`
- [x] `evals/calibration/labels.csv`, `evals/calibration/sheet.md`, and `evals/calibration/judge_key.json` exist and are reproducible
- [x] `compute_agreement` computes exact confusion matrix, raw agreement, Cohen's $\kappa$, precision, recall, F1, and rejects missing/invalid labels clearly
- [x] `make verify` passes (all tests in `tests/test_calibrate.py` are pure/deterministic, no LLM calls)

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
  - Created `evals/calibrate.py`: stratified deterministic 30-case sampler (`sample_for_labelling`, seeded `42`, refusing non-`dev` runs; selects all 12 `Answer Correctness` failures across the two `D-045` dev runs plus 18 balanced passes split 9/9 across `v0` and `v1`, prioritizing `Exact Money` misses, damage/future-date, fees/caps/multi-line, questions, and refusals before plain passes), blind exporter (`export_sheet`, `render_sheet`) writing `labels.csv`, `sheet.md`, and separate `judge_key.json`, strict CSV label loader (`load_human_labels`, `parse_human_label`), agreement scorer (`compute_agreement`, `render_report`), and CLI (`export` / `score`).
  - Generated and exported the 30-case blind sheet (`evals/calibration/labels.csv`, `evals/calibration/sheet.md`, `evals/calibration/judge_key.json`) with blank `human_label` and `human_notes` columns (18 `v0`, 12 `v1`; 12 judge fails, 18 judge passes; 29 unique `case_id`s).
  - Updated `Makefile` with `calibrate-sheet` and `calibrate-report` targets (plus `.PHONY`).
  - Created `tests/test_calibrate.py` with 20 pure, deterministic unit tests covering sampling, non-`dev` refusal, strict blindness, token parsing/validation errors, exact Cohen's $\kappa$ / confusion-matrix / precision / recall / F1 math + edge cases, CLI round-trip, and reproducibility of the committed `evals/calibration/` artifacts.
- **Check results:**
  - `uv run python -m evals.calibrate export` / `make calibrate-sheet`: exported 30 samples (`CAL-01`..`CAL-30`) to `evals/calibration/`.
  - `uv run pytest tests/test_calibrate.py -v`: `20 passed in 0.68s`.
  - `make verify`: `ruff check .` (All checks passed!), `ruff format --check .` (167 files already formatted), `pytest -q` (100%, zero LLM calls).
- **Deviations from the card:** None.
- **Requests for other files / contracts:** None.
- **Follow-ups:** User reviews `evals/calibration/sheet.md`, fills in `human_label` (`pass`/`fail`) and optional `human_notes` in `evals/calibration/labels.csv`, and runs `make calibrate-report` (or `make calibrate-report OUT=evals/calibration/report.md`) to measure local Gemma `Answer Correctness` agreement against human judgment.
- **Concepts:**
  - **Judge calibration against human labels (why controls aren't enough):**
    - *What it is:* Measuring an LLM judge's pass/fail decisions on real agent outputs against independent human labels using confusion-matrix metrics, Cohen's $\kappa$, precision, recall, and F1.
    - *Why we used it:* Synthetic controls (like our 75-case `D-038` check) test clean, policy-phrased replies, whereas real Qwen agent outputs have messy phrasing, partial explanations, and subtle omissions (`D-038`/`D-045` weak spots); human calibration tells us whether the local Gemma judge actually agrees with policy judgment in the wild.
    - *Where it lives in the code:* `evals/calibrate.py` (`compute_agreement`, `render_report`) and `evals/calibration/`.
    - *Gotcha:* Sampling only random passes would flood the sheet with easy successes; oversampling failures and `Exact Money` / policy edge cases exposes judge blind spots within 30 labels, though raw pass rate on the stratified slice isn't the dataset-wide pass rate.
  - **Blind labelling sheets (preventing anchoring bias):**
    - *What it is:* Separating what the human reads (`sheet.md` + `labels.csv`) from the judge's scores, verdicts, and reasons (`judge_key.json`), and shuffling `v0`/`v1` and pass/fail order (`CAL-01`..`CAL-30`).
    - *Why we used it:* Seeing `score: 0.4` or the judge's rationale beforehand anchors a reviewer toward agreeing with the judge (or reacting against it), inflating or distorting measured agreement.
    - *Where it lives in the code:* `evals/calibrate.py` (`export_sheet`, `render_sheet`, `to_judge_key`) and `evals/calibration/{labels.csv,sheet.md,judge_key.json}`.
    - *Gotcha:* Tool-issued ticket summaries are factual agent behavior (needed to verify "ticket issued or not" in `ANSWER_STEPS`), not judge output, so they belong in `sheet.md`—while judge model names, scores, verdicts, and reasons must stay strictly in `judge_key.json`.
  - **Cohen's $\kappa$ vs raw accuracy under class imbalance:**
    - *What it is:* Chance-corrected agreement $\kappa = \frac{p_o - p_e}{1 - p_e}$, where $p_o$ is observed agreement and $p_e$ is expected agreement by chance given each rater's marginal pass/fail rates.
    - *Why we used it:* When most cases pass (e.g., 58/61 in `v1`), a degenerate "always pass" judge gets ~95% raw agreement just by matching the majority class, whereas $\kappa$ drops toward `0.0` if agreement doesn't beat chance.
    - *Where it lives in the code:* `evals/calibrate.py` (`compute_agreement`).
    - *Gotcha:* When one rater is 100% unanimous and the other agrees completely ($p_e = 1.0, p_o = 1.0$), $(1 - p_e)$ is zero; the implementation must explicitly guard `math.isclose(p_e, 1.0)` and return `1.0` (if `p_o == 1.0`, else `0.0`) rather than dividing by zero.
