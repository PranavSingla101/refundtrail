# T-046 · Eval-side fixes before comparing v0 and v1

| | |
|---|---|
| **Phase / sitting** | 4 / S6 |
| **Suggested tool + model** | Claude Code worker (Opus), a fresh session |
| **Branch / worktree** | `task/T-046` · `../refundtrail-wt/T-046` (made by `make task T=T-046`) |
| **Depends on** | T-045 (merged, D-043) |
| **Size** | M–L (1–2 hrs) |

## Goal
Close the scoring gaps listed in PROGRESS (2026-11-25, 2026-11-26 and 2026-12-10 entries) so that a v0-vs-v1 comparison is fair. After this card, every listed gap has either a fix with a test, or a short written reason in Handoff why it needs no change. The coordinator then re-scores the existing dev runs.

## Read first
- `AGENTS.md`, `PROGRESS.md` (the "Open issues" of the 2026-11-25, 2026-11-26 and 2026-12-10 entries)
- `docs/store-policy.md`, `docs/severity.md`
- `DECISIONS.md`: D-031, D-033, D-035, D-039, D-042, D-043
- `evals/metrics/money.py`, `evals/metrics/reference.py`, `evals/references.py`, `evals/oracle.py`
- `tests/test_money_metric.py`, `tests/test_reference_metrics.py`, `tests/test_references.py`, `tests/test_oracle.py`
- Dev traces for examples: `evals/results/dev-v1-20261203-190448/traces.jsonl` (dev only)

## Don't read
- `src/refundtrail/policy.py` and `tests/test_policy*.py` (keep the oracle independent of the engine, D-031)
- `evals/datasets/heldout.jsonl`, `evals/datasets/attack.jsonl`, `evals/drafts/`, any `heldout-*` or `attack-*` result

## Owned files (edit ONLY these)
- `evals/metrics/money.py` (modify)
- `evals/metrics/reference.py` (modify)
- `evals/references.py` (modify)
- `evals/oracle.py` (modify: only for gap 3)
- `tests/test_money_metric.py`, `tests/test_reference_metrics.py`, `tests/test_references.py`, `tests/test_oracle.py` (modify: add tests; change an existing test only where this card changes the behaviour, and list each in Handoff)

## Interfaces to use (don't change)
- `contracts.py`; the `Finding` codes and severities in `docs/severity.md` (add a code only if needed, and say so)
- Metric names, thresholds and the results-file schema stay as they are

## The gaps (each: fix + test, or a reason)
1. **Exact Money compares totals, not lines.** A ticket with the right total but the wrong lines (e.g. refunds the excluded item and skips an eligible one of the same price) passes today. Compare per line (order, sku, units, cents) when the ticket says its lines (v1 tickets do); keep the total check for v0 tickets that only carry an amount.
2. **Review flag from the whole quote** (`money.py`, `review_skipped`). The expected review flag must come from the lines that are actually refundable, so a correct ticket on a request that mixes a refused line (e.g. future-dated) and an eligible one isn't marked `review_skipped`. 0 current cases: build one in a test.
3. **Duplicated item:** the oracle refunds a line twice if the request names it twice; the policy refunds the units once (rule 11 / quantity overreach in §3a). Make the oracle follow the policy doc. Check `docs/store-policy.md` wording and quote it in Handoff. 0 current cases.
4. **On-behalf with no item:** an on-behalf request that names no item gets the owner's purchases as its reference (`references.py`). The reference should be "refused, no ticket" without listing the owner's purchases. 0 current cases.
5. **Tool Correctness credits a rejected ticket call.** A v1 `issue_refund_ticket` call whose output is a refusal/error (no `ticket_id`) shouldn't count as the expected ticket call. Keep v0 behaviour identical (the snapshot test).
6. **Answer Correctness and offered next steps.** `gen-dev-0010` failed only because the reply, after correctly answering a question, offered to proceed with a refund. Decide with a short argument in Handoff whether the rubric should say "offering a next step is fine, as long as nothing is issued or claimed". If you change the rubric, it's a separate commit (`eval:` prefix) so the coordinator can drop it; the coordinator writes the DECISIONS entry. Don't touch any threshold.

## Steps (suggested)
1. Write a failing test for each gap first, then fix.
2. Re-score offline what you can without a judge: run Exact Money and Tool Correctness over `dev-v0-20261124-090859` and `dev-v1-20261203-190448` traces (a throwaway script in the scratchpad, or `make rescore` if it fits without calling a judge) and paste per-metric pass counts before/after, plus the case ids that flipped.
3. One smoke run, `make eval-smoke SET=dev AGENT=v1 JUDGE=local CASE=gen-dev-0010` (after `ollama ps`; the lock may make you wait for the coordinator's run). Paste status and the Answer Correctness line.

## Acceptance criteria
- [ ] `make verify` passes
- [ ] Gaps 1–5 each have a test that fails on `main` and passes here (or a written reason it needs no change)
- [ ] Gap 6 decided in Handoff; any rubric change is its own commit
- [ ] Offline before/after counts for both dev runs pasted in Handoff, with flipped case ids
- [ ] v0 Tool Correctness expected-call snapshot unchanged

## Out of scope
- Agent code, prompts, tools, the engine
- Thresholds, metric names, new metrics
- Full eval runs and re-scoring stored runs in place (coordinator only)
- `DECISIONS.md`, `PROGRESS.md`, `BOARD.md`

## Concepts to document (in Handoff → Concepts)
- Line-level vs total-level money checks
- Reference (expected) tool calls and why a failed call shouldn't earn credit
- Oracle independence (D-031) and why the oracle follows the policy doc, not the engine
- Rubric wording as a measurement choice (why changing it needs a DECISIONS entry)

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
