# T-067 · Do v1's four checks help on fresh conversations?

T-066 couldn't show that v1's four code checks help on conversations they weren't built from. This run tests that on 60 new ones. The rules were fixed before the conversations were written (`tasks/T-067-fresh-conversations.md`, D-063).

- **Agent:** Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama), temperature 0, pinned date 2026-10-16
- **Conversations:** written by a separate agent that saw only the store policy and store data. The oracle computed the amounts. 31 should end in a refund, 29 should not.
- **Scoring:** code only, no judge, one run per version, same code and prompt for both.

## Short answer
**Not shown.** v1 got the money right in 58 of 60 conversations with the checks and 57 without them (p = 1.0). That isn't evidence that the checks are useless either: with only 3 mistakes to fix, this set could not have shown a benefit.

## Results

| Conversations with… | v1 without its checks | v1 |
|---|---|---|
| **Exactly the right money** (main result) | 57 | 58 |
| Too much paid, or a ticket where none was due | 1 | 1 |
| Too little paid | 2 | 1 |
| "A refund was issued" with no matching ticket | 1 | 0 |
| A lookup of a username the customer never wrote | 6 | 0 |

**Main result, paired (exact McNemar):** 1 conversation better with the checks, 0 worse, p = 1.0. At least 6 differing conversations, all in one direction, were needed for p < 0.05.

**The last two rows are partly by design.** The checks block exactly what those rows count. In all 6 lookup conversations the model tried the same invented username in v1 too, and `UsernameCheck` stopped it. None of the 6 names exists in the store, so without the check no account was opened and the money was still right.

## The three mistakes

| Conversation | Without checks | With checks | What happened |
|---|---|---|---|
| `t067-026` | paid $0 of $15, said it was refunded | right | The model announced a refund without issuing a ticket. With the checks on, it issued the ticket. |
| `t067-051` | paid $0 of $5 | the same | The customer asked for the refund outright; the agent quoted it and asked for confirmation, twice. |
| `t067-053` | paid $35, none due | the same | Headphones that "worked fine for about a month" were quoted as damaged on arrival. `DamageClaimCheck` let it through. |

`t067-053` is a real gap in `DamageClaimCheck`. The ticket was marked for human review, but evals approve every ticket automatically, so this run doesn't show whether a person would have caught it. As fixed beforehand, the checks were not changed because of this run.

## What this says about v1
- On ordinary conversations, the policy engine and v1's prompt already get nearly everything right.
- The large gain in T-066 (71 → 91 of 94) came from conversations written while building the checks. This set doesn't confirm a gain of that size for ordinary customers.

## Limits
- **The set turned out easy**, so it says little about unusual or difficult customers.
- **One run per version.** A gap of one conversation is within normal variation.
- **The coordinator wrote the brief** and knows the checks, although the writer didn't.
- **Scripted customers** can't react to the agent; in `t067-051` a real one could have said "yes, go ahead".
- The set now counts as used. A stronger test needs new, harder conversations, with the difficulty decided before any run.

## Runs
`conversations-v1-nochecks-fresh-20261225-054232`, `conversations-v1-fresh-20261225-055606` (code `25ff885`).
