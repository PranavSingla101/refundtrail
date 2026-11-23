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
- [ ] `make verify` passes; no network, no LLM in the tests
- [ ] Tests cover: the cloud block on all three paths, the phase order, when each model is freed, changed judge weights
- [ ] A real 2-case run with both models; `ollama ps` sampled during it never shows both
- [ ] A cloud judge asked for by name is refused, with no call made

## Out of scope
- A dollar meter, Groq or Gemini judges, new metrics, rubric changes, the M1 runs.

## Concepts to document (in Handoff → Concepts)
- Judging the judge (controls with known labels)
- Two-phase pipelines under a memory limit
- Failing closed on cost

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
