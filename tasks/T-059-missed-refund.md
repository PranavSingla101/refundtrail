# T-059 · v1 keeps a refund request open while the customer fills in details

**Phase / sitting:** 5 / S8 · **By:** Claude (coordinator) · **Branch:** `task/T-059` · **Status: not merged** (a false "ticket issued" reply remains)

## Goal
`mt-dev-0005`: after being asked for a username, v1 asks "would you like to proceed?" instead of acting on the earlier request.

## Results (one run each, temperature 0, code checks)
| Prompt | Dev Exact Money | Multi-turn Exact Money | 7 tuning conversations | 8 fresh conversations |
|---|---|---|---|---|
| Before (`7b048d2f`) | 61/61 (stored run) | 9/10 | 6/7 | not run |
| `2efcb34`: open-request rule + username and item rules | 60/61 | 10/10 | 6/7 | 7/8 |
| `afb3115`: open-request rule only | 61/61 | 10/10 | 5/7 | 6/8 |

## Open problems
1. **False "ticket issued" reply (blocks the merge).** The agent quotes, then says a ticket was issued without calling `issue_refund_ticket`. `2efcb34`: `draft-edge-bound-001`. `afb3115`: "I'd like to return my notebook." / "It's user124." The old prompt got both right.
2. **Damage claim lost across turns.** `afb3115`: "My headphones came damaged, please refund them." / "user151" was quoted without `claims_damage` and refused; $35.00 was due. `2efcb34` got it right.
3. **Guessed usernames (older).** With no username given, it looks up one it made up, sometimes `user123`, a real customer. A prompt rule didn't stop it.
4. **No item named (older).** "I want a refund." / "user128" refunds every eligible item. A prompt rule didn't stop it.

## Next
Enforce in code, not in the prompt: no "ticket issued" reply without a ticket from this turn; only usernames the customer wrote or signed in with; only items the customer mentioned.
