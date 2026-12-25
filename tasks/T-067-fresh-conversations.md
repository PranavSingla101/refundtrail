# T-067 · Fresh conversations to test v1's four checks

| | |
|---|---|
| **Phase / sitting** | post-1.0 |
| **Branch** | `task/T-067` |
| **Depends on** | T-066 |

## Goal
T-066 couldn't show that the four checks help on conversations they weren't built from (20 → 24 of 26, p = 0.22). Write about 60 new ones without looking at the checks, and run v1 with and without them.

## Plan, fixed before the conversations were written
- **Writer:** the `scenario-designer` subagent. It reads only the store policy and the store data. It isn't told that checks exist, or what earlier versions got wrong.
- **Amounts:** the writer records what the customer ends up requesting; the oracle computes the ticket. No hand-written amounts.
- **Fixes before the run** only for a wrong record of the request, a contradiction with the policy or store, or a duplicate. Never because a conversation looks hard or easy for v1. Every fix is listed in the Handoff.
- **The user reviews the conversations before any run.**
- **Runs:** `v1` and `v1-nochecks`, one run each, code only. Agent: Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama).
- **Main result:** conversations with exactly the right money, paired, exact McNemar. p < 0.05 counts as evidence that the checks help; anything else is reported as "not shown".
- **Also reported:** overpaid, underpaid, false claims, invented usernames.
- The checks aren't changed because of this run. After it, the set counts as used.

## Known limits, stated up front
- The coordinator knows the checks and wrote the brief. It asks for variety in how customers identify themselves, name items and give reasons, which are the areas the checks cover.
- The customer's messages are scripted, so they can't react to the agent.

## Acceptance criteria
- [x] About 60 conversations, amounts from the oracle, no copy of an existing case
- [x] Sent to the user for review, who gave the go-ahead to run
- [x] Both versions run and written up, whatever the result
- [x] `make verify` passes

## Handoff
- **What changed:** 60 conversations and their review sheet (`evals/drafts/t067_*`), `CONV=fresh` for `make eval-conversations`, the two runs, `docs/T-067-fresh-conversations.md`, a README paragraph.
- **Result:** right money 57/60 without the checks, 58/60 with them (1 better, 0 worse, p = 1.0): **not shown**. Overpaid 1 / 1, underpaid 2 / 1, false claims 1 / 0, invented usernames 6 / 0.
- **Fixes to the conversations before the run:** none.
- **Deviations:** none.
- **Follow-ups:** `DamageClaimCheck` misses an item that worked for a month and then failed (`t067-053`); needless confirmation of an explicit request (`t067-051`). Any fix needs its own new test cases, because this set is used.
- **Concepts:** *Ceiling effect:* when the weaker version already scores 57 of 60, there is no room to show an improvement. Lives in `docs/T-067-fresh-conversations.md`. Gotcha: "not shown" is not "no effect".
