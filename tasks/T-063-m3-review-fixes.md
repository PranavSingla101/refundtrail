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
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Follow-ups:**
- **Concepts:**
