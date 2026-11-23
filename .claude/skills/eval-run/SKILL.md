---
name: eval-run
description: Run RefundTrail evaluations safely (pre-flight, smoke, full run in the background, quota fallback, saving and committing results). Use whenever the coordinator needs eval scores.
---
Follow `docs/runbooks/eval-run.md` exactly. Key points:
- Coordinator only for full or cloud-judged runs. Start with `make check-models` and `make eval-smoke`.
- The first time, or after a model change, tell the user the projected time and quota use, and wait for an OK (⚠️).
- Run full runs in the background (`make eval SET=…`); the lock prevents overlap. The user needs the Mac usable, so keep concurrency low.
- If it stops on quota or 429: `make eval-resume RUN=…` later. A cloud run never finishes on local Qwen (D-037).
- Afterwards: commit `meta.json`/`scores.json`/`summary.md`, run the `eval-compare` skill, and use the `eval-analyst` subagent on the failures.
