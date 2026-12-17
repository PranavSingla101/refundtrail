# T-064 · Item check: missing quotes and two-word item names

| | |
|---|---|
| **Phase / sitting** | 5 / S10 (after M3) |
| **Suggested tool + model** | Claude (coordinator) |
| **Branch / worktree** | `task/T-064` · `../refundtrail-wt/T-064` |
| **Depends on** | T-063 |
| **Size** | S |

## Goal
Fix review findings 5 and 6 (`.review/review-2026-12-17.md`, D-059): ItemCheck refuses a ticket whose quote it can't find, and a two-word item is named only by its last word or full name ("desk" alone isn't the desk lamp).

## Owned files (edit ONLY these)
- `src/refundtrail/item_check.py`, `tests/test_item_check.py`, `tests/test_username_check.py` (one expectation)

## Acceptance criteria
- [ ] A ticket call whose quote_id matches no quote in the conversation (and no quote in the same message) is sent back, then answered with a fixed question
- [ ] "my desk", "it was a gift", "the usb" don't name desk_lamp, gift_card, usb_drive; "the lamp", "desk lamp", "the coffee" still do
- [ ] Replay of stored v1 runs (with tool messages): 0 tickets newly blocked; dev v1 `NO_JUDGE=1`: no Exact Money regression
- [ ] `make verify` passes

## Out of scope
- Prompt, policy or other middleware changes; held-out or attack runs

## Concepts to document
- Failing closed

---

## Handoff
- **What changed:** `item_check.py`: a ticket call whose quote can't be found (and no quote in the same message) is sent back once with a "no such quote" correction, then answered "Which item would you like refunded?" (fails closed). A two-word item is named by its last word or full name only; the first word alone ("desk", "gift", "usb", "water", "lunch") no longer counts, except "coffee" for coffee_beans. Prefix matching ("brush" → paintbrush) now applies to one-word names only. 15 new tests; one expectation in `tests/test_username_check.py` updated (a ticket for a refused quote is now stopped by ItemCheck first).
- **Check results:** `make verify` passes (2,860 tests). Replay of stored v1 dev and multi-turn traces through `ItemCheck._problem`: 203 ticket calls, 0 newly stopped in today's format (3 stopped are from `dev-v1-20261203-190448`, before tickets took a quote_id, T-045). Dev `NO_JUDGE=1` `dev-v1-20261217-094941-part` (code `de22e98`): Exact Money 61/61, Tool Correctness 58/58, 0 critical.
- **Deviations from the card:** touched `tests/test_username_check.py` (one expectation), added to Owned files.
- **Follow-ups:** none from the M3 review.
- **Concepts:**
  - *Failing closed:* when a check has nothing to check against, it refuses rather than allows. Used for a ticket whose quote can't be found. In `ItemCheck._problem`. Gotcha: a fail-closed check needs a way out for the customer (here the correction, then a plain question), or it just blocks.
