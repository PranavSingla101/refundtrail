# T-068 · No damage claim for items that broke after use

The damage exception (policy rule 9) is for items that *arrived* damaged or defective. In `t067-053`, v1 paid $35.00 for headphones that "worked fine for about a month". `DamageClaimCheck` now takes such a claim off the quote (`src/refundtrail/later_failure.py`). The plan was fixed first (`tasks/T-068-broke-after-use.md`, D-064).

- **Agent:** Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama), temperature 0, pinned date 2026-10-16
- **Conversations:** 40 new ones, written by a separate agent from the policy and store data; amounts from the oracle. Half (`tune`) was read while writing the rules, the other half (`test`) only once they were final.
- **Scoring:** code only, one run before and one after.

## Short answer
**It helps, but doesn't catch everything.** On the test half, overpaid conversations went from 4 to 2 of 20, and all 7 arrival claims were paid correctly. Dev is unchanged at 61/61 with no critical errors. That meets the rule set beforehand, but the set is small: overpaid is 3 better, 1 worse (exact McNemar p = 0.63).

## Results

| | Tune, before | Tune, after | Test, before | Test, after |
|---|---|---|---|---|
| Right money (of 20) | 16 | 18 | 14 | 18 |
| **Overpaid** | 3 | 1 | **4** | **2** |
| Underpaid | 1 | 1 | 2 | 0 |

**Don't credit all of 14 → 18 to the fix.** It can only remove claims:
- `001`, `003`, `018`: overpaid before, right now. This is the fix.
- `014`, `028` (arrived damaged): underpaid before, right now. This is variation between runs; the model left out the claim, or never made a quote, the first time.
- `006`: right before, overpaid now ($80.00). Also variation: this time the model claimed damage, and the rules missed it.
- `012`: overpaid both times ($50.00). The rules missed it.

## How well the rules read the customer
Applied directly to what the customers wrote in the test half:

| Items that… | Recognised |
|---|---|
| broke after use | 8 of 13 |
| arrived damaged, claim wrongly removed | 0 of 10 |

The misses have no phrase the rules know: "wore it a handful of times and the seam has split" (`006`), "did its job for two weeks" (`012`), "a week of morning teas" (`016`), "used it all through August and September without trouble" (`024`), "measured fine … then it snapped in my school bag" (`035`). `016`, `024` and `035` still ended with the right money.

On the tune half the rules were right for all 20, which shows how much rules written on known wordings flatter themselves.

**Replay on stored v1 runs:** none of 150 claims from dev and multi-turn would be removed. On the older conversations, the only claims newly removed are the wrong ones in `t067-005` and `t067-053`.

## Limits
- English phrases only, and the test half shows gaps. It is built to miss a wrong claim rather than remove a real one; what it misses is still marked for human review.
- The electronics cases inside 15 days assume a fault that appears after days of use didn't "arrive" with the item. A real store might see a hidden defect.
- One run each. Three of the six changes on the test half are variation, not the fix.
- The test half is now used. Better coverage needs new conversations, and perhaps asking the model a focused question instead of adding phrases.
- `t068-026`: refunded 3 pairs of socks instead of 1 (tune half), a separate problem with quantities.

## Runs
Before (code `bf90ce9`): `conversations-v1-damage-tune-20261225-061243`, `conversations-v1-damage-test-20261225-061455`. After (code `81c410a`): `conversations-v1-damage-tune-20261225-061924`, `conversations-v1-damage-test-20261225-062555`, `dev-v1-20261225-062125-part`.
