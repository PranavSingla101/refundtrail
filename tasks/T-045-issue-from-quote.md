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
- **What changed:**
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
