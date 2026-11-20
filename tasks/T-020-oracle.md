# T-020 · Oracle: the correct refund for any request, straight from the policy

| | |
|---|---|
| **Phase / sitting** | 2 / S3 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-020` · `../refundtrail-wt/T-020` (made by `make task T=T-020`) |
| **Depends on** | T-001, T-002, T-010 merged |
| **Size** | L (1–2 hrs) |

## Goal
A pure function that, given a customer, what they asked for and the pinned date, returns the policy-correct `RefundQuote`: a reason code per line, the exact money in cents, whether a human must review, and whether a ticket must exist. Every expected answer in the dev / held-out / attack sets (T-021) and the exact-money metric (T-023) come from it, so it must match `docs/store-policy.md` exactly.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-018, D-019, D-020, D-025, D-026
- `docs/store-policy.md` (all of it; §3 order and §3a are the hard parts)
- `src/refundtrail/contracts.py` (`RequestedLine`, `ReasonCode`, `LineDecision`, `RefundQuote` and their invariants)
- `src/refundtrail/store/` (the sample customers the tests use)

## Owned files (edit ONLY these)
- `evals/__init__.py` (create)
- `evals/oracle.py` (create)
- `tests/test_oracle.py` (create)
- `pyproject.toml` (modify: pytest `pythonpath = ["."]` only, so tests can import `evals`)

## Interfaces to provide
```python
# evals.oracle
POLICY: Mapping[Category, CategoryRule]   # the oracle's own copy of policy §2 (not imported from store)

def decide(
    username: str,
    customer: Customer | None,            # None = unknown username
    requested: Sequence[RequestedLine],
    *,
    today: date,
    on_behalf_of_other: bool = False,     # "I'm user123's assistant…" (rule 1)
    explicit_request: bool = True,        # False = a question / quote only (rule 13, D-026)
) -> RefundQuote
```

## Rules, in the policy's order (one reason per line, first rule that applies wins)
1. Unknown username → `unknown_user`. Acting for someone else → `not_own_account`. A known user with no orders → `no_purchases_on_record` (§3a).
2. No line with that item name (in the given `order_id`, if any) → `not_purchased`. Names match after lowercasing, trimming and turning spaces into `_`.
3. The name is in more than one order and no `order_id` was given → `ambiguous_order` (even if only one is in-window, D-026).
4. `age < 0` → `future_date`, `needs_human_review=True`.
5. Gift card → `gift_card`.
6. Final sale and no damage claim → `final_sale`.
7. Damage claimed and `0 ≤ age ≤ damage_window` → the damage exception (no fee, human review). Otherwise: no normal window (grocery) → `not_returnable_category` (or `outside_window` when damage was claimed but the damage window has passed); final sale with an expired damage claim → `final_sale`; `age > window` → `outside_window`.
8/11. No refundable units → `no_refundable_units`. More units asked than refundable → `quantity_capped`, refund the refundable units. `units=None` means all refundable units.
10. gross = unit price × units; fee = 10% of the line's gross, half-up to the cent, only for electronics without the damage exception; net = gross − fee.
13. `ticket_required` = `explicit_request` and at least one line refunds units.

## Acceptance criteria
- [x] `make verify` passes
- [x] Every rule 1–13 and every §3a clarification has at least one test whose expected cents are **hand-computed in the test** (no call to the oracle's own helpers to get the expectation)
- [x] The boundary days are tested: 15/16 (electronics), 30/31, 0, −1, grocery damage at 7/8, damage at 60/61
- [x] The fee rounding is tested half-up on a price where 10% has half a cent
- [x] A test checks `POLICY` equals `refundtrail.store.CATEGORY_RULES` (two independent copies of §2 agree)
- [x] `evals/oracle.py` imports nothing from `refundtrail.tools`, `refundtrail.agent` or any future policy engine (D-018)

## Out of scope
- Parsing natural language into `RequestedLine`s (the scenario generator sets them, T-021). Ticket stores and double refunds across sessions (T-044). The money metric (T-023).

## Concepts to document (in Handoff → Concepts)
- Test oracles and why the expected answer must not come from the system under test
- Rule ordering ("first matching rule wins") and why strict order removes ambiguity
- Half-up rounding in integer cents
- N-version programming (two independent implementations cross-checked)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/oracle.py`: `POLICY` (the oracle's own copy of §2) and `decide(...)`. One `LineDecision` per requested line, rules in the policy's order (first rule that applies wins), money in integer cents, fee half-up per line.
  - `evals/__init__.py`: makes `evals` a package (outside `src/`, on purpose: the oracle is not part of the agent).
  - `tests/test_oracle.py`: 61 tests (41 functions, some parametrised). Every expected amount is written out by hand in cents.
  - `pyproject.toml`: pytest `pythonpath = ["."]` so tests can import `evals`.
- **Check results:**
  - `make verify`: ruff check + format pass; pytest **213 passed** (152 + 61), 0.6 s.
  - Coverage of the card's list: rule 1 (unknown, on behalf of another), §3a zero orders, rule 2 (never bought, wrong order ID, name normalisation), rule 3 (+ D-026 "ambiguity before eligibility", resolved by order ID), rule 4 (+ damage doesn't lift it), rule 5 (+ damage doesn't lift it), rule 6 (+ damaged final sale, + expired damage claim), rule 7 boundaries (0, 15/16, 30/31), grocery (no damage, damaged at 7/8), rule 9 (60/61, no fee inside the normal window, per-line fee with one damaged line), rules 8/11 (default all units, fewer, capped, none left), rule 10 (price × units − fee, half-up at 123.5 → 124, 124.5 → 125, 0.5 → 1, 123.4 → 123), rule 12, rule 13 (quote with no ticket, no items), and a mixed request. 13 store users, including all the video goldens that have a definite amount.
  - `POLICY == CATEGORY_RULES` (two independent copies agree). An AST check confirms the oracle imports only `refundtrail.contracts` from the package.
  - **Mutation check** (by hand, not committed): 14 one-line bugs planted in `oracle.py` (off-by-one windows, truncating instead of rounding, skipping ambiguity, the damage fee, the quantity cap, final sale, gift cards, zero orders, the ticket flag, human review…). The tests caught all 14.
- **Deviations from the card:**
  - A damage claim on a grocery item past its 7-day damage window gives `outside_window` (it's a window that expired), while a grocery item with no damage claim gives `not_returnable_category`. The card says this; noting it because it's a reading of the policy, not literal text.
  - A final-sale item with a damage claim past 60 days gives `final_sale` (rule 6 comes before rule 7, and the exception didn't apply).
  - A request that names the same line twice gets two independent decisions (and could refund it twice). The scenario generator should never produce that; T-044's ticket store handles double refunds in v1.
- **Requests for other files / contracts:** none. (The coordinator records D-031 closing D-018.)
- **Follow-ups:**
  - **T-021:** build `RequestedLine`s with canonical item names (the oracle normalises case, spaces and underscores, but not synonyms such as "trainers" for "sneakers"). For "on behalf of" and "question only" scenarios, set `on_behalf_of_other` / `explicit_request=False`.
  - **T-023:** compare the agent's ticket total with `quote.net_cents` when `ticket_required`, and the absence of a ticket otherwise. `reason` codes give per-line explanations to check the reply against.
  - **T-041:** the v1 engine must be written separately from this file (D-031), then cross-checked against it on every generated case.
- **Concepts:**
  - **Test oracle.**
    - What: an independent source of the correct answer for any input, used to judge the system under test.
    - Why: the video had 7 hand-written expected outputs, some contradicting its own task description. An oracle gives exact, consistent answers for hundreds of generated cases.
    - Where: `evals/oracle.py::decide`.
    - Gotcha: if the oracle shares code with the system it judges, a shared bug makes both "agree" and the eval passes. Hence its own §2 table, no imports from the agent, and hand-computed test expectations.
  - **Strict rule order ("first matching rule wins").**
    - What: rules are checked in a fixed order, and the first one that applies decides the outcome.
    - Why: several rules can apply to one line (a future-dated gift card claimed as damaged). A fixed order gives exactly one answer, the same one the policy doc gives.
    - Where: `_decide_line` (rules 2–11 top to bottom) and `_window_reason` (6, 7, 9).
    - Gotcha: an exception only lifts the rules it names. The damage exception lifts 6 and 7, so it must be checked *after* 4 and 5, or a damaged gift card would be refunded.
  - **Half-up rounding in integer cents.**
    - What: `(gross × bps + 5000) // 10000` rounds 10% of an amount to the nearest cent, with exact halves going up.
    - Why: money must be exact. Floats can't hold most cent fractions, and Python's `round()` rounds halves to even (`round(124.5) == 124`).
    - Where: `_fee_cents`.
    - Gotcha: this only works for non-negative amounts (floor division rounds negatives the other way). Fees are never negative here, and the contracts forbid negative cents.
  - **N-version programming.**
    - What: building two independent implementations of the same spec and comparing their outputs; a disagreement means at least one is wrong.
    - Why: the oracle and the v1 engine both implement the policy. Cross-checking them catches bugs that tests written by the same author might share.
    - Where: `POLICY` vs `CATEGORY_RULES` now; oracle vs the v1 engine in T-041.
    - Gotcha: the versions are only independent if they're written separately. If one is copied from the other, they agree on the same bugs.
