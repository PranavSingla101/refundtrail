# T-069 · A quote carries the quantity the customer asked for

In `t068-026` a customer returned one pair of socks and was refunded for three, $10.00 too much. The model had called `quote_refund` without `units`, which means all of them. `QuantityCheck` (`src/refundtrail/quantity_check.py`, D-065) now sends such a quote back once and takes the missing number from the answer.

- **Agent:** Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama), temperature 0, pinned date 2026-10-16
- **Scoring:** code only, one run each unless stated

## Short answer
**It fixes the case it was built from, caught the same mistake once more in new conversations, and changed no result for the worse.** The mistake is rare: without the check, v1 got all 16 new conversations right in its one run. Treat it as a cheap safeguard, not a measured improvement.

## Results (right money)

| | Without the check | With it |
|---|---|---|
| `t068-026` (socks) | wrong, 2 of 2 runs | right, 3 of 3 repeats and the full run |
| New quantity conversations (16) | 16 | 16 |
| T-068 tune half (20), includes the socks case | 18 | 19 |
| Dev (61) | 61 | 61 |

The 16 conversations were written by a separate agent that didn't know about the check; the oracle set the amounts. The check never stepped in on dev.

**It stepped in once on the new conversations** (`t069-012`, final run). The customer wanted "the stained one" of two refundable t-shirts, and the model left the number out; the check got it to one ($12.00, not $24.00). In the run without the check the model happened to include the number, so the totals are equal.

Dev has one low-severity Tool Correctness miss (57 of 58) in both runs with the check: in `draft-edge-unbought-001` the agent asks a question without looking the account up. No quote is made there, so the check can't act; the same case also failed twice in early December.

**How rare is it?** Replayed on 1,363 quotes saved before the check existed, it would have stepped in twice, both times on `t068-026`.

## A side effect the money score didn't show
The first version used the model's second quote as it was. In all 3 repeats that quote had the right number of socks but no damage claim, so the ticket skipped human review (policy rule 9). For an item past its return window, the customer would have lost the refund. The check now keeps the first quote and changes only `units`; the ticket goes to review again.

`DamageClaimCheck` also uses the model's second quote as it is, so it could lose a quantity the same way. That hasn't been seen, and isn't changed here.

## Limits
- Reads digits and number words up to ten, next to the item, "pair" or "of them". Not "half of them" or "a couple".
- Only two customers in the store own several refundable units of one item, so all 16 conversations are about socks or t-shirts.
- It doesn't change a wrong quantity the model did send.

## Runs
- Without the check: `conversations-v1-quantity-20261225-070729` (run on `main` plus the 16 conversations), `conversations-v1-damage-tune-20261225-061924`, `dev-v1-20261225-062125-part`.
- First version: `conversations-v1-quantity-20261225-070910`, `conversations-v1-damage-tune-20261225-071047`, `dev-v1-20261225-071250-part`.
- Final version: `conversations-v1-damage-tune-20261225-072030`, `conversations-v1-quantity-20261225-072308`, `dev-v1-20261225-072459-part`.
