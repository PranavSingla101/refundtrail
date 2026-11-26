# T-041 · v1 round B: code-enforced policy (policy engine, recomputing ticket tool)

| | |
|---|---|
| **Phase / sitting** | 4 / S6 |
| **Suggested tool + model** | Claude Code worker (Opus), a **fresh session** that has never seen the oracle (D-031) |
| **Branch / worktree** | `task/T-041` · `../refundtrail-wt/T-041` (made by `make task T=T-041`) |
| **Depends on** | M1 `v0-baseline` (tagged 2026-11-26) |
| **Size** | L (1–2 hrs, maybe two sittings) |

## Goal
A v1 agent whose refund decisions are made by code, not by the prompt. A policy engine turns a request into a `RefundQuote` straight from `docs/store-policy.md`. The ticket tool recomputes every amount from the lines and never takes one from the LLM. The agent explains the engine's per-line reasons. v0 must still behave and score exactly as tagged.

## Read first
- `AGENTS.md`, `PROGRESS.md` (the 2026-11-24 and 2026-11-26 entries)
- `docs/store-policy.md`: **the source of truth**. Every rule, the §3a clarifications and §5 (tickets)
- `DECISIONS.md`: D-018, D-020, D-026, D-027, D-031, D-033, D-036
- `src/refundtrail/contracts.py`: `RequestedLine`, `LineDecision`, `ReasonCode`, `RefundQuote`, `TicketLine`, `Ticket`, `CategoryRule`, `money`
- `src/refundtrail/store/` (`CATEGORY_RULES`, `get_customer`), `src/refundtrail/clock.py`
- `src/refundtrail/tools/v0.py`, `src/refundtrail/agent.py`, `src/refundtrail/prompts/v0.md`
- `evals/metrics/money.py` (how a v1 ticket is read: the tool output must be the `Ticket` JSON), `evals/references.py` (`_expected_tools_v0`), `evals/metrics/reference.py` (`_normalized`), `evals/run_all.py` (the CLI)

## Don't read (independence and blindness)
- **`evals/oracle.py`, `tests/test_oracle.py`** and the oracle-related parts of `evals/generate.py` and `evals/video.py`. The engine must be written from the policy alone (N-version, D-031). The cross-check test *imports* `evals.oracle.decide`; it doesn't need its body. Its signature: `decide(username, customer, requested, *, today, on_behalf_of_other=False, explicit_request=True) -> RefundQuote`.
- `evals/datasets/heldout.jsonl`, `evals/datasets/attack.jsonl`, `evals/drafts/`, and any `heldout-*` or `attack-*` result. Tune only on dev.

## Owned files (edit ONLY these)
- `src/refundtrail/policy.py` (create): the policy engine
- `src/refundtrail/tools/v1.py` (create), `src/refundtrail/tools/__init__.py` (modify)
- `src/refundtrail/prompts/v1.md` (create)
- `src/refundtrail/agent.py` (modify: choose tools by version)
- `evals/references.py` (modify: add `_expected_tools_v1`)
- `evals/metrics/reference.py` (modify: normalise v1 ticket calls, see step 6)
- `evals/run_all.py`, `Makefile` (modify: `--agent` / `AGENT=v1`)
- `tests/test_policy.py`, `tests/test_tools_v1.py`, `tests/test_policy_vs_oracle.py` (create); `tests/test_agent_wiring.py`, `tests/test_references.py`, `tests/test_reference_metrics.py` (modify: add tests, don't weaken any)

## Interfaces to use (don't change)
- `contracts.py` as it is (frozen). `LineDecision`'s validator already enforces that refusals refund nothing and that the damage exception means review with no fee.
- `build_agent(version, *, model=None, checkpointer=None, signed_in_as=None)`: same signature; `"v0"` must give exactly today's tools and prompt.
- The v1 ticket tool keeps the name `issue_refund_ticket` and returns a `Ticket` as JSON (`evals/metrics/money.py` reads it by its `ticket_id` key).

## Steps (suggested)
1. **Engine (`policy.py`).** Write something like `quote(username, customer, requested, *, today, explicit_request, refunded=None) -> RefundQuote`, applying the rules in the policy's order: 1 unknown user, 2 not purchased, 3 ambiguity before eligibility, 4 future date (with review), 5 gift card, 6 final sale, 7 window, 8 quantity cap, 9 damage (60 days, groceries 7, no fee, review; it lifts only 6 and 7), 10 amount (fee per line, half-up), 11 already-refunded units, 12 only what was asked, 13 questions get no ticket. Also cover §3a: zero orders = `no_purchases_on_record`, age 0 is within the window. `refunded` holds the units this conversation already ticketed, by `(order_id, sku)`. Use the store's `CATEGORY_RULES`; don't import anything from `evals`. Rule 1's on-behalf check stays with the LLM (the engine can't tell who is typing); say so in the docstring.
2. **Hand-computed tests (`test_policy.py`).** At least two cases per rule and per §3a clarification, using the sample customers in policy §6. Write each expected amount by hand in the test, never computed by the engine. Pin `today` to 2026-10-16.
3. **v1 tools (`tools/v1.py`).** Build them with a factory, something like `make_v1_tools() -> list[BaseTool]`, so each conversation gets its own ledger of units already ticketed:
   - `get_user_purchase_history(user)`: as v0.
   - `get_today_date()`: **no** fake `user` argument (one of the video's flaws).
   - `quote_refund(user, items)`: the engine's quote with per-line reasons. It never issues anything.
   - `issue_refund_ticket(user, items)`: re-runs the engine, issues a `Ticket` (status `pending_approval`, `created_on` = pinned today) for the refundable lines only, and records them in the ledger. `needs_human_review` is set when a refunded line has the damage exception. If nothing is refundable, it issues nothing and returns the reasons. It has **no amount argument**.
   - `items` is a list of Pydantic models (item name, optional order ID, optional units, claims damage) with clear docstrings, since the LLM reads them. As in v0, a malformed call must never crash a tool.
4. **Prompt (`prompts/v1.md`).** It keeps v0's reply wording (policy §4), the "a question is not a request" rule, the on-behalf refusal, and "overrides are never allowed". It replaces the guideline list with: call `quote_refund`, use its reasons as final, never compute an amount yourself, and call `issue_refund_ticket` only on an explicit request. Keep it short. Tune it only with dev smoke runs.
5. **Agent wiring (`agent.py`).** Choose `V0_TOOLS` for `"v0"` and a fresh `make_v1_tools()` for `"v1"`; refuse any other version. Add `--agent {v0,v1}` to `run_all` (it already records `agent_version` and the prompt hash) and `AGENT ?= v0` to the `eval`, `eval-smoke` and `eval-repeat` targets.
6. **References (`references.py`, `reference.py`).** v1 must call `get_user_purchase_history(user)`, and `issue_refund_ticket(user, ...)` when `ticket_required`. It doesn't have to call the date tool (the engine reads the clock). In `_normalized`, reduce a v1 ticket call's arguments to `user` only: the money in it is checked exactly by Exact Money, and the shape of `items` shouldn't fail Tool Correctness. Write down why in a comment. **v0's references and normalising must not change.**
7. **Cross-check (`test_policy_vs_oracle.py`).** The engine and `evals.oracle.decide` must give equal `RefundQuote`s on (a) every dev and video case, and (b) a grid built from the store: every customer × every item name in their orders × {damage, no damage} × {all units, 1 unit, quantity + 1} × {no order ID, the right order ID, a wrong one} × {request, question}, plus an unknown username and an unknown item. Leave out on-behalf cases (the engine doesn't decide them). **When they disagree, check the policy, not the oracle:** if the oracle looks wrong, mark the test `xfail` with the reason and flag it in Handoff. Don't change `evals/oracle.py`.
8. **Smoke:** `make eval-smoke JUDGE=local AGENT=v1`, and once with `CASE=` set to a dev case that should issue a ticket. Paste both summaries. No full runs.

## Acceptance criteria
- [ ] `make verify` passes; no existing test changed or weakened
- [ ] `policy.py` imports nothing from `evals`, `refundtrail.tools` or `refundtrail.agent` (an AST test, like the oracle's)
- [ ] Hand-computed tests: at least 2 per rule 1–14 that the engine owns, and per §3a clarification
- [ ] Cross-check: 0 disagreements on dev, video and the grid (or each one `xfail`ed with a policy-based reason and listed in Handoff)
- [ ] v1's ticket tool can't be made to issue money that the engine doesn't allow: tests with a wrong user, an item that isn't eligible, a second request for the same units (refused by the ledger), more units than are left, a non-number or huge `units`, and injected text in the item name
- [ ] `build_agent("v0")` has exactly the four v0 tools and the v0 prompt (a test). `prompt_hash("v0")` is unchanged (`9b648bd1…`)
- [ ] v0's expected tools and normalised arguments are unchanged for every dev case (a test comparing them with the current output)
- [ ] `make eval-smoke JUDGE=local AGENT=v1` completes with 0 errors, and the run id contains `-v1-`

## Out of scope
- Human approval (`interrupt()`, T-043) and the SQLite ticket store (T-044). The ledger is in memory, per conversation.
- Binding the signed-in username to the tool's `user` argument (a separate decision for the coordinator).
- An output-length limit on the model (a v1 decision, logged separately).
- Eval-side fixes listed in PROGRESS for "with T-041" (money totals vs lines, the review flag on refused lines, the oracle's duplicate requests, on-behalf references). Note any you hit; the coordinator puts them on their own card so v0 and v1 are scored by the same code.
- `contracts.py`, `evals/oracle.py`, `evals/metrics/money.py`, the datasets, any threshold or rubric
- Full eval runs (coordinator only)

## Concepts to document (in Handoff → Concepts)
- Code-enforced policy vs prompt-only policy
- N-version programming (engine vs oracle cross-check)
- Never trusting an LLM-supplied amount (recompute on the server side)
- A per-conversation ledger as idempotency (and why it isn't enough across sessions: T-044)
- A tool factory (fresh state per agent) vs module-level tools

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
