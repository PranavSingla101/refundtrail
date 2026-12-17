# T-063 · M3 review fixes: item check, damage claims, username spellings

| | |
|---|---|
| **Phase / sitting** | 5 / S10 (M3) |
| **Suggested tool + model** | Claude (coordinator) |
| **Branch / worktree** | `task/T-063` · `../refundtrail-wt/T-063` |
| **Depends on** | T-055 |
| **Size** | M |

## Goal
Fix findings 1–4 of `.review/review-2026-12-17.md` (user's choice): v1's checks stay on for ordinary wording, and never take away a real damage claim.

## Read first
- `.review/review-2026-12-17.md`, D-056 to D-058, `docs/store-policy.md` rules 9 and 12

## Owned files (edit ONLY these)
- `src/refundtrail/item_check.py`, `src/refundtrail/damage_claims.py`, `src/refundtrail/tools/v1.py`, `src/refundtrail/username_check.py`
- `tests/test_item_check.py`, `tests/test_damage_claims.py`, `tests/test_tools_v1.py`, `tests/test_username_check.py`

## Acceptance criteria
- [ ] "thanks for all your help", "not all of it", "I use it each day" no longer switch the item check off; "refund everything", "both please", "all of them" still do
- [ ] Order IDs match as whole tokens
- [ ] "I broke the seal and the screen was cracked inside" and "My lamp was cracked out of the box. Also I dropped my mug." keep the damage claim; a claim is only removed from the item the customer says they damaged
- [ ] Username check and account lookup accept the same separators
- [ ] Existing tests pass; replay of stored v1 runs: 0 new blocks; dev v1 `NO_JUDGE=1`: no Exact Money regression
- [ ] `make verify` passes

## Out of scope
- Findings 5 and 6 (later card); any prompt or policy change; held-out or attack runs

## Concepts to document
- Fail-safe direction of a guard (when unsure, keep the claim / keep checking)

---

## Handoff
- **What changed:** `item_check.py`: "all/both/every/each/rest…" counts as "every item" only when it's about the items ("refund them all", "both, please", "everything I bought"), not after a negation or "that's"; order IDs match as whole tokens. `damage_claims.py`: "out of the box", "inside", "in the box", "unboxed", "brand new" count as arrival; a self-caused-damage claim is removed only from the item named in the customer's "I did it" sentence (or the only claimed item when none is named). `tools/v1.py`: `account_name` ignores `.` and `@` like the username check. 14 new or changed tests.
- **Check results:** `make verify` passes (2,847 tests). Replay on stored v1 dev and multi-turn runs: 304 tickets, 0 blocked (same as before); 144 damage quotes, 0 claims dropped (same). Dev `NO_JUDGE=1` (`dev-v1-20261217-092413-part`): Exact Money 61/61, Tool Correctness 58/58, 0 critical. It records "263d375a + uncommitted changes" because it started just before the commit; the code is the commit's (97b1745).
- **Deviations from the card:** none. No new live conversations were tried; the review's example sentences are covered as unit tests.
- **Follow-ups:** review findings 5 (ticket passes ItemCheck when its quote can't be found) and 6 (broad item-name matching), low.
- **Concepts:**
  - *Fail-safe direction of a guard:* decide which mistake is cheaper and lean that way. Keeping a doubtful damage claim costs a human review; removing a real one takes the customer's money. Keeping the item check on costs one extra question; switching it off can refund items nobody asked for. In `damage_claims._caused_items` and `item_check.wants_everything`. Gotcha: a guard with a broad "off switch" (any "all" in the chat) is only as strong as that switch.
