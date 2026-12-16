# T-062 · v1 accepts a username's usual spellings, and ignores damage the customer caused

| | |
|---|---|
| **Phase / sitting** | 5 / S9 |
| **Suggested tool + model** | Claude (coordinator) |
| **Branch / worktree** | `task/T-062` · `../refundtrail-wt/T-062` |
| **Depends on** | T-061 |
| **Size** | M |

## Goal
1. `USER125`, `user 130` and `user-145` reach the right account instead of "that username isn't valid".
2. "I dropped it and now it's broken" no longer gets the damage exception (policy rule 9: the item must have *arrived* damaged).

## Owned files
- `src/refundtrail/tools/v1.py`, `src/refundtrail/username_check.py`, `src/refundtrail/damage_claims.py` (modify) and their tests
- `evals/drafts/t062_conversations.jsonl`, this card

## Acceptance criteria
- [ ] Capitals, a space, a hyphen or an underscore don't change which account a username means; tickets carry the store's spelling.
- [ ] A bare number is a username only when the customer wrote it as one ("user 130"), never from an order ID or a price.
- [ ] When the customer says they caused the damage and reports none on arrival, the quote carries no damage claim.
- [ ] Damage on arrival still gets the exception; when both are reported, the model still decides per item.
- [ ] v0 is unchanged.
- [ ] Extra conversations: no right outcome lost. Dev 61/61 and multi-turn 10/10 Exact Money (code metrics only).
- [ ] `make verify` passes.

## Out of scope
- Damage with no cause given ("my headphones are broken"): the model decides.

## Concepts to document
- Normalising input at the boundary
- Correcting an argument in code against asking the model again
