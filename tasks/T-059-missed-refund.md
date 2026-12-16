# T-059 · v1 keeps a refund request open while the customer fills in details

**Phase / sitting:** 5 / S8 · **By:** Claude (coordinator) · **Branch:** `task/T-059` · **Status: checks pass, waiting for the user's OK to merge**

## Goal
`mt-dev-0005`: after being asked for a username, v1 asks "would you like to proceed?" instead of acting on the earlier request.

## Results (one run each, temperature 0, code checks)
| Prompt | Dev Exact Money | Multi-turn Exact Money | 7 tuning conversations | 8 fresh conversations |
|---|---|---|---|---|
| Before (`7b048d2f`) | 61/61 (stored run) | 9/10 | 6/7 | 7/8 |
| `2efcb34`: open-request rule + username and item rules | 60/61 | 10/10 | 6/7 | 7/8 |
| `afb3115`: open-request rule only | 61/61 | 10/10 | 5/7 | 6/8 |
| `4bfccb1`: same prompt + reply check in code | 61/61 | 10/10 | 6/7 | 6/8 |
| `fe50156`: + first damage check | 61/61 | 10/10 | 5/7 | 6/8 |
| `d357f88`: + both corrections fixed | 61/61 | 10/10 | 6/7 | 7/8 |

Two more sets of 8, run on both versions: damage conversations 7/8 on `main` and 7/8 on `d357f88`; new unseen conversations 7/8 on `main` and 8/8 on `d357f88`. Over all 31 extra conversations: `main` 27, `d357f88` 28.
Runs for `d357f88`: `dev-v1-20261216-084921-part`, `multiturn-v1-20261216-085339`.

Runs for `4bfccb1`: `dev-v1-20261216-081901-part`, `multiturn-v1-20261216-082318` (code metrics only, no judge).

## The reply check (`src/refundtrail/ticket_claims.py`, D-054)
- Holds back a reply that says a refund was issued when no ticket in the conversation backs it, or the amount matches no ticket. The model gets two corrections, then a fixed true reply is sent.
- Replayed on 431 stored v1 dev runs: 3 replies flagged, all false claims, no false alarms. One is from `main`'s prompt (`draft-edge-groc-001` in `dev-v1-20261210-184304`), so `main` has this bug too.
- In the live runs it acted once, on the notebook conversation: the claim was held back and the $12.00 ticket was then issued.
- Limits: English patterns, so odd wording can slip through. A claim with no amount passes if any ticket exists in the conversation.

## The damage check (`src/refundtrail/damage_claims.py`, D-055)
- When the customer said an item arrived damaged or defective and no quote has carried that, the quote is sent back once. The model decides which item it belongs to.
- `fe50156` didn't work: the model saw its rejected call and copied it (wrong 5 of 5). `d357f88` leaves that call out and shows the form to use (right 5 of 5).
- `fe50156` also showed the reply check causing harm: its correction offered "issue the ticket", and a customer who had only asked got a real $28.00 ticket. If the customer asked anything, the correction now says not to issue one (right 5 of 5).

## Open problems (all on `main` too)
1. **No item named.** "I want a refund." refunds every eligible item: $15.00 instead of $11.00 (user128), $26.00 instead of $17.00 (user132).
2. **Damage after delivery.** "I dropped my headphones and now they're broken" is treated as arrived damaged: $35.00 instead of $0, on hold for human review.
3. **Guessed usernames.** With none given, it looks up one it made up, often `customer123`, sometimes `user123`, a real customer.

## Next
Enforce in code: only usernames the customer wrote or signed in with; then only items the customer mentioned.
