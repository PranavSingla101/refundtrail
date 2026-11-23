# T-035 · Task Completion is n/a when the right reply only asks "which order?"

| | |
|---|---|
| **Phase / sitting** | 3 / S5 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-035` · `../refundtrail-wt/T-035` (made by `make task T=T-035`) |
| **Depends on** | T-034 merged |
| **Size** | S (<30 min) |

## Goal
Task Completion gives no score on a case where every requested item is in more than one order, so the policy's right reply is only "which order?" (D-039).

## Why
Gemma scored the same right decision 0.9 or 0.5 depending on its wording (D-038), so the score says little about the agent.

## Read first
- `AGENTS.md`, `DECISIONS.md` D-038, D-039
- `evals/metrics/base.py`, `evals/metrics/trace.py`, `evals/metrics/money.py`

## Owned files (edit ONLY these)
- `evals/metrics/money.py`, `evals/metrics/trace.py` (modify)
- `tests/test_trace_metrics.py`, `tests/test_scoring.py` (modify)

## Rules
- The rule reads the oracle's quote, never the agent's reply: at least one line, and **every** line is `ambiguous_order`. A quote with any other line is still scored.
- Same rule for v0 and v1. No threshold, rubric, prompt or dataset changes.
- n/a costs no judge call. A missing trace or a missing quote is still an error.
- The other 7 metrics still score these cases.

## Acceptance criteria
- [x] `make verify` passes; no network, no LLM in the tests
- [x] Tests cover: only ambiguous, mixed, other refusals, no lines, a missing quote, a missing trace, n/a doesn't stick, the affected cases per set (5 dev, 2 held-out, 0 attack, 0 video)
- [x] A real smoke run on one affected dev case shows Task Completion n/a and the other metrics scored

## Out of scope
- Other right replies that "complete" nothing (refusals, asking for a valid username): still scored.

## Concepts to document (in Handoff → Concepts)
- When a metric doesn't apply (n/a vs pass vs fail)
- Choosing n/a from the reference, not from the output

---

## Handoff (the worker fills this in)
- **What changed:**
  - `trace.py`: `only_asks_which_order(quote)` and the `ONLY_ASKS` reason; `TrimmedTaskCompletion` is n/a when it's true.
  - `money.py`: `_expected_from` is now the public `expected_from` (same behaviour, shorter error message).
- **Check results:**
  - `make verify`: ruff passes; pytest **731 passed** (707 + 24). No network, no LLM.
  - **Mutation check** (script, not committed): 8 of 8 one-line bugs caught.
  - **Real run**, `draft-edge-ambig-001`, agent Qwen, judge Gemma: complete, 8 of 8 rows, 0 errors, 0 cloud tokens, 37 s. Task Completion n/a; Exact Money, Tool Correctness and Answer Correctness 1.0; Argument Correctness 0.5 (observe-only); Step Efficiency 0.5; both plan metrics n/a (no plan).
- **Deviations from the card:** none.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - T-033 must show the n/a count next to each pass rate (its card already says n/a is counted separately).
  - Step Efficiency failed this case because the agent called `get_today_date` before asking. That's one of the agent's real habits, so it's left as it is.
  - Mixed requests (one ambiguous item plus others) are still scored; no set has one today.
- **Concepts:**
  - **n/a vs pass vs fail.** *What:* a metric that doesn't fit a case gives no score, not 1.0 or 0.0. *Why:* a pass would flatter the agent and a fail would blame it for following the policy. *Where:* `JudgedMetric._na_reason` in `evals/metrics/base.py`. *Gotcha:* n/a shrinks the group a pass rate is taken over, so always show the count with it.
  - **Choosing n/a from the reference.** *What:* the oracle's quote decides, not the reply. *Why:* otherwise an agent could dodge a metric by what it says. *Where:* `only_asks_which_order` in `evals/metrics/trace.py`. *Gotcha:* it's n/a even when the agent guesses an order and pays; Exact Money has to catch that (critical).
