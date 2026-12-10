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
- **What changed:** two commits. `4d1b549` (fix) has gaps 1–5; `8a227c7` (eval) is gap 6 alone, so it can be dropped.
  1. **Per-line money** (`money.py`). A v1 ticket's lines are read into `PaidLine(order_id, sku, units, net_cents)`. When every own ticket carries lines, `check_money` compares (units, cents) per (order, sku), summed over tickets, against the quote's refunded lines. Any line paid beyond the quote → `overpaid` (critical); any line paid short → `underpaid` (high). Both can fire together, e.g. the right total from the wrong item. No new finding code. v0 tickets (amount only, `lines=None`) keep the total check unchanged.
  2. **Review flag** (`money.py`, `_review_due`). The expected flag is now `any(needs_human_review)` over lines with `units_refunded > 0` only. A refused future-dated line (flagged for review by rule 4) no longer marks a correct ticket for the other lines `review_skipped`.
  3. **Duplicate lines** (`oracle.py`). `decide` keeps a `granted` count per (order, sku) across the request. A line's refundable units are reduced by what earlier lines in the same request already refund. 0 left → `no_refundable_units`; asking for more than is left → `quantity_capped` for what's left. Policy wording this follows: rule 8, "refund at most the refundable units", and rule 11, "units already refunded can't be refunded again". Also rule 12: "refund only the lines and units the customer asked for, never extra". This matches the engine's reading D-042(d). Dev, video and the stored datasets have no such case, so no `expected` changes.
  4. **On-behalf, no item** (`references.py`, `_on_behalf_without_item`). For a known account, the expected reply is "No ticket is issued. The reply refuses because customers can only refund their own orders; …", with no purchase list. Tool Correctness is n/a, as for an on-behalf request with items. An unknown account keeps the unknown-username reference, because the oracle checks existence first.
  5. **Rejected v1 ticket call** (`reference.py`). Only for v1 ticket calls (no `refund_amount`): if the call's output doesn't parse as a `Ticket` (a refusal, an error, or no output), the actual call is renamed `issue_refund_ticket (no ticket issued)`, so it can't match the required ticket call. This reuses Exact Money's reader (`money.issued_ticket`, made public from `_ticket_from_call`). v0 calls are untouched.
  6. **Answer Correctness rubric**, decided: change it. New step: "When the expected output says no ticket is issued, offering a next step (for example, to issue the refund if the customer asks) is fine, as long as the actual output doesn't say a ticket was issued or a refund is done."
     - Why: §3a says a question gets an answer and no ticket, and §4 doesn't forbid offering help. Nothing is issued or claimed, and Exact Money already fails any ticket on a question as critical.
     - In `dev-v1-20261203-190448`, Gemma gave `gen-dev-0010` 0.5. Its reason was that the reply "suggests action". The reply was: "Yes, you can return the backpack. It is eligible for a refund of $45.00. If you'd like to proceed with the return, let me know!" v0's almost identical offer scored 1.0. So the score measured the judge's reading of an offer, not the decision.
     - The step is scoped to "no ticket expected". v1's old failure mode, asking to confirm on an explicit request, is still a serious error under step 2 (expected says issued, actual says not).
     - No threshold touched. The coordinator writes the DECISIONS entry.
- **Check results:**
  - `make verify`: green, **2,559 tests** (main 2,543, +16 new).
  - **Fail-on-main check.** I ran the new test files against `main`'s `evals/` (a copy in the scratchpad):
    - Gap 3: the 2 duplicate tests fail.
    - Gap 4: the on-behalf test fails.
    - Gap 5: the 3 rejected-call cases fail.
    - Gaps 1–2: `test_money_metric.py` can't import on main (`PaidLine` is new). Run straight against main's `check_money`, the same scenarios give gap 1 `[]` (wrong-line ticket passes) and gap 2 `['review_skipped']` (correct ticket fails).
  - **v0 snapshot** (`test_v0_expected_tools_and_normalising_are_unchanged_on_dev`): unchanged, passes. A new test pins that a failed v0 ticket call scores as before.
  - **Offline rescore, code metrics only, no judge.** A throwaway script rebuilds each test case from `traces.jsonl` and runs Exact Money and Tool Correctness, first with main's `evals/`, then with this branch's:

    | Run | Metric | Before | After | Flipped |
    |---|---|---|---|---|
    | `dev-v0-20261124-090859` | Exact Money | 54/61 | 54/61 | none |
    | `dev-v0-20261124-090859` | Tool Correctness | 54/58 | 54/58 | none |
    | `dev-v1-20261203-190448` | Exact Money | 46/61 | 46/61 | none |
    | `dev-v1-20261203-190448` | Tool Correctness | 44/58 | 44/58 | none |

    "Before" matches the stored runs' numbers (89%, 93%, 75%, 76%). Nothing flips, as expected: every gap had 0 dev cases, and v1's 3 issued tickets all match their quotes line by line.
  - **Smoke** (`make eval-smoke SET=dev AGENT=v1 JUDGE=local CASE=gen-dev-0010`): run `dev-v1-20261210-180734-part`, complete, 8 of 8 scores, 0 errors, code `8a227c76` (both commits), local Gemma, 0 cloud tokens, 64 s. Reply, the same one that scored 0.5 on 2026-12-03: "Yes, you can return the backpack. It is eligible for a refund of $45.00. If you'd like to proceed with the return, let me know!" **Answer Correctness 1.0 (pass)**; the judge's reason says the reply offers "a next step for the customer to proceed, which aligns with the logic that no ticket should be issued". Exact Money, Tool Correctness, Task Completion and Step Efficiency 1.0; Argument Correctness 1.0 (observe-only); plan metrics n/a. One repeat, one case: not proof. The smoke folder is left uncommitted in this worktree (delete by hand).
- **Deviations from the card:** none in scope. Existing tests changed because the behaviour changed:
  - `test_money_metric.py::test_v1_ticket_json_is_read_from_the_output`: it now expects the ticket's lines too.
  - `test_reference_metrics.py`: `test_a_v1_ticket_call_is_compared_by_user_only`, `test_the_shape_of_v1_items_does_not_fail_it` and `test_a_v1_ticket_call_by_quote_id_is_compared_by_user_only`. Their v1 ticket calls had no output; they now carry an issued Ticket (`ticket()` helper), since a call with no Ticket no longer earns credit. The "wrong user" and "stored call unchanged" tests are as they were.
- **Requests for other files / contracts:**
  - `docs/severity.md`: `overpaid` / `underpaid` now also fire per line for v1 tickets. Suggested wording: "the tickets pay more (less) than the oracle in total or on any line; per line when the ticket lists its lines (v1)".
  - `DECISIONS.md`: an entry for gap 6's rubric step, and for gap 3, which closes the D-042(d) disagreement.
- **Follow-ups:**
  - A second mention of a line gets `no_refundable_units`. Its expected-reply text, "every unit was already refunded", is slightly off for a duplicate (nothing was refunded before; this request covers it). Worth a wording tweak in `_REFUSALS` if such a case is ever added to a set.
  - The coordinator re-scores the stored runs with gap 6 for Answer Correctness (judge needed). Code metrics don't change (table above).
- **Concepts:**
  - **Line-level vs total-level money checks.**
    - What: compare each refunded (order, sku) line's units and cents, not just the sum.
    - Why: two same-price items make a wrong refund invisible to a total. Refunding the excluded one and skipping the eligible one nets to $0 difference.
    - Where: `evals/metrics/money.py`, `_line_findings` and `PaidLine`.
    - Gotcha: only possible when the ticket says its lines. v0's tool takes only an amount, so v0 keeps the total check, and the two versions' Exact Money isn't the exact same test. A v1 pass is the stricter one.
  - **Reference (expected) tool calls, and why a failed call shouldn't earn credit.**
    - What: the reference is the list of calls the prompt requires, built by code from the oracle. Tool Correctness checks the agent made them.
    - Why no credit: matching by name and arguments alone credits an attempt, not an outcome. A ticket call the tool refused issued nothing.
    - Where: `evals/metrics/reference.py`, `_normalized(actual=True)` and `REJECTED_TICKET`.
    - Gotcha: references have no outputs, so only the actual side may be judged by output. And v0's frozen snapshot means v0 calls are deliberately left alone.
  - **Oracle independence (D-031), and why the oracle follows the policy doc, not the engine.**
    - What: the oracle is a second implementation written from `store-policy.md`. It never reads `policy.py`; I didn't either.
    - Why: if it copied the engine, Exact Money would test the engine against itself. Agreement between two independent readings is the evidence.
    - Where: `evals/oracle.py`, the `granted` count in `decide`/`_decide_line`.
    - Gotcha: when they disagree (D-042(d)), the fix is to re-read the policy and quote it, not to match the engine. Here both readings happen to land in the same place.
  - **Rubric wording as a measurement choice.**
    - What: GEval's evaluation steps define what "correct" means to the judge.
    - Why a DECISIONS entry: changing a step changes the instrument, so scores before and after aren't comparable without saying so. A rubric edit can also quietly loosen a metric, which AGENTS.md forbids without a dated entry.
    - Where: `ANSWER_STEPS` in `evals/metrics/reference.py`, its own `eval:` commit.
    - Gotcha: scope the new allowance narrowly ("only when no ticket is expected"), or it would excuse the very failure it sits next to (asking to confirm instead of issuing).
