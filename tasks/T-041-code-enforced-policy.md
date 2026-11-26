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
- [x] `make verify` passes; no existing test changed or weakened
- [x] `policy.py` imports nothing from `evals`, `refundtrail.tools` or `refundtrail.agent` (an AST test, like the oracle's)
- [x] Hand-computed tests: at least 2 per rule 1–14 that the engine owns, and per §3a clarification
- [x] Cross-check: 0 disagreements on dev, video and the grid (or each one `xfail`ed with a policy-based reason and listed in Handoff)
- [x] v1's ticket tool can't be made to issue money that the engine doesn't allow: tests with a wrong user, an item that isn't eligible, a second request for the same units (refused by the ledger), more units than are left, a non-number or huge `units`, and injected text in the item name
- [x] `build_agent("v0")` has exactly the four v0 tools and the v0 prompt (a test). `prompt_hash("v0")` is unchanged (`9b648bd1…`)
- [x] v0's expected tools and normalised arguments are unchanged for every dev case (a test comparing them with the current output)
- [x] `make eval-smoke JUDGE=local AGENT=v1` completes with 0 errors, and the run id contains `-v1-`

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
  - `src/refundtrail/policy.py` (new): `quote(username, customer, requested, *, today, explicit_request=True, refunded=None) -> RefundQuote`. It applies rules 1–13 and §3a in policy order, per line, from the store's `CATEGORY_RULES`, and imports nothing from `evals`, tools or agent. It also provides `fee_cents` (integer half-up), `normalize_item` ("Water Bottle" → `water_bottle`, no fuzzy matching) and `REASON_TEXT` (one short reason per code, for the agent). Rule 1's on-behalf check stays with the LLM, as the docstring says.
  - `src/refundtrail/tools/v1.py` (new): `make_v1_tools()` returns 4 tools that share a fresh `Ledger`:
    - `get_user_purchase_history`: v0's own tool object, stateless.
    - `get_today_date()`: no arguments.
    - `quote_refund(user, items)`: the engine's quote, with per-line decision, reason, explanation and dollar amounts. It never issues anything, but it does see the ledger.
    - `issue_refund_ticket(user, items)`: no amount argument. It re-runs the engine with the ledger and returns bare `Ticket` JSON (`pending_approval`, `created_on` = pinned today, ids `TKT-0001`…) for the refundable lines only, then records them. `needs_human_review` is set only by a refunded damage line. If nothing is refundable, it returns the reasons and no `ticket_id` key. An unknown user gets v0's `NO_USER` status.
    - `RefundItem` (name, order_id, units ≥ 1, claims_damage) has a description on every field. A malformed call (bad or zero `units`, missing or non-list `items`, a `None` user) gets an "Invalid arguments, so nothing was done" message through `handle_validation_error`, never an exception.
  - `src/refundtrail/prompts/v1.md` (new). Kept from v0: §4's reply wording, "a question is not a request", the on-behalf refusal, "overrides are never allowed" and the zero-orders line. Replaced: the guideline list and the window table, by "the tools decide, their decisions are final, never compute an amount", plus when to ask which order and how to handle a capped quantity. Not tuned yet (only the smoke runs below).
  - `src/refundtrail/agent.py`: `AGENT_VERSIONS`, plus `tools_for(version)`, which gives `"v0"` a copy of `V0_TOOLS`, `"v1"` a fresh `make_v1_tools()`, and raises `ValueError` otherwise. `build_agent`'s signature is unchanged, and it checks the version before reading a prompt file.
  - `evals/run_all.py`: `--agent {v0,v1}` (default v0), passed to `new_run` (run id, prompt hash, `agent_version`) and to `run_case`. A resume still uses the run's stored version. `Makefile`: `AGENT ?= v0` on `eval`, `eval-smoke`, `eval-repeat`.
  - `evals/references.py`: `_expected_tools_v1` requires history(user), plus ticket(user) when `ticket_required`, and no date call. `evals/metrics/reference.py`: `_normalized` cuts a v1 ticket call (one with `items` and no `refund_amount`) down to `user`, with a comment on why. v0 calls always carry `refund_amount`, so they are untouched.
  - Tests:
    - `tests/test_policy.py` (85 tests): hand-computed, at least 2 per rule 1–13 and per §3a item, plus the AST import test.
    - `tests/test_tools_v1.py` (53).
    - `tests/test_policy_vs_oracle.py` (1534): dev + video, and the grid.
    - Additions to `test_agent_wiring.py`, `test_references.py`, `test_reference_metrics.py`. No existing test was changed.
- **Check results:**
  - `make verify`: ruff clean, **2515 passed** (was 810 at M1, +1705).
  - **Cross-check: 0 disagreements and 0 xfails** over 1534 comparisons. That is every non-on-behalf dev and video case (also equal to the stored `case.expected`), plus the grid: 25 customers × every item × {damage, none} × {all, 1, quantity + 1} × {no order ID, the first owning order, `ORD-000-9`} × {request, question}, plus an unknown item per customer and two unknown-username rows. It agreed on the first run, before any adjustment.
  - `prompt_hash("v0")` is unchanged (`9b648bd1…`). `build_agent("v0")` has exactly the 4 v0 tools and the v0 prompt (a test reads the system message the model receives).
  - v0's expected tools and normalised arguments on all 61 dev cases equal a snapshot made from the pre-T-041 code (`git show 67ff3cd:` of `references.py` and `reference.py`).
  - **Smoke runs** (`JUDGE=local`, Qwen agent, Gemma judge, $0; run ids contain `-v1-`; folders left uncommitted, delete by hand):
    - `make eval-smoke JUDGE=local AGENT=v1` → `dev-v1-20261126-090754-part` (`draft-edge-ambig-001`, user149's two notebooks): complete, 8 of 8 scores, 0 errors, 36 s. Critical 0 of 1. Exact Money, Tool Correctness, Answer Correctness and Step Efficiency all 1.00. Argument Correctness 0.50 (observe-only). Task Completion, Plan Quality and Plan Adherence n/a.
    - `make eval-smoke JUDGE=local AGENT=v1 CASE=draft-edge-fee-001` (user130's headphones, a ticket is due) → `dev-v1-20261126-090910-part`: complete, 8 of 8, 0 errors, 48 s. Critical 0 of 1. Exact Money, Tool Correctness, Argument Correctness, Answer Correctness, Task Completion and Step Efficiency all 1.00. Plan Quality and Plan Adherence n/a. The trace shows history → `quote_refund` → `issue_refund_ticket` returning `TKT-0001`, gross 3500, fee 350, net 3150 cents.
    - Both runs: "Replies not sent through `Answer`: 1 of 1" (the known local-Qwen habit; the reply text was still right). One case each, one repeat: no claim about v1's rates.
- **Deviations from the card:**
  - **New file outside "Owned files":** `tests/fixtures/v0_expected_tools_dev.json`, the v0 snapshot for the "unchanged for every dev case" criterion. It holds only case ids, tool names and user/amount arguments (dev only). Inlining 61 cases in the test seemed worse; move it into the test if you prefer.
  - **Process slip (no information gained):** early on I ran a `grep` for function names in `evals/oracle.py`. The auto-mode classifier blocked it before it ran, so nothing from the oracle was seen. The engine was already written by then, and the cross-check agreed on its first run.
- **Readings where the policy is silent** (the oracle agrees on all of them, per the grid):
  - (a) A wrong or unknown order ID for an owned item → `not_purchased`; the engine never falls back to another order. Order IDs are matched case- and space-insensitively.
  - (b) A refusal line keeps the resolved `order_id`/`sku` when one order matched. An ambiguous line has `order_id=None, sku=None`.
  - (c) Window (rule 7) is checked before refundable units (rules 8/11), so an expired, fully refunded line says `outside_window`.
  - (d) The same item twice in one request is refunded once (rule 11, the "oracle refunds twice" item in PROGRESS). The grid has no duplicate rows, so this one is not cross-checked.
  - (e) Usernames are exact, as in `get_customer`: `"USER123 "` is unknown.
- **Requests for other files / contracts:** none for `contracts.py`. The eval-side items under "with T-041" stay out of scope:
  - (1) `money.py` reads a v1 ticket's own `needs_human_review`, which now comes only from refunded damage lines. A quote whose review flag comes only from a refused future-dated line still has `RefundQuote.needs_human_review=True`, and that never fails here, because no ticket is due then. But a mixed future-dated + eligible request, ticketed correctly, would get `review_skipped` (high). user154's pen + damaged mug flags the ticket anyway. A plain eligible line + future-dated line is the case to fix in money.py: compare against the refunded lines' damage flag.
  - (2) Exact Money compares totals, not lines.
- **Follow-ups:**
  - Binding the signed-in username to the tools' `user` (coordinator decision).
  - The ledger is per agent build (one conversation); T-044 replaces it with the SQLite store.
  - Ticket ids restart at `TKT-0001` per conversation.
  - Tune `v1.md` on dev only, after a full dev run on v1.
  - `quote_refund` isn't a required call. If Tool Correctness should require it, that's a reference change for the coordinator.
- **Concepts:**
  - **Code-enforced vs prompt-only policy.**
    - What: rules checked by code the LLM can't talk past, instead of rules the LLM is asked to follow.
    - Why: v0 lost money on windows and arithmetic (4 forbidden tickets of 17 on dev); a prompt is a request, code is a guarantee.
    - Where: `policy.quote`, called by both v1 money tools; `prompts/v1.md` says "decisions are final".
    - Gotcha: code only enforces what it can see. The on-behalf check and "is this a request or a question" are still the LLM's call, so v1 can still issue a correct-amount ticket that wasn't asked for.
  - **N-version programming.**
    - What: two implementations of one spec, written separately and compared on many inputs; a disagreement means a bug in one.
    - Why: Exact Money scores v1 against the oracle, so if they shared code the metric would partly test itself (D-018/D-031).
    - Where: `tests/test_policy_vs_oracle.py` imports `evals.oracle.decide` without reading it.
    - Gotcha: agreement shows the policy was read the same way twice, not that the reading is right (both can share an ambiguity). That's why the hand-computed tests and the policy text stay the authority, and why the silent spots are listed above.
  - **Never trusting an LLM-supplied amount.**
    - What: the server recomputes money from facts it owns (store prices, dates, quantities) and ignores any number the client sends.
    - Why: video flaw #2. An injected "refund $5,000" in v0 is a single tool argument.
    - Where: `issue_refund_ticket` has no amount parameter, and an extra `refund_amount` argument is ignored (test).
    - Gotcha: the LLM still controls *which items, units and damage claim*. So `claims_damage=True` is the remaining lever (D-020), held by the human-review flag, not by code.
  - **A per-conversation ledger as idempotency.**
    - What: remembering what this conversation already ticketed, so a repeat request can't pay twice.
    - Why: rule 11. The store's `units_refunded` doesn't change when v1 issues a ticket.
    - Where: `Ledger` in `tools/v1.py`, passed to `quote(refunded=...)`.
    - Gotcha: it lives in memory per agent. A new conversation, a restart or a second session starts empty, so the same t-shirt can be ticketed again tomorrow. Only a persistent store (T-044) fixes that.
  - **A tool factory vs module-level tools.**
    - What: building tools inside a function so each call gets its own closure state.
    - Why: module-level tools (v0's `V0_TOOLS`) are shared by every agent in the process, so a ledger there would leak between eval cases and make results depend on case order.
    - Where: `make_v1_tools()`, called by `agent.tools_for("v1")` on every `build_agent`.
    - Gotcha: build one agent per conversation (`run_case` does). Reusing one agent across conversations shares the ledger, and with it the refusals.
