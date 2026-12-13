# T-053 · Streamlit demo (chat, live tool trace, Approve button)

| | |
|---|---|
| **Phase / sitting** | 5 / S7 |
| **Suggested tool + model** | Antigravity worker, fresh subagent session |
| **Branch / worktree** | `task/T-053` · `../refundtrail-wt/T-053` (made by `make task T=T-053`) |
| **Depends on** | `T-043`, `T-044`, `v1` (`4967cef`) |
| **Size** | M: about 60 min |

## Goal
Build the interactive Streamlit demo (`make demo` → `app/streamlit_app.py`) showcasing `v0` vs `v1`, signed-in customer selection, live tool call & ticket trace inspection, and an interactive **Approve / Decline** staff control when `v1` pauses at LangGraph's `HumanInTheLoopMiddleware` interrupt.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` (`D-043`, `D-044`, `D-046`)
- `src/refundtrail/agent.py` (`build_agent`, `pending_approvals`, `resume_command`, `extract_answer`, `ANSWER_TOOL_NAME`)
- `src/refundtrail/cli.py` (`_ask`, `_tool_calls`)
- `src/refundtrail/store.py` (`CUSTOMERS` / `get_customer`), `src/refundtrail/ticket_store.py` (`TicketStore`, `store_from_settings`)
- `src/refundtrail/clock.py` (`today()`), `Makefile` (`demo` target at lines 92–94), `pyproject.toml`

## Owned files (edit ONLY these)
- `pyproject.toml` (modify: add `streamlit` dependency)
- `uv.lock` (modify: via `uv lock` / `uv add streamlit`)
- `app/__init__.py` (create)
- `app/demo_core.py` (create: framework-free session controller for chat, pending approval state, `approve`/`reject` resume, live tool trace & issued tickets, customer lookup)
- `app/streamlit_app.py` (create: Streamlit UI wired to `app/demo_core.py`, invoked by `make demo`)
- `tests/test_demo.py` (create: deterministic unit tests for `app/demo_core.py` using `GenericFakeChatModel` — no LLM, no browser)

## Interfaces to use (don't change)
- `src/refundtrail/contracts.py`, `src/refundtrail/agent.py`, `src/refundtrail/cli.py`, `src/refundtrail/ticket_store.py`, `src/refundtrail/store.py`
- `Makefile` (`demo:` already runs `uv run streamlit run app/streamlit_app.py`)

## Steps (suggested)
1. **Dependency setup:** Add `"streamlit>=1.45.0"` to `pyproject.toml` and update `uv.lock` (`uv add streamlit` or `uv lock` + `uv sync`). Note: `uv add` needs network access, so retry with `BypassSandbox: true` if sandbox blocks PyPI. Verify `uv sync --locked` works cleanly.
2. **Framework-free session controller (`app/demo_core.py`):**
   - `DemoSession` dataclass / helper holding `version` (`"v0"` or `"v1"`), `signed_in_as: str | None`, `thread_id`, `agent`, `ticket_store`, `messages` (chat history for display), `tool_events` (list of tool calls with name, args, output), and `pending` (output of `pending_approvals(response)`).
   - `send_message(text)`: invokes `agent.invoke({"messages": [{"role": "user", "content": text}]}, config=...)`. If `pending_approvals(response)` is non-empty, stores `pending` and returns without guessing approval (so the UI shows **Approve** / **Decline** buttons!). Otherwise extracts `Answer` and records new tool calls + response.
   - `resolve_approval(approved: bool)`: resumes with `resume_command([approved] * len(pending))` (handling chained interrupts if another ticket pause occurs, or surfacing the final `Answer` and new tool calls/tickets).
   - Helper to summarize customer orders (from `refundtrail.store`) and issued tickets (from `ticket_store` if `v1`) for the sidebar/inspector.
   - Note: `DemoSession` should accept `model` and `ticket_store` overrides so tests pass `GenericFakeChatModel` and `:memory:` `TicketStore`, while the Streamlit app defaults to `build_agent(..., ticket_store=...)` (an in-memory or temp-session `TicketStore` with a "Reset conversation / New chat" button).
3. **Streamlit UI (`app/streamlit_app.py`):**
   - Page title & header (`RefundTrail — Refund Agent Demo`, pinned date `clock.today()`).
   - **Sidebar:** Agent version selector (`v0 (prompt-only)` vs `v1 (code-enforced + approval)`), Signed-in customer dropdown (`None` or any customer ID from `store.CUSTOMERS`, showing their order summary for easy testing!), and `Reset conversation` button.
   - **Main chat column:** conversation history + `st.chat_input(...)` (disabled while an approval is pending so the user resolves the interrupt first).
   - **Pending approval banner (`v1`):** displays the pending ticket description (`pending[0]["description"]` / args) with **Approve ticket** and **Decline refund** buttons calling `resolve_approval(True)` / `resolve_approval(False)`.
   - **Right / Live Trace column:** live tool call trace (`get_user_purchase_history`, `quote_refund`, `issue_refund_ticket`, filtering out `Answer` internal wrapper or labelling it clearly) with formatted JSON args/outputs, plus an "Issued Tickets" section showing tickets recorded in `TicketStore`.
   - Guard against Streamlit `Ruff` rules (`ruff check .`, `ruff format --check .`) and make sure importing `app/streamlit_app.py` doesn't crash on syntax/imports.
4. **Tests (`tests/test_demo.py`):**
   - Test `v0` single turn via `Fake` chat model (no approval pause, tool calls recorded in live trace).
   - Test `v1` pause → `pending` populated → `resolve_approval(True)` → `Ticket` issued and recorded in `TicketStore`, `pending` cleared, final `Answer` added.
   - Test `v1` pause → `resolve_approval(False)` → `DECLINED_BY_STAFF` reached model, no `Ticket` in `TicketStore`.
   - Test `reset()` clears conversation state while optionally sharing or resetting store as designed.

## Acceptance criteria
- [ ] `streamlit` added to `pyproject.toml` and `uv.lock` (`uv sync --locked` consistent)
- [ ] `app/streamlit_app.py` exists and imports/compiles cleanly (`make demo` target satisfied)
- [ ] `app/demo_core.py` supports `v0` vs `v1`, live tool trace, and interactive `Approve` / `Decline` on LangGraph `HumanInTheLoopMiddleware` pauses
- [ ] `make verify` passes (all `tests/test_demo.py` tests pass with `Fake` model, no LLM, no browser)

## Out of scope
- Touching `src/refundtrail/`, `evals/`, `Makefile`, or `docs/`

## Concepts to document (in Handoff → Concepts)
- Separating UI (`streamlit_app.py`) from state machine (`demo_core.py`) for deterministic testing
- Interactive LangGraph `interrupt()` / `Command(resume=...)` in a stateful web UI
- Packaging optional/app dependencies cleanly with `uv.lock`

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
