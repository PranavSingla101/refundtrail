# T-058 · Tell the conversational metrics the store policy

**Phase / sitting:** 5 / S8 · **By:** Claude (coordinator) · **Branch:** `task/T-058` · **Decisions:** D-052, D-053

## Goal
Stop the 4 conversational metrics failing correct conversations, without letting bad ones pass.

## Handoff
- **What changed:** `evals/metrics/conversation.py` (new), `evals/conversation_controls.py` (new), `--rescore` in `evals/multiturn.py`, two `make` targets, tests, runbook.
- **Check results:** see `docs/T-058-conversation-metrics.md`.
- **Follow-ups:** Knowledge Retention and Role Adherence became observe-only (D-053). Still open: fix the agent on `mt-dev-0005` and `mt-dev-0008`.
- **Concepts:**
  - **Negative controls:** bad inputs a metric must fail. Used because a looser metric and a fixed one look the same on good conversations. In `evals/conversation_controls.py`. Gotcha: they show it catches these mistakes, not every mistake.
  - **Re-scoring stored runs:** judging saved replies again without the agent, so a score change can only come from the metric. In `rescore_multiturn`. Gotcha: tuning repeatedly on the same saved run overfits to it.
