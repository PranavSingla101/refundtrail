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
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Follow-ups:**
- **Concepts:**
