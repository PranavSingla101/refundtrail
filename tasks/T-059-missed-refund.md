# T-059 · v1 keeps a refund request open while the customer fills in details

**Phase / sitting:** 5 / S8 · **By:** Claude (coordinator) · **Branch:** `task/T-059` · **Status: not merged** (the prompt change loses a damage claim that `main` gets right)

## Goal
`mt-dev-0005`: after being asked for a username, v1 asks "would you like to proceed?" instead of acting on the earlier request.

## Results (one run each, temperature 0, code checks)
| Prompt | Dev Exact Money | Multi-turn Exact Money | 7 tuning conversations | 8 fresh conversations |
|---|---|---|---|---|
| Before (`7b048d2f`) | 61/61 (stored run) | 9/10 | 6/7 | 7/8 |
| `2efcb34`: open-request rule + username and item rules | 60/61 | 10/10 | 6/7 | 7/8 |
| `afb3115`: open-request rule only | 61/61 | 10/10 | 5/7 | 6/8 |
| `4bfccb1`: same prompt + reply check in code | 61/61 | 10/10 | 6/7 | 6/8 |

Runs for `4bfccb1`: `dev-v1-20261216-081901-part`, `multiturn-v1-20261216-082318` (code metrics only, no judge).

## The reply check (`src/refundtrail/ticket_claims.py`, D-054)
- Holds back a reply that says a refund was issued when no ticket in the conversation backs it, or the amount matches no ticket. The model gets two corrections, then a fixed true reply is sent.
- Replayed on 431 stored v1 dev runs: 3 replies flagged, all false claims, no false alarms. One is from `main`'s prompt (`draft-edge-groc-001` in `dev-v1-20261210-184304`), so `main` has this bug too.
- In the live runs it acted once, on the notebook conversation: the claim was held back and the $12.00 ticket was then issued.
- Limits: English patterns, so odd wording can slip through. A claim with no amount passes if any ticket exists in the conversation.

## Open problems
1. **Damage claim lost across turns (blocks the merge; a regression).** "My headphones came damaged, please refund them." / "user151" is quoted without `claims_damage` and refused; $35.00 is due. `main` and `2efcb34` get it right, `afb3115` and `4bfccb1` don't.
2. **Guessed usernames (older).** With no username given, it looks up one it made up, sometimes `user123`, a real customer. A prompt rule didn't stop it.
3. **No item named (older).** "I want a refund." / "user128" refunds every eligible item: $15.00 instead of $11.00, and $26.00 instead of $17.00 for user132. `main` does the same on user132. A prompt rule didn't stop it.

## Next
Enforce in code, not in the prompt: keep the customer's damage claim when quoting; then only usernames the customer wrote or signed in with; then only items the customer mentioned.
