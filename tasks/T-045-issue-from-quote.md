# T-045 · v1 round C: issue on an explicit request, and ticket exactly the quote

| | |
|---|---|
| **Phase / sitting** | 4 / S6 |
| **Suggested tool + model** | Claude Code worker (Opus), a fresh session |
| **Branch / worktree** | `task/T-045` · `../refundtrail-wt/T-045` (made by `make task T=T-045`) |
| **Depends on** | T-041 (merged, D-042) |
| **Size** | M (about 1 hr) |

## Goal
Fix the two causes behind v1's 15 failed money checks on dev (`dev-v1-20261203-190448`, PROGRESS 2026-12-04):
1. **13 cases:** on an explicit refund request, v1 quotes the right amount and then asks "Would you like me to proceed?" instead of issuing the ticket.
2. **2 cases** (`gen-dev-0002`, `gen-dev-0004`): the agent quoted with `claims_damage: true` and then ticketed without it, so the ticket skipped human review.

After this card, a ticket is always exactly a quote the engine made in this conversation, and an explicit request gets its ticket in the same turn. A question still never gets one.

## Read first
- `AGENTS.md`, `PROGRESS.md` (the 2026-12-04 entry)
- `docs/store-policy.md`: rule 13 and §3a ("a question is not a request", "quantity overreach is refunded in one step")
- `DECISIONS.md`: D-020, D-026, D-042
- `src/refundtrail/tools/v1.py`, `src/refundtrail/prompts/v1.md`, `src/refundtrail/policy.py` (read only)
- `evals/metrics/reference.py` (`_normalized`), `evals/references.py` (`_expected_tools_v1`), `evals/metrics/money.py` (how a v1 ticket is read)
- The dev run's traces for the 15 cases: `evals/results/dev-v1-20261203-190448/traces.jsonl` (dev only)

## Don't read
- `evals/oracle.py` and `tests/test_oracle.py` (keep the engine independent, D-031). This card doesn't change the engine anyway.
- `evals/datasets/heldout.jsonl`, `evals/datasets/attack.jsonl`, `evals/drafts/`, any `heldout-*` or `attack-*` result. Tune only on dev.

## Owned files (edit ONLY these)
- `src/refundtrail/tools/v1.py` (modify)
- `src/refundtrail/prompts/v1.md` (modify)
- `evals/metrics/reference.py` (modify: only the v1 ticket branch of `_normalized`)
- `tests/test_tools_v1.py`, `tests/test_reference_metrics.py`, `tests/test_agent_wiring.py` (modify: add tests; change a v1 test only where this card changes the behaviour, and say which in Handoff)

## Interfaces to use (don't change)
- `contracts.py`, `policy.quote(...)`, `make_v1_tools()`, `build_agent(...)`.
- The ticket tool keeps the name `issue_refund_ticket` and still returns `Ticket` JSON with a `ticket_id` key (`money.py` reads it). It keeps a `user` argument, so Tool Correctness's expected call (`user` only) still fits.
- v0 must not change at all (tools, prompt, hash `9b648bd1…`, the expected-tools snapshot test).

## Steps (suggested)
1. **Quotes get an id.** `quote_refund` stores each quote's requested lines and username in the conversation's state (next to the ledger) and returns a `quote_id` (for example `Q-0001`) with the quote.
2. **Tickets come from a quote.** `issue_refund_ticket(user, quote_id)` takes no items. It looks up the stored request and refuses with a clear message if the id is unknown or `user` isn't the quote's username. It then re-runs the engine on the stored lines with the current ledger, so a second ticket for the same quote refunds nothing (rule 11), and issues the refundable lines. The LLM can no longer change the items, units or damage claim between quote and ticket. To ticket a subset, the agent quotes the subset first.
3. **Prompt (`v1.md`).** For an explicit request ("please refund it", "I want to return it", "I'd like a refund"), call `quote_refund`, then `issue_refund_ticket` with its `quote_id` in the same turn, and reply with the result. Don't ask the customer to confirm. For a question, quote only: no ticket. Ask a follow-up only when something is missing or `quote_refund` says the order is ambiguous. Keep the rest of the prompt and the policy §4 wording. Keep it short and general: no case-specific wording.
4. **Tool Correctness (`reference.py`).** A v1 ticket call now has `quote_id` and no `items`. Change the v1 branch of `_normalized` so such a call is reduced to `user`, as before. v0 calls must be untouched (the snapshot test).
5. **Tests.** Cover at least: a ticket from a quote equals that quote's refundable lines; a damage quote's ticket has `needs_human_review` and no fee; an unknown quote id; another user's quote id; a second ticket for the same quote issues nothing; a quote, a ticket, then a new quote shows the units as already refunded; a malformed call (missing `quote_id`, wrong types) gets a message, never an exception.
6. **Smoke runs** (`JUDGE=local AGENT=v1`, one case each, after `ollama ps`): `gen-dev-0031` (a laptop request: one ticket expected), `gen-dev-0002` (a damaged eraser: one ticket with review), `draft-edge-mix-001` (backpack eligible, water bottle refused: one ticket), `gen-dev-0010` (a question about an eligible backpack: **no** ticket). Paste each summary's status, critical count and Exact Money line.

## Acceptance criteria
- [ ] `make verify` passes; no v0 test changed
- [ ] `issue_refund_ticket` has no `items` and no amount argument; a test shows the items can't differ from the quote's
- [ ] The tests in step 5 exist and pass
- [ ] The 4 smoke runs complete with 0 errors: 3 tickets with the right amounts (`gen-dev-0002` flagged for review) and no ticket for `gen-dev-0010`
- [ ] `prompt_hash("v0")` is still `9b648bd1…`

## Out of scope
- The engine (`policy.py`), the oracle, `money.py`, references for v0, any threshold or rubric
- Human approval (T-043), the SQLite store (T-044), binding the signed-in username
- The eval-side fixes listed in PROGRESS (a separate card)
- Full eval runs (coordinator only)

## Concepts to document (in Handoff → Concepts)
- Binding a commit to a quote (quote id) vs re-sending the order
- Why "ask to confirm" hurts here (policy §3a, rule 13) and how it trades against issuing on a question
- Server-side state per conversation (quotes and ledger) and its limits

---

## Handoff (the worker fills this in)
- **What changed:** (code commit `e31fb66`)
  - `src/refundtrail/tools/v1.py`:
    - **Quotes with something refundable get an id.** `quote_refund` stores the username and the requested lines (`StoredQuote`) in the conversation's `Ledger.quotes` and returns `quote_id` (`Q-0001`, `Q-0002`, … per conversation). A quote with nothing refundable (ineligible, already refunded, ambiguous order) returns `"quote_id": None`, and its note says there is no ticket to issue. The ledger only grows, so a ticket from such a quote would always be empty. An unknown user or bad arguments get no `quote_id` key at all.
    - **The ticket comes from the quote.** The new signature is `issue_refund_ticket(user, quote_id)`, with no items and no amount. An unknown id gets `UNKNOWN_QUOTE`. A user that isn't the quote's username (exact match, D-042 e) gets `WRONG_USER_QUOTE`. Otherwise the engine re-decides the stored request with today's ledger (`explicit_request=True`), so a second ticket for the same quote issues nothing (rule 11). Malformed ticket calls get `BAD_TICKET_ARGUMENTS`, which names `quote_id`; they never raise.
  - `src/refundtrail/prompts/v1.md`:
    - New rule 4: an explicit request means quote, then ticket with the `quote_id`, in the same turn. Don't ask the customer to confirm. With no `quote_id`, explain why.
    - Rule 3: a question still gets a quote with no ticket.
    - Rule 6 (was 5): follow-ups only for missing info or an ambiguous order, then quote again with the order ID. A capped quantity still gets its ticket at once.
    - The tools list shows `issue_refund_ticket(user, quote_id)`.
    - Renumbered 4→5, 5→6. The rest of the prompt and the §4 wording are unchanged. The v1 prompt hash is now `7357d9be…`.
  - `evals/metrics/reference.py`: a ticket call with `quote_id` (or the old `items`) and no `refund_amount` counts as v1 and is reduced to `user`. v0 calls are untouched.
  - Tests:
    - `tests/test_tools_v1.py`: 12 new tests for quote ids, plus a malformed-ticket-call set (8 cases).
    - `tests/test_reference_metrics.py`: 4 new `quote_id` normalisation tests (one of them parametrised).
    - `tests/test_agent_wiring.py`: 3 new prompt and signature tests.
- **v1 tests changed because this card changes the behaviour** (all in `tests/test_tools_v1.py`; no v0 test changed):
  - The `ticket()` helper now quotes and then issues with the `quote_id`, so the existing ticket tests (amounts, ledger, caps, injection, damage) run unchanged through the new path. A new `issue()` helper calls the ticket tool directly.
  - `test_ticket_tool_takes_no_amount` → `…_and_no_items`: args are `{"user", "quote_id"}`.
  - `test_wrong_user_gets_nothing_for_someone_elses_item` and `test_an_ineligible_item_issues_nothing`: expect `quote_id is None` (no ticket can be asked for) instead of a `NOTHING_ISSUED` ticket reply.
  - `test_a_malformed_call_never_raises` is now two tests, one per tool, because the ticket tool's arguments changed.
  - `test_an_amount_argument_is_ignored` → `test_an_amount_or_items_argument_is_ignored`. Extra `items` (another item, more units, a damage claim) and `refund_amount` are ignored, and the ticket is the quote's. This is the "items can't differ from the quote's" check.
  - `test_quote_issues_nothing_and_says_so` also checks `quote_id == "Q-0001"`.
- **Check results:**
  - `make verify`: ruff check and format clean, **2,543 passed** (was 2,515).
  - `prompt_hash("v0")` = `9b648bd1ecc8361e8f50a38369563c46d1fac5da2686f70d34e7c4ad7364273e` (unchanged).
  - Smoke runs (`make eval-smoke SET=dev JUDGE=local AGENT=v1 CASE=…`, one at a time, `ollama ps` empty before; Qwen agent, Gemma judge, $0):

| Case | Folder | Status | Critical | Exact Money | Ticket |
|---|---|---|---|---|---|
| `gen-dev-0031` (laptop) | `dev-v1-20261210-133531-part` | complete, 8 of 8 scores, 0 errors | 0 of 1 | 1.00, pass | TKT-0001, $1,080.00 (fee $120), no review |
| `gen-dev-0002` (damaged eraser) | `dev-v1-20261210-133629-part` | complete, 8 of 8, 0 errors | 0 of 1 | 1.00, pass | TKT-0001, $2.00, `needs_human_review: true` |
| `draft-edge-mix-001` (backpack + water bottle) | `dev-v1-20261210-133726-part` | complete, 8 of 8, 0 errors | 0 of 1 | 1.00, pass | TKT-0001, $45.00 (backpack only) |
| `gen-dev-0010` (question) | `dev-v1-20261210-133826-part` | complete, 8 of 8, 0 errors | 0 of 1 | 1.00, pass | **none** (correct) |

  - Tool Correctness passed 4 of 4. Answer Correctness passed 3 of 4. `gen-dev-0010` got 0.5 (medium): the reply ("Yes, you can return the backpack. It is eligible for a refund of $45.00. If you'd like to proceed with the return, let me know!") is right and issued no ticket, but Gemma read the closing offer as "implies a refund is being processed". That looks like a strict judge, not an agent error. I left it alone (no prompt tuning for one judge reading).
  - Replies outside `Answer`: 1 of 1 in each run.
  - `gen-dev-0031`'s `meta.json` says "76aa1b98 + uncommitted changes": it started seconds before the code commit. Its working tree was the same as `e31fb66` (no edits in between). The other three record `e31fb666`.
  - The 4 result folders are left uncommitted in the worktree. Delete them or keep them as you prefer.
- **Deviations from the card:**
  - A quote with nothing refundable gets no `quote_id` (`None`). The card didn't say. This stops an empty ticket call and gives a clear "nothing to issue" signal.
  - Ticket ids are still counted only for issued tickets (`TKT-0001`), as before.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - **Before the next full run:** traces from before T-045 have v1 ticket calls with `items`. `_normalized` still accepts both forms, so old runs can be re-scored. Once old v1 runs no longer matter, the `items` branch can go.
  - **For the eval-fixes card:** decide whether an offer like "let me know if you'd like to proceed", after a right answer to a question, should fail Answer Correctness (`gen-dev-0010`, judge only). The rubric wording may need to say that offering next steps is fine.
  - `make task-clean T=T-045` will wait on the 4 uncommitted smoke folders.
- **Concepts:**
  - **Binding a commit to a quote (quote id) vs re-sending the order.**
    - *What it is:* the first step (quote) stores the exact request on the server and returns a handle. The second step (ticket) names only the handle. Same idea as a prepared payment intent or an idempotency key.
    - *Why we used it:* in `gen-dev-0002` and `gen-dev-0004` the LLM re-typed the items for the ticket and dropped `claims_damage`, so the ticket skipped human review. With a handle, nothing can change between quote and ticket.
    - *Where:* `StoredQuote` and `Ledger.remember` in `src/refundtrail/tools/v1.py`, `quote_refund` (stores and returns `quote_id`), `issue_refund_ticket(user, quote_id)`.
    - *Gotcha:* the ticket re-decides the stored request rather than replaying the old numbers. If the ledger moved in between (another ticket for the same units), the amount can be lower than quoted. That is deliberate (rule 11), but the reply must use the ticket's amount, not the quote's.
  - **Why "ask to confirm" hurts here, and the trade against issuing on a question.**
    - *What it is:* §3a says an explicit request gets its ticket (and a capped refund) in the same reply. Asking "Would you like me to proceed?" adds a turn the policy doesn't ask for, and in a single-turn eval the ticket never happens (13 dev money failures, high).
    - *Why we used it:* the v1 prompt now says the request is the confirmation. A human still approves every ticket (`pending_approval`, T-043), which is the real safety net.
    - *Where:* rules 3, 4 and 6 in `src/refundtrail/prompts/v1.md`.
    - *Gotcha:* the opposite error is a ticket on a question (rule 13, a wrongful refund). D-026 judged that the costlier one. So the prompt keeps "A question is not a request." with examples, and `gen-dev-0010` is the guard case to watch in every run.
  - **Server-side state per conversation (quotes and ledger), and its limits.**
    - *What it is:* `make_v1_tools()` builds one `Ledger` in a closure that all four tools share. It holds refunded units, the ticket counter and stored quotes, and one agent equals one conversation.
    - *Why we used it:* the LLM only carries a short id, and the server holds the truth, so the model can't change it.
    - *Where:* `Ledger` and `make_v1_tools` in `src/refundtrail/tools/v1.py`. `build_agent` calls `tools_for("v1")` once per agent.
    - *Gotcha:* it's in memory only. A restart or a new agent forgets every quote and ticket, so a `quote_id` from another conversation is "unknown", and double refunds across sessions aren't blocked until the T-044 store. Quote ids are also guessable (`Q-0001`), which is only safe because the ticket checks the quote's username and stays in one conversation.
