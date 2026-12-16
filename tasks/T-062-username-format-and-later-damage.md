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
- [x] Capitals, a space, a hyphen or an underscore don't change which account a username means; tickets carry the store's spelling.
- [x] A bare number is a username only when the customer wrote it as one ("user 130"), never from an order ID or a price.
- [x] When the customer says they caused the damage and reports none on arrival, the quote carries no damage claim.
- [x] Damage on arrival still gets the exception; when both are reported, the model still decides per item.
- [x] v0 is unchanged.
- [x] Extra conversations: no right outcome lost. Dev 61/61 and multi-turn 10/10 Exact Money (code metrics only).
- [x] `make verify` passes.

## Out of scope
- Damage with no cause given ("my headphones are broken"): the model decides.

## Concepts to document
- Normalising input at the boundary
- Correcting an argument in code against asking the model again

---

## Handoff
- **What changed:** `account_name` in `tools/v1.py` resolves a username's spelling before any lookup. `UsernameCheck` completes "130" when the customer wrote "user 130". `DamageClaimCheck` takes the damage claim off a quote when the customer says they caused the damage and reports none on arrival (D-058).
- **Check results** (one run each, temperature 0, code metrics only):

| Right ticket outcome | `main` before | With the fixes |
|---|---|---|
| 15 conversations used while building | 8 | 15 |
| 10 unseen conversations | 4 | 9 |
| 28 from T-061 · 10 from T-060 · 31 from T-059 | 27 · 8 · 30 | 27 · 10 · 31 |
| Dev Exact Money (`dev-v1-20261216-222759-part`) | 61/61 | 61/61 |
| Multi-turn Exact Money (`multiturn-v1-20261216-223228`) | 10/10 | 10/10 |

- **Deviation:** two tests in `test_tools_v1.py` locked in exact username matching. They now check the new rule; another customer's account is still refused.
- **Limits:** damage with no named cause ("the beans fell on the floor") still gets the exception if the model claims it; the ticket is on hold for human review. If one item arrived damaged and the customer broke another, the model decides per item. An order number given as a username is still answered with "that username isn't valid". English only.
- **Expected amounts are mine, not the oracle's.**
- **Concepts:**
  - *Normalising at the boundary:* turn every spelling into the store's own name once, on the way in, so quotes, tickets and the signed-in check all compare the same string. Gotcha: if two accounts share a spelling, refuse to choose.
  - *Correcting an argument against asking again:* when code can be sure (the customer said "I dropped it" and nothing about arrival), changing the argument is simpler than a correction and can't loop. When it can't be sure, ask the model.
