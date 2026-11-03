# T-013 · Unit tests for the v0 tools

| | |
|---|---|
| **Phase / sitting** | 1 / S2 |
| **Suggested tool + model** | Claude Code (Sonnet), a worker session in Ghostty |
| **Branch / worktree** | `task/T-013` · `../refundtrail-wt/T-013` (made by `make task T=T-013`) |
| **Depends on** | T-011 merged |
| **Size** | S–M (30–45 min) |

## Goal
Fast, deterministic tests that pin down exactly what the v0 tools do, **including their deliberate flaws**. When v1 changes the behaviour, these tests show precisely what changed.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-027
- `tasks/T-011-tools-v0.md` → "Behaviour" (the spec you're testing)
- `src/refundtrail/tools/v0.py`, `src/refundtrail/store/customers.py`, `src/refundtrail/clock.py`, `tests/conftest.py`

## Owned files (edit ONLY these)
- `tests/test_tools_v0.py` (create)

## Steps (suggested)
Call each tool through `.invoke({...})`, the way the agent does. Name each test after the behaviour it checks.
1. **History:** user123's shape (2 orders, each item's fields, `unit_price` `"$23.00"`); user149 has 2 orders with `notebook`; user153 → `orders: []`; `user999` → `{"status": "there was no username found"}`; user148 shows `units_already_refunded: 1`.
2. **Date:** returns `"2026-10-16"` under the conftest fixture, for any `user` value (even `user999`).
3. **Calculator:** user123 book + pen → `"$30.00"` (the video golden); an unknown item adds 0; an unknown user → the status dict; and the **characterization tests** for the flaws: user126 `water_bottle` (83 days old) still gives `"$18.00"` (no window check); user130 `headphones` gives `"$35.00"` (no 10% fee); user148 `t_shirt` gives `"$12.00"` once (no quantity logic). Name these `test_flaw_*` with a one-line docstring saying v1 changes this.
4. **Ticket:** any amount is accepted (`0`, `999999.99`, `-5`) and echoed back: `test_flaw_ticket_trusts_llm_amount`. `12.345` displays as `"$12.35"` (half-up).
5. **Schemas:** `tool.args` for each tool matches T-011's interfaces; `V0_TOOLS` has the 4 tools in order.
6. **Robustness (flaw #9 fixed):** none of the tools raises on an empty string, odd casing (`"Book"`), or an empty `items` list.

## Acceptance criteria
- [ ] `make verify` passes; the new tests run in under 1 s in total (no LLM, no network)
- [ ] Every behaviour in T-011's "Behaviour" section has at least one test
- [ ] There are at least 4 `test_flaw_*` tests, each with a docstring
- [ ] If a test reveals code that doesn't match T-011's spec, don't fix the code: mark the test `xfail(strict=True, reason=...)` and report it in Handoff

## Out of scope
- Editing `src/` (report bugs in Handoff). Agent or prompt tests (T-012).

## Concepts to document (in Handoff → Concepts)
- Characterization tests: pinning current behaviour, flaws included
- Testing LangChain tools through `.invoke` (the same path the agent uses)
- `xfail(strict=True)` as a tracked, known bug

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
