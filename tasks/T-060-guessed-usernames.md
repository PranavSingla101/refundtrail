# T-060 · v1 looks up only a username the customer wrote

| | |
|---|---|
| **Phase / sitting** | 5 / S9 |
| **Suggested tool + model** | Claude (coordinator) |
| **Branch / worktree** | `task/T-060` · `../refundtrail-wt/T-060` |
| **Depends on** | T-059 |
| **Size** | S |

## Goal
With no username given, v1 sometimes makes one up and looks it up (T-059, open problem 3). Refuse that call in code, so the agent asks for the username instead.

## Baseline on `main` (`evals/drafts/t060_conversations.jsonl`, 10 new conversations, one run)
- 5 lookups with a made-up username, in 4 conversations: `customer123`, `unknown`, `jane_doe`, `guest`.
- Each time the customer, who had given no username, was told "That username isn't valid".
- Replaying the rule on 634 stored v1 dev and multi-turn runs blocks nothing, so it has no false alarms there (and those runs can't show a benefit).

## Owned files
- `src/refundtrail/username_check.py`, `tests/test_username_check.py` (create)
- `src/refundtrail/agent.py` (modify: add the check to v1's middleware)
- `tests/test_approval.py`, `tests/test_demo.py` (one message each: the scripted customer now gives the username)
- `evals/drafts/t060_conversations.jsonl`, this card

## Acceptance criteria
- [x] A v1 tool call whose `user` the customer never wrote doesn't run; the model is told to ask for the username.
- [x] Capitals and "user 126" for `user126` count as written; `user123` inside `user1234` doesn't.
- [x] Signed-in conversations and v0 are unchanged.
- [x] On the 10 conversations: 0 made-up lookups run, and no right outcome is lost.
- [x] Dev Exact Money stays 61/61 and multi-turn 10/10 (code metrics only).
- [x] `make verify` passes.

## Out of scope
- Prompt changes (T-059 showed they trade one conversation for another).
- Matching usernames without regard to capitals in the tools (D-042e).

## Concepts to document
- `wrap_tool_call` against `wrap_model_call`
- Checking where a tool argument came from

---

## Handoff
- **What changed:** `UsernameCheck` refuses a v1 tool call whose `user` isn't in the customer's messages and tells the model to ask for it (D-056).
- **Check results** (one run each, temperature 0, code metrics only):

| | `main` before | With the check |
|---|---|---|
| 10 new conversations, right ticket outcome | 8/10 | 8/10 |
| Their made-up lookups that ran | 5 | 0 |
| 31 T-059 conversations, right ticket outcome | 28/31 | 28/31 |
| Dev Exact Money (`dev-v1-20261216-205958-part`) | 61/61 | 61/61 |
| Multi-turn Exact Money (`multiturn-v1-20261216-210429`) | 10/10 | 10/10 |

  Over the 41 conversations the model tried 16 made-up lookups; all were refused. `make verify` passes.
- **The benefit is what the customer is told**, not a better money score: they are asked for a username instead of hearing that one they never gave isn't valid. It also closes the chance of opening a real customer's account on a guess.
- **Limits:** a word the customer wrote can still be looked up as a username ("Sarah", "All of it"); that finds no account.
- **Follow-ups (not fixed, on `main` before too):**
  1. `USER125` is refused as invalid, because the tools match capitals exactly (D-042e). A correct customer is turned away.
  2. "user 130" was looked up as `130`, also refused as invalid.
  3. "I want a refund" with no item still refunds everything eligible, and damage after delivery still counts as arrived damaged (T-059, problems 1 and 2).
- **Concepts:**
  - *`wrap_tool_call` against `wrap_model_call`:* the first guards every tool run, the second can redo the model's message. Used here because a guess must never run, however often it's tried. `src/refundtrail/username_check.py`. Gotcha: the refused call stays in the conversation, so its message must say what to do next.
  - *Checking where an argument came from:* a valid-looking argument can still be invented, so compare it with the customer's own words. Gotcha: match whole words, or `user123` passes inside `user1234`.
