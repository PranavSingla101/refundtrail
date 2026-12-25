# T-068 · The damage check catches items that broke after use

| | |
|---|---|
| **Phase / sitting** | post-1.0 |
| **Branch** | `task/T-068` |
| **Depends on** | T-067 |

## Goal
The damage exception is for items that *arrived* damaged or defective (policy rule 9). In `t067-053` v1 paid $35.00 for headphones that "worked fine for about a month". `DamageClaimCheck` should take such a claim off the quote, without touching real arrival claims.

## Plan, fixed before the conversations were written
- **Conversations:** 40, written by the `scenario-designer` subagent from the store policy and store data only. About 20 items that worked and then failed, 14 that arrived damaged or defective, 6 with one of each. The oracle computes the amounts.
- **Split:** a seeded script puts half of each kind in `tune` and half in `test`. The coordinator reads only `tune` until the check is final. The `test` half is then checked for wrong records and run once.
- **Both halves are run on the current check first**, so before and after can be compared. Only `tune` results are read at that point.
- **The fix counts as working if**, on `test`: fewer conversations are overpaid than before, and no arrival claim that was paid correctly before is now refused. On dev: Exact Money stays 61/61 with no critical errors.
- **Replay:** the new check is replayed on stored v1 runs (dev and conversations) to count claims it would newly remove.
- Whatever `test` shows is reported. The check isn't changed afterwards on the basis of `test`.
- Agent: Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama). Code metrics only.

## Known limits, stated up front
- 20 conversations per half is small; a difference of one or two could be chance.
- The check reads English phrases, so it can't cover every wording.

## Out of scope
- `t067-051` (asking for confirmation of an explicit request).
- Items that failed with no hint of when: left to the model, as before.

## Acceptance criteria
- [ ] Conversations written before the check was changed
- [ ] Before and after results on both halves, and dev, written up whatever they show
- [ ] Unit tests for the new behaviour
- [ ] `make verify` passes

## Handoff
