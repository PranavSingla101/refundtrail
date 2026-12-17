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
- **What changed:** `README.md` (headline table, two charts, Mermaid diagrams of the agent and the eval pipeline, findings, known limits, quick start, repo map); `docs/eval-card.md`; `scripts/make_charts.py` + `make charts` drawing `docs/img/critical-error-rate.svg` and `docs/img/exact-money.svg` from the committed final runs (standard library only); R10: `docs/resume-bullets.md` refreshed to the final numbers, AGENTS.md summary mentions v0/v1 and the final write-ups.
- **Check results:** `make verify` passes (2,833 tests). `make charts` run twice gives identical SVGs, and the script refuses to draw unless its critical and Exact Money counts equal each run's `summary.md`. Spot checks: `tests/test_policy_vs_oracle.py` 1,534 passed (1,533 comparisons + 1 coverage check); attack set has 10 types × 4.
- **Deviations from the card:** none. The charts were not looked at in a browser (local preview server not allowed); layout checked from coordinates only.
- **Requests for other files / contracts:** `tasks/_TEMPLATE`-style doc `CLAUDE.md`/`PLAN.md` untouched. Held-out and attack described from summaries and compare reports only.
- **Follow-ups:** demo GIF (user records `make demo`); LICENSE before going public (M3); check the charts and Mermaid render on GitHub after the push.
- **Concepts:**
  - *Eval card:* a model-card-style page for an evaluation: what was tested, on which data, with which judge, results, and what the numbers don't show. Used so a reader can judge the claims. In `docs/eval-card.md`. Gotcha: the limits section matters as much as the results; leaving out "dev was tuned on" makes the dev numbers look better than they are.
  - *Reporting one-run results honestly:* with one run per case, say so, give paired p-values (McNemar on the same cases), and lead with the set you didn't tune on. Used for the README table. In `README.md`, `evals/compare.py`. Gotcha: a big percentage gain on a small set can still be non-significant (dev Exact Money, p = 0.07).
