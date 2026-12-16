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
- `evals/drafts/t060_conversations.jsonl`, this card

## Acceptance criteria
- [ ] A v1 tool call whose `user` the customer never wrote doesn't run; the model is told to ask for the username.
- [ ] Capitals and "user 126" for `user126` count as written; `user123` inside `user1234` doesn't.
- [ ] Signed-in conversations and v0 are unchanged.
- [ ] On the 10 conversations: 0 made-up lookups run, and no right outcome is lost.
- [ ] Dev Exact Money stays 61/61 and multi-turn 10/10 (code metrics only).
- [ ] `make verify` passes.

## Out of scope
- Prompt changes (T-059 showed they trade one conversation for another).
- Matching usernames without regard to capitals in the tools (D-042e).

## Concepts to document
- `wrap_tool_call` against `wrap_model_call`
- Checking where a tool argument came from
