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
- [x] `make verify` passes; the new tests run in under 1 s in total (no LLM, no network)
- [x] Every behaviour in T-011's "Behaviour" section has at least one test
- [x] There are at least 4 `test_flaw_*` tests, each with a docstring
- [x] If a test reveals code that doesn't match T-011's spec, don't fix the code: mark the test `xfail(strict=True, reason=...)` and report it in Handoff

## Out of scope
- Editing `src/` (report bugs in Handoff). Agent or prompt tests (T-012).

## Concepts to document (in Handoff → Concepts)
- Characterization tests: pinning current behaviour, flaws included
- Testing LangChain tools through `.invoke` (the same path the agent uses)
- `xfail(strict=True)` as a tracked, known bug

---

## Handoff (the worker fills this in)
Done by the coordinator in this worktree (the worker session couldn't be launched; the user asked the coordinator to do it).
- **What changed:** `tests/test_tools_v0.py` (new): 46 tests, all through `.invoke({...})`, grouped as history, date, calculator, ticket, schemas and robustness.
- **Check results:**
  - `make verify`: ruff check + format pass; pytest **128 passed** on this branch (82 + 46). Main also has T-012's 31 tests, so the merged total is 159.
  - The new file runs in well under 1 s: `--durations=0` shows every test under 5 ms.
  - 7 `test_flaw_*` tests (4 required), each with a "v1 changes this" docstring: no window check, no restocking fee, no quantity logic, a repeated name summed twice, no "which order?" for user149, the ticket trusting any amount (0, 999,999.99, -5), and a ticket for an unknown user.
  - Coverage of T-011's Behaviour section: history shape / zero orders / unknown user / units already refunded; date pinned for any user and following `REFUNDTRAIL_TODAY`; calculator unit-price sum, unknown names skipped, unknown user status, never raises; ticket any amount, half-up display (12.345 → $12.35, 0.005 → $0.01, 2.675 → $2.68), NaN/inf; argument schemas and tool order.
- **Deviations from the card:** none. No `xfail` was needed: the code matches T-011's spec everywhere tested.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - When T-041 lands, the `test_flaw_*` tests should fail against the v1 tools. Keep them pinned to `refundtrail.tools.v0` (v0 stays as the baseline) and add separate v1 tests, rather than editing these.
  - `test_ticket_rounds_half_up_for_display` covers 2.675, a float that is really 2.67499…; it passes because v0 rounds the decimal text. Worth keeping in mind for the oracle's half-up rounding (T-020), which works in integer cents.
- **Concepts:**
  - **Characterization tests.**
    - What: tests that record what code does *now*, including behaviour that is wrong by the spec, so any change is visible.
    - Why: v0 is a baseline. When v1 replaces the tools, these tests say exactly which flaws were fixed and that nothing else moved.
    - Where: the `test_flaw_*` tests, each with a "v1 changes this" docstring.
    - Gotcha: a characterization test that passes is not a sign the behaviour is *right*. The names and docstrings must say it's a known flaw, or someone will "protect" the bug later.
  - **Testing LangChain tools through `.invoke`.**
    - What: calling `tool.invoke({"user": ..., "items": [...]})` instead of the Python function, so arguments go through the same Pydantic validation and coercion as an LLM's tool call.
    - Why: the agent never calls the function directly. Dicts become `PurchaseItem` objects on the way in, which a direct call would skip.
    - Where: the `_refund` and `_ticket` helpers.
    - Gotcha: multi-argument tools need a dict of arguments; a bare value only works for single-argument tools.
  - **`xfail(strict=True)` as a tracked bug.**
    - What: marks a test as expected to fail; with `strict=True`, it turns into a *failure* if it unexpectedly passes.
    - Why: a known bug stays visible in every run without breaking the suite, and the day someone fixes it, pytest says so, so the marker gets removed.
    - Where: not used here, because no test disagreed with T-011's spec.
    - Gotcha: plain `xfail` (not strict) silently stays green after the bug is fixed, so the marker goes stale.
