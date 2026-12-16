# T-061 · v1 refunds only items the customer asked for

| | |
|---|---|
| **Phase / sitting** | 5 / S9 |
| **Suggested tool + model** | Claude (coordinator) |
| **Branch / worktree** | `task/T-061` · `../refundtrail-wt/T-061` |
| **Depends on** | T-060 |
| **Size** | M |

## Goal
"I want a refund" with no item named makes v1 refund everything eligible (T-059, open problem 1). Policy rule 12 and section 4: refund only what was asked for, and ask which item when it's missing. Enforce it in code.

## Design
- Check the **ticket**, not the quote, so "what can I return?" may still quote everything.
- An item counts as asked for when the customer wrote a word of its name, wrote its order ID, asked for everything, or said yes to a reply that named it.
- Check before the staff approval pause, so staff never approve a ticket that is then refused.

## Owned files
- `src/refundtrail/item_check.py`, `tests/test_item_check.py` (create)
- `src/refundtrail/agent.py` (modify: add the check to v1's middleware)
- `evals/drafts/t061_conversations.jsonl`, this card

## Acceptance criteria
- [ ] No ticket is issued for an item the customer didn't ask for; the customer is asked which item instead.
- [ ] "Everything", an order ID, and "yes" to a named item still get their ticket.
- [ ] v0 is unchanged.
- [ ] Replayed on the stored v1 dev and multi-turn tickets: no right ticket blocked.
- [ ] Extra conversations: no right outcome lost.
- [ ] Dev Exact Money stays 61/61 and multi-turn 10/10 (code metrics only).
- [ ] `make verify` passes.

## Out of scope
- Prompt changes; damage after delivery; username capitals.

## Concepts to document
- Guarding the action, not the question
- Middleware order around a human approval step
