---
name: eval-run
description: Run RefundTrail evaluations safely (pre-flight, smoke, full run in the background, resume, saving and committing results). Use whenever the coordinator needs eval scores.
---
Follow `docs/runbooks/eval-run.md` exactly. Key points:
- Coordinator only for full runs; cloud judges are off ($0 budget, D-038). Start with `make check-models` and `make eval-smoke`.
- The first time, or after a model change, tell the user the projected time, and wait for an OK (⚠️).
- Run full runs in the background (`make eval SET=…`); the lock prevents overlap. The user needs the Mac usable, so keep concurrency low.
- If it stops early: `make eval-resume RUN=…` later.
- Afterwards: commit `meta.json`/`scores.json`/`summary.md`, run the `eval-compare` skill, and use the `eval-analyst` subagent on the failures **of dev or video only**. For held-out and attack, read `summary.md` and the compare report and nothing else (no traces, reasons or cases).
