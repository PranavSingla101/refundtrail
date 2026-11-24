---
name: eval-compare
description: Compare two RefundTrail eval runs and write the conclusion into PROGRESS.md. Use after every full run, and before any tag or merge that changed agent behaviour.
---
Follow `docs/runbooks/compare.md`. Run `make compare A=<old> B=<new>`. Read the critical error rate first; any increase blocks the change. Then pass^k, then the flipped cases (dev and video only: send them to the `eval-analyst` subagent; held-out and attack: count them, don't open them), then the per-metric averages (only if the set, judge, seed and date match). Write 3–5 lines into `PROGRESS.md`, and any metric or threshold change into `DECISIONS.md`.
