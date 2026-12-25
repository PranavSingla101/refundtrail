# T-069 · A quote carries the quantity the customer asked for

| | |
|---|---|
| **Phase / sitting** | post-1.0 |
| **Branch** | `task/T-069` |
| **Depends on** | T-068 |

## Goal
In `t068-026` a customer asked to return one pair of socks and was refunded for three ($10.00 too much, in both runs). Policy rule 12: never extra.

## Cause (from saved runs, no model)
The model called `quote_refund` without `units`, which the tool reads as "all of them". In the saved v1 runs with recorded quantities (dev, multi-turn, T-067, T-068) a stated quantity was left out in 3 conversations: `t067-052` and `t068-037`, where all of them was right anyway, and `t068-026`.

## Fix
`QuantityCheck` (`src/refundtrail/quantity_check.py`): when a quote leaves out `units`, the customer gave a number for that item, and the account has more than that, the quote is sent back once with the customer's sentence. The model decides (D-065).

## Done without the model
- [x] Unit tests; full test suite and lint pass
- [x] Replay on 32 saved v1 runs, 1,363 quotes: 150 leave out `units` for an item with more than one unit; 2 would be sent back, both `t068-026`

## Still to do, needs Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama)
Fixed before any run:
- [ ] About 15 new conversations about quantities, written by the `scenario-designer` subagent without sight of the check, amounts from the oracle, run on `main` and on this branch
- [ ] `t068-026` is refunded for one pair (it is the case the check was built from, so it proves little alone)
- [ ] Dev: Exact Money stays 61/61, no critical errors
- [ ] No new conversation that was right on `main` becomes wrong because of a sent-back quote
- [ ] Write-up, README and eval card: v1 now has five checks; the ablation (T-066, T-067) measured the first four

**Don't merge before this is done:** the tests show the quote is sent back, not that the model then corrects it.

## Known limits
- Reads English number words up to ten and digits, next to the item, "pair", or "of them". "Half of them" or "a couple" isn't read.
- Doesn't change a quantity the model did send.

## Handoff
