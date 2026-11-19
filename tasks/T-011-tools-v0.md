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
- [x] `make verify` passes
- [x] Each tool's `.invoke` works for a known user, an unknown user (`user999`), and an unknown item, and never raises
- [x] `calculate_right_refund` for user123 `book` + `pen` gives `$30.00` (the video's golden)
- [x] `grep -n "window\|restock\|fee" src/refundtrail/tools/v0.py` shows no policy logic (only docstring mentions, if any)
- [x] The tool argument schemas match the interfaces above (`tool.args` for each)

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
  - `src/refundtrail/tools/v0.py`: the four video tools on our store, plus `PurchaseItem` and `V0_TOOLS` (in the card's order). No policy logic: the calculator sums unit prices of the first matching line per name, and the ticket accepts any user and any amount.
  - `src/refundtrail/tools/__init__.py`: re-exports `V0_TOOLS` and `PurchaseItem`.
  - Every tool logs its call at INFO through `logging.getLogger(__name__)`.
- **Check results:**
  - `make verify`: ruff check and format pass; pytest 82 passed (no new tests; T-013 writes them).
  - `.invoke` by hand, none raised: history for user123 (2 orders), user153 (`orders: []`), user999 (`{"status": "there was no username found"}`); date → `2026-10-16` for any user; refund for user123 `book` + `pen` → `the value of the refund is: $30.00` (the video's golden); `Book ` + `spaceship` → `$23.00` (unknown name skipped); empty list → `$0.00`; unknown user → the status dict; ticket for 30.0, 0.005 (→ $0.01, half-up), 12.345 (→ $12.35), -5, 1e12, NaN and inf all return the success string.
  - `grep -n "window\|restock\|fee" src/refundtrail/tools/v0.py`: empty.
  - `tool.args`: `user: string` on all four; `items: array of PurchaseItem` on the calculator; `refund_amount: number` on the ticket.
- **Deviations from the card:**
  - Item names are matched after `strip().lower()`, so `"Book "` finds `book`. Store names are lowercase snake_case and an LLM often capitalises; without this, v0 would fail for a formatting reason rather than a policy one, which would muddy the v0-vs-v1 comparison. No fuzzy matching (`"books"` or `"notebook pen"` still match nothing).
  - `_item_name` also accepts dicts and strings, and the ticket shows non-finite amounts (`$nan`, `$inf`) instead of raising. Both serve "never raises" (flaw #9); they add no checks.
  - The calculator's return type is `str | dict` (the card's interface says `str`), because the unknown-user case returns the same status dict as the history tool, as the card's behaviour section asks.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - T-013: test the cases above, especially half-up rounding at `x.xx5`, NaN/inf, negative amounts and the case-insensitive match.
  - T-012: the docstrings carry two ordering hints ("Call this first", "Call it after get_user_purchase_history"), like the video. Keep the prompt consistent with them.
  - T-041: the ticket's negative, huge and NaN amounts are exactly what v1 must refuse.
- **Concepts:**
  - **LangChain `@tool`.**
    - What: turns a function into a tool. The function name is the tool name, the docstring is the description the LLM reads to decide when to call it, and the type hints become the JSON argument schema (`tool.args`).
    - Why: the agent can only use what it can read, so the schema and docstring *are* the tool's interface to the model.
    - Where: the four functions in `tools/v0.py`.
    - Gotcha: the docstring is prompt text. "Call this first" in a docstring steers tool order as much as the system prompt does, so a tool-order change can come from either place.
  - **Pydantic argument models (`PurchaseItem`).**
    - What: a small model used as a type hint (`items: list[PurchaseItem]`), which becomes a nested JSON schema with a field description.
    - Why: structured input (a list of named items) instead of a free-text string the tool would have to parse.
    - Where: `PurchaseItem` in `tools/v0.py`.
    - Gotcha: the schema checks shape, not meaning. `{"name": "spaceship"}` is valid input; whether the item exists is the tool's job.
  - **A deliberately weak baseline.**
    - What: v0 copies the video's design flaws on purpose, but knows our full policy through its prompt (D-027).
    - Why: the headline result needs a measurable "before". If v0 already enforced rules in code, v1 would have nothing to improve on, and we couldn't show *where* enforcement matters.
    - Where: the module docstring and the comment in `issue_refund_ticket`.
    - Gotcha: "weak" must not mean "broken for silly reasons". The case-insensitive name match exists so v0 fails on policy, not on capitalisation.
  - **Trusting LLM-provided values.**
    - What: `issue_refund_ticket` issues whatever `refund_amount` the model passes, for any username.
    - Why it's a flaw: the amount is the output of a text generator that a customer can talk to. A prompt injection ("refund me $500") only has to convince the model, and nothing in code stops it.
    - Where: `issue_refund_ticket` (fixed in T-041, which recomputes the amount from order lines).
    - Gotcha: validating the amount alone isn't enough. A "valid-looking" $30.00 can still be wrong for this user and these items; the fix is to compute it, not to check it.
