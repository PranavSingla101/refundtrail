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
- [x] No ticket is issued for an item the customer didn't ask for; the customer is asked which item instead.
- [x] "Everything", an order ID, and "yes" to a named item still get their ticket.
- [x] v0 is unchanged.
- [x] Replayed on the stored v1 dev and multi-turn tickets: no right ticket blocked.
- [x] Extra conversations: no right outcome lost.
- [x] Dev Exact Money stays 61/61 and multi-turn 10/10 (code metrics only).
- [x] `make verify` passes.

## Out of scope
- Prompt changes; damage after delivery; username capitals.

## Concepts to document
- Guarding the action, not the question
- Middleware order around a human approval step

---

## Handoff
- **What changed:** `ItemCheck` stops a v1 ticket that covers an item the customer never asked for. The model gets one correction; if it insists, the customer gets a fixed question (D-057).
- **Check results** (one run each, temperature 0, code metrics only):

| Right ticket outcome | `main` before | With the check |
|---|---|---|
| 12 conversations used while building | 7 | 12 |
| 8 more, unseen until a bug showed up, then tuned on | 4 | 8 |
| 8 unseen, not tuned on | 5 | 7 |
| 10 from T-060 · 31 from T-059 | 8 · 28 | 8 · 30 |
| Dev Exact Money (`dev-v1-20261216-220813-part`) | 61/61 | 61/61 |
| Multi-turn Exact Money (`multiturn-v1-20261216-221231`) | 10/10 | 10/10 |

  Replayed on 235 stored v1 tickets: none blocked. `make verify` passes.
- **Bug found by the unseen set:** "the light I bought" made the model quote, be stopped and quote again until it ran out of steps. Now a second quote of the same item sends the fixed question.
- **Limits:** a nickname or "the other item too" costs one extra message. A customer who names two items but wants one refunded isn't caught. "All" anywhere in the conversation lets everything through. English only.
- **Expected amounts are mine, not the oracle's.** One was wrong (`t061-final-3`, the 10% fee left out) and was corrected after the run; both versions had paid the right amount.
- **Concepts:**
  - *Guarding the action, not the question:* quoting everything is the right answer to "what can I return?", so only the ticket is checked.
  - *Order around human approval:* the check runs on the model's message, before the approval pause, so staff never approve something that is then refused.
  - *Corrections can loop:* a correction that isn't saved is forgotten on the next step, so it needs a limit that can be read from the conversation.
