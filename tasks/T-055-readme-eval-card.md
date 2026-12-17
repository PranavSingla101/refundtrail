# T-055 · README, eval card and results charts

| | |
|---|---|
| **Phase / sitting** | 5 / S10 |
| **Suggested tool + model** | Claude (coordinator) |
| **Branch / worktree** | `task/T-055` · `../refundtrail-wt/T-055` (made by `make task T=T-055`) |
| **Depends on** | the final judged runs (`7de4fa3`) |
| **Size** | L: 1–2 hrs |

## Goal
A stranger who opens the repo understands in two minutes what the agent does, how it is evaluated, and what changed from v0 to v1, with real numbers, and can run it. The eval card states what the numbers do and don't show.

## Read first
- `AGENTS.md`, `PROGRESS.md` (S9 final-runs entry), `PLAN.md` (definition of done)
- `docs/store-policy.md`, `docs/severity.md`, `docs/T-042-attack-report.md`, `docs/models.md`, `evals/calibration/report.md`
- The four final compare reports in `evals/results/compare-*` (held-out, dev, attack vs v0)

## Owned files (edit ONLY these)
- `README.md` (create)
- `docs/eval-card.md` (create)
- `docs/img/*.svg` (create)
- `scripts/make_charts.py` (create)
- `Makefile` (modify: add a `charts` target only)
- `docs/resume-bullets.md` (modify, R10)
- `AGENTS.md` (modify: the "What this project is" summary only, R10)

## Steps (suggested)
1. `scripts/make_charts.py`: read `scores.json` of the final v0/v1 runs and write SVG bar charts (critical error rate, Exact Money pass rate per set). Standard library only; numbers must match each run's `summary.md`.
2. README: what it is, architecture diagram (Mermaid), headline results table and charts, how the evaluation works, findings, known limits, quick start, repo map.
3. `docs/eval-card.md`: data, metrics, judge and its calibration, results, limits, how to reproduce.
4. R10: refresh `docs/resume-bullets.md` numbers and the AGENTS.md summary.

## Acceptance criteria
- [ ] Every number in README, eval card and resume bullets traces to a committed file
- [ ] `make charts` regenerates identical SVGs; chart numbers equal `summary.md`
- [ ] Held-out and attack described from summaries and compare reports only
- [ ] `make verify` passes

## Out of scope
- Demo GIF (needs a screen recording; left to the user, noted in README)
- Any agent, eval or metric change; new runs
- LICENSE and making the repo public (M3, user decides)

## Concepts to document (in Handoff → Concepts)
- Eval card (model-card style reporting)
- Reporting one-run results honestly (uncertainty, McNemar p-values)

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
