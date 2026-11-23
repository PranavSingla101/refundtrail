# T-034 · Local Gemma judge, two-phase runs, no unpaid cloud calls

| | |
|---|---|
| **Phase / sitting** | 3 / S5 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-034` · `../refundtrail-wt/T-034` (made by `make task T=T-034`) |
| **Depends on** | T-030, T-032 merged |
| **Size** | M (about 1 hr) |

## Goal
Every default eval costs $0: the judge is local `gemma4-26b-iq4`, only one 14 GB model is in memory at a time, and no command can reach a cloud judge while `EVAL_BUDGET_USD` is 0.

## Why
Ollama's pricing page (read 2026-11-23) lists no free cloud usage, so D-005's free tier no longer holds. On 75 controls with labels fixed beforehand, Gemma graded 72 right and Qwen 65 (numbers in D-038).

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-005, D-034, D-037
- `evals/judges.py`, `evals/runner.py`, `evals/run_all.py`, `evals/rescore.py`, `evals/provenance.py`

## Owned files (edit ONLY these)
- `src/refundtrail/config.py`, `evals/judges.py`, `evals/runner.py`, `evals/run_all.py`, `evals/rescore.py`, `evals/provenance.py` (modify)
- `tests/test_judges.py`, `tests/test_runner.py`, `tests/test_config_clock.py` (modify)
- `scripts/check_models.sh`, `scripts/with_lock.sh` (comment only), `.env.example` (modify)

## Rules
- Default judge and `JUDGE=local`: `gemma4-26b-iq4:latest` (`LOCAL_JUDGE_MODEL`), whatever an old `.env` says about fallbacks.
- A chain with a cloud judge is refused while `EVAL_BUDGET_USD` is 0, wherever it's built (new run, resume, re-score). `check_models.sh` doesn't ping one either.
- The budget is a switch, not a meter: before any paid run, a dollar cap is needed (not in this card).
- A run does every agent run and code check first, then frees the agent's model, then judges. A resume that must run the agent frees the judge first.
- The local judges' weights are recorded, and a resume with other weights is refused.

## Acceptance criteria
- [x] `make verify` passes; no network, no LLM in the tests
- [x] Tests cover: the cloud block on all three paths, the phase order, when each model is freed, changed judge weights
- [x] A real 2-case run with both models; `ollama ps` sampled during it never shows both
- [x] A cloud judge asked for by name is refused, with no call made

## Out of scope
- A dollar meter, Groq or Gemini judges, new metrics, rubric changes, the M1 runs.

## Concepts to document (in Handoff → Concepts)
- Judging the judge (controls with known labels)
- Two-phase pipelines under a memory limit
- Failing closed on cost

---

## Handoff (the worker fills this in)
- **What changed:**
  - `config.py`: default judge `gemma4-26b-iq4:latest`, no fallbacks, new `LOCAL_JUDGE_MODEL`.
  - `judges.py`: `require_budget` / `CloudNotAllowed` (called wherever a chain is built), `unload`.
  - `runner.py`: two phases; `run_all.py`: `memory_swaps`, and the agent model is checked too.
  - `provenance.py`: the local judges' weights (`judge_digests`), checked on resume; `rescore.py` records its own.
  - `check_models.sh`: one model at a time, 16k context, no cloud ping on a $0 budget.
- **Check results:**
  - `make verify`: ruff passes; pytest **707 passed** (676 + 31). No network, no LLM.
  - **Mutation check** (by script, not committed): 31 of 32 one-line bugs caught; a test was added for the last.
  - **Real run**, 3 dev cases, agent Qwen, judge Gemma: complete, 24 of 24 scores, 0 errors, 0 cloud tokens, 125 s. `ollama ps` sampled once a second: 17 times Qwen, 96 times Gemma, 11 times nothing, **never both**.
  - `make eval-smoke JUDGE=gpt-oss:120b-cloud`: refused, exit 2, no run folder and no call.
  - **Timing:** agent 6 s per case (10 s cold), judge about 33 s per case. 61 dev cases: about 40 minutes (projected).
- **Judge comparison** (before this card; script not committed; 75 dev controls with labels fixed first, run twice with identical scores):

  | | Gemma | Qwen |
  |---|---|---|
  | Answer Correctness: right replies passed | 24 of 25 | 17 of 25 |
  | Answer Correctness: wrong replies failed | 45 of 45 | 45 of 45 |
  | Task Completion: right runs passed | 3 of 3 | 1 of 3 |
  | Task Completion: claimed but missing tickets failed | 0 of 2 | 2 of 2 |

  The controls are ours and use the policy's wording, so real replies will be harder. Argument Correctness, Step Efficiency and the plan metrics weren't compared.
- **Deviations from the card:** the run used 3 cases, not 2. The agent's model is refused too when it's a cloud model.
- **Requests for other files / contracts:**
  - `DECISIONS.md`: **D-038**. Docs that still describe the free tier or the cloud judge: `AGENTS.md`, `PLAN.md`, `docs/models.md`, `docs/runbooks/eval-run.md`, the `eval-run` skill.
- **Follow-ups:**
  - **Task Completion depends on wording for "which order?" replies (5 of 61 dev cases).** The agent made the same right decision in 7 runs, worded three ways. Gemma scored one wording 0.9 and the other two 0.5 (each re-judged 3 times, always the same); Qwen gave 0.2 to every one it judged. The 3-of-3 in the table above used the wording that passes. Nothing was changed for it: decide *before M1* whether to report it as is or make it n/a for cases whose right answer is a question (a metric change, D-entry).
  - **Task Completion believes false claims:** Gemma gave 1.0 to both runs with the ticket removed. Exact Money reports those as `missing_ticket` (high).
  - **The agent isn't fully repeatable:** temperature 0 and a fixed seed still gave three wordings for one case. T-050's repeats will vary after all.
  - **Step Efficiency failed all 3 cases**, for `get_today_date` before asking which order and for `calculate_right_refund`. The first is fair (guideline 3); the prompt calls the second optional.
  - One right reply to a question (draft-edge-groc-001, damaged coffee) failed with both judges: check the expected-output wording for question cases with a hold.
  - Before any paid run: a real dollar cap, since the budget is only a switch.
- **Concepts:**
  - **Judging the judge.**
    - What: grade the grader on replies whose right grade is known.
    - Why: a score is only worth what its judge is worth. Qwen failed 8 of 25 right replies.
    - Where: the table above; T-052 repeats it with human labels.
    - Gotcha: controls can flatter. Ours used one wording of a reply, and two other wordings of the same right answer fail.
  - **Two-phase pipelines under a memory limit.**
    - What: do all the work of one model, unload it, then load the next.
    - Why: two 14 GB models don't fit next to a usable Mac, and swapping per case would reload 61 times.
    - Where: `execute`, `memory_swaps`, `unload`.
    - Gotcha: on resume the *other* model may be loaded first, so each phase frees the one it doesn't need.
  - **Failing closed on cost.**
    - What: paid calls are refused unless someone turned them on.
    - Why: a free service became paid and nothing would have stopped us; the $0 setting was read but never enforced.
    - Where: `require_budget`.
    - Gotcha: `nan <= 0` is False, so "refuse if at most zero" lets NaN through; check "allow only if above zero".
