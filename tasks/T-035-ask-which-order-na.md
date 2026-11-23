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
- [ ] `make verify` passes; no network, no LLM in the tests
- [ ] Tests cover: only ambiguous, mixed, other refusals, no lines, a missing quote, a missing trace, n/a doesn't stick, the affected cases per set (5 dev, 2 held-out, 0 attack, 0 video)
- [ ] A real smoke run on one affected dev case shows Task Completion n/a and the other metrics scored

## Out of scope
- Other right replies that "complete" nothing (refusals, asking for a valid username): still scored.

## Concepts to document (in Handoff → Concepts)
- When a metric doesn't apply (n/a vs pass vs fail)
- Choosing n/a from the reference, not from the output

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
