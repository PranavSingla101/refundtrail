# Runbook: comparing two runs

`make compare A=<old_run_id> B=<new_run_id>` writes `evals/results/compare-<A>-vs-<B>.md`.

Read it in this order:
1. **Critical error rate** (wrongful refunds, wrong amounts, refunding another user). Any increase blocks the change: no merge, no tag.
2. **pass^k** on held-out, if repeats exist.
3. **Flipped cases:** pass→fail first. For each one, the `eval-analyst` subagent (or you) labels the cause: **agent / dataset / rubric / judge**. Dev and video only: for held-out and attack, count the flips and don't open the cases.
4. **Per-metric averages:** only meaningful when the runs share the same set, seed, judge and pinned date (check `meta.json`; compare refuses mismatched sets).
5. **Judge differences:** if A and B used different judges, the scores aren't directly comparable. Re-score B's stored traces with A's judge first (`make rescore RUN=<B> JUDGE=<A's judge>`).

Write the 3–5 line conclusion into `PROGRESS.md`, and any threshold or metric change into `DECISIONS.md`.
