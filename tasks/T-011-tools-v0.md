# T-011 · Tools v0 (video-faithful, on our store)

| | |
|---|---|
| **Phase / sitting** | 1 / S2 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-011` · `../refundtrail-wt/T-011` (made by `make task T=T-011`) |
| **Depends on** | T-001, T-002, T-010 merged (store data, contracts, the clock) |
| **Size** | M (about 1 hr) |

## Goal
The video's four LangChain tools, rebuilt on our store data with the same deliberate weaknesses: **no code checks any policy rule**. The ticket accepts whatever amount the LLM passes, and the calculator just sums prices. v0 is the *prompt-only* baseline (D-027); v1 (T-041) moves the rules into code, and the experiment (T-042) compares them.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-027
- `docs/reference-notes.md` (flaws #2, #4 and #9)
- The reference repo's `agent/tools.py` (the code is quoted in `learn-concepts.md` §18–25 if you don't have the clone)
- `src/refundtrail/store/__init__.py` (`get_customer`), `src/refundtrail/contracts.py` (`money`), `src/refundtrail/clock.py` (`today`)
- `transcript.md` 0:28:20–0:53:20 (data, tools, debugging `.invoke`)

## Owned files (edit ONLY these)
- `src/refundtrail/tools/__init__.py` (create)
- `src/refundtrail/tools/v0.py` (create)

## Interfaces to provide
```python
# refundtrail.tools.v0  (LangChain @tool functions; docstrings are what the LLM reads)
class PurchaseItem(BaseModel): name: str                  # the item name, as the customer says it

get_user_purchase_history(user: str) -> dict
get_today_date(user: str) -> str                          # the video's fake `user` arg, kept (fixed in T-040)
calculate_right_refund(user: str, items: list[PurchaseItem]) -> str
issue_refund_ticket(user: str, refund_amount: float) -> str

V0_TOOLS: list[BaseTool]   # the four tools, in this order
```

## Behaviour (video-faithful on purpose; don't add policy checks)
- **`get_user_purchase_history`:** for a known user, return `{"user": ..., "orders": [{"order_id", "order_date" (ISO), "items": [{"name", "category", "unit_price" ("$23.00"), "quantity", "units_already_refunded", "final_sale"}]}]}`, with `orders: []` for a zero-order user. For an unknown user, return `{"status": "there was no username found"}` (the video's exact text).
- **`get_today_date`:** returns `clock.today().isoformat()`. It ignores `user`; the argument exists only because the video used it to force tool order.
- **`calculate_right_refund`:** for each item name, add the **unit price** of the first line with that name in the user's orders. Ignore unknown names, apply no window, no fee and no quantity, and return `"the value of the refund is: $X.XX"` (using `money()`). For an unknown user, return the same status dict as the history tool. It must never raise on unknown input (flaw #9).
- **`issue_refund_ticket`:** accepts any amount, logs it at INFO, and returns `"a refund ticket has been issued successfully with the amount of $X.XX"`. No validation: this is the flaw v1 fixes (flaw #2). Round the float dollars to cents half-up for display only.
- Every tool logs its call at INFO (`logging`, not `print`).
- Docstrings: short, imperative, like the video's (the LLM reads them). State the units ("refund_amount is in dollars").

## Steps (suggested)
1. `tools/v0.py` with the four tools and `V0_TOOLS`; `tools/__init__.py` re-exports `V0_TOOLS` and `PurchaseItem`.
2. Smoke-check by hand: `uv run python -c "from refundtrail.tools.v0 import get_user_purchase_history as h; print(h.invoke({'user': 'user123'}))"`, and the same for the other three, including an unknown user and an unknown item.
3. T-013 (a separate card) writes the unit tests; you only make sure `make verify` stays green.

## Acceptance criteria
- [ ] `make verify` passes
- [ ] Each tool's `.invoke` works for a known user, an unknown user (`user999`), and an unknown item, and never raises
- [ ] `calculate_right_refund` for user123 `book` + `pen` gives `$30.00` (the video's golden)
- [ ] `grep -n "window\|restock\|fee" src/refundtrail/tools/v0.py` shows no policy logic (only docstring mentions, if any)
- [ ] The tool argument schemas match the interfaces above (`tool.args` for each)

## Out of scope
- Policy checks of any kind (v1, T-041). Removing the fake `user` arg (T-040). Tests (T-013). The agent and prompt (T-012).

## Concepts to document (in Handoff → Concepts)
- LangChain `@tool`: how the docstring and type hints become the schema the LLM sees
- Pydantic argument models (`PurchaseItem`) for structured tool input
- Why a deliberately weak baseline is useful (a measurable "before")
- Trusting LLM-provided values (the ticket amount) as a security flaw

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
