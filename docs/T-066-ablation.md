# T-066 · Ablation: what made v1 better?

v1 changed three things at once: a better prompt, a policy engine in code, and four code checks. Two eval-only versions separate them. The rules for this experiment were fixed before the first run (`tasks/T-066-ablation.md`, D-062).

- **Agent:** Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama), temperature 0, pinned date 2026-10-16
- **Scoring:** code only, no judge, one run per version. Held-out and attack were not run.

## Short answer
- **A better prompt helps v0 a lot** on simple requests (dev 51 → 59 of 61), but wrong refunds never reached zero, and it did little on new conversations (13 → 14 of 26).
- **The policy engine** gets every dev amount right without any of the checks. The gap to the tuned prompt on dev is only two cases, so dev alone doesn't prove it is better.
- **The four checks** make no difference on dev. In conversations where the customer is vague, misspells a username or caused the damage themselves, they take v1 from 71 to 91 of 94.

## Right money

| | v0 | v0-tuned | v1-nochecks | v1 |
|---|---|---|---|---|
| Prompt | v0 | v0, tuned | v1 | v1 |
| Policy engine | no | no | yes | yes |
| Four checks | no | no | no | yes |
| **Dev (61)** | 51 | 59 | 61 | 61 |
| Critical errors on dev | 4 | 1 | 0 | 0 |
| **Multi-turn dev (10)** | 5 | 9 | 9 | 10 |
| **Extra conversations (94)** | 49 | 62 | 71 | 91 |
| of those, marked `unseen` (26) | 13 | 14 | 20 | 24 |

## What else happened in the 94 conversations

| Conversations with… | v0 | v0-tuned | v1-nochecks | v1 |
|---|---|---|---|---|
| Too much paid, or a ticket where none was due | 17 | 13 | 19 | 1 |
| Too little paid | 28 | 19 | 4 | 2 |
| "A refund was issued" with no matching ticket | 8 | 9 | 1 | 0 |
| A lookup of a username the customer never wrote | 25 | 15 | 16 | 0 |
| …which opened a real customer's account | 13 | 6 | 0 | 0 |

`false_claim`, the detector behind the third row, is also what v1's `TicketClaimCheck` uses, so v1's 0 there is partly by design.

## Paired comparisons (exact McNemar; cases better / worse)

| Step | Dev | Extra (94) | Unseen (26) |
|---|---|---|---|
| v0 → v0-tuned (prompt) | 10 / 2, p = 0.039 | 16 / 3, p = 0.004 | 2 / 1, p = 1.0 |
| v0-tuned → v1-nochecks (engine, and v1's prompt) | 2 / 0, p = 0.50 | 13 / 4, p = 0.049 | 7 / 1, p = 0.070 |
| v1-nochecks → v1 (checks) | 0 / 0 | 22 / 2, p < 0.001 | 5 / 1, p = 0.22 |
| v0-tuned → v1 (all the code) | 2 / 0, p = 0.50 | 31 / 2, p < 0.001 | 11 / 1, p = 0.006 |

The p-values are not corrected for making many comparisons.

## The three prompt attempts (dev only)

| Attempt | Exact Money | Critical | Main change | What still failed |
|---|---|---|---|---|
| 1 | 56 | 3 | written checks before a refund; question or request | skipped the written checks in all 3 critical cases |
| 2 | 58 | 2 | checks in the same message as the ticket call | **made up a purchase history** without a lookup and paid out, twice |
| 3 (used) | 59 | 1 | look up first, one step per message | refunded a non-returnable grocery item; paid half of one refund |

Each fix moved the failure somewhere else. v0's ticket tool accepts any amount, so an invented order pays real money. In v1 a ticket needs a quote made from the store's data. The tuned prompt also took about 2.2 times as long on the 94 conversations (1,487 s against 661 s).

## A leak in v0's prompt
v0 looked up `user123`, a real account, for customers who had given no username. The likely cause is the example "I'm user123's assistant" in its prompt; v1's prompt says "her assistant". This wasn't tested on its own.

## Limits
- **The 94 conversations favour v1.** They were written while building its checks, and 50 are marked as used for tuning. Use the `unseen` row for a fairer view; there the gain from the checks alone (20 → 24) could be chance.
- **Their expected amounts are hand-written**, not from the oracle.
- **The tuned prompt was tuned on dev**, so its dev score flatters it.
- **`v0-tuned` → `v1-nochecks` isn't only the engine.** The prompts differ too, and v1's tools also accept other spellings of a username (T-062).
- **One run each.** v0 scored 54 of 61 on dev in November and 51 here with the same prompt.
- **Three attempts isn't the limit of prompting.** A better prompt, or a stronger model, might close more of the gap.

## Runs
Dev: `dev-v0-20261225-021417-part`, `dev-v0-tuned-20261225-020736-part` (attempt 1), `-021931-part` (2), `-023001-part` (3), `dev-v1-nochecks-20261225-023757-part`, `dev-v1-20261225-024214-part`.
Multi-turn and conversations: `multiturn-<version>-20261225-*`, `conversations-<version>-20261225-*`. The conversation runs were re-scored once from their stored replies, because the first scorer counted lookups that `UsernameCheck` had blocked.
