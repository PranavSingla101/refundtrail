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
- [x] `streamlit` added to `pyproject.toml` and `uv.lock` (`uv sync --locked` consistent)
- [x] `app/streamlit_app.py` exists and imports/compiles cleanly (`make demo` target satisfied)
- [x] `app/demo_core.py` supports `v0` vs `v1`, live tool trace, and interactive `Approve` / `Decline` on LangGraph `HumanInTheLoopMiddleware` pauses
- [x] `make verify` passes (all `tests/test_demo.py` tests pass with `Fake` model, no LLM, no browser)

## Out of scope
- Touching `src/refundtrail/`, `evals/`, `Makefile`, or `docs/`

## Concepts to document (in Handoff → Concepts)
- Separating UI (`streamlit_app.py`) from state machine (`demo_core.py`) for deterministic testing
- Interactive LangGraph `interrupt()` / `Command(resume=...)` in a stateful web UI
- Packaging optional/app dependencies cleanly with `uv.lock`

---

## Handoff (the worker fills this in)
- **What changed:**
  - `pyproject.toml`, `uv.lock`: added `"streamlit>=1.45.0"` via `uv add "streamlit>=1.45.0"` (resolved `streamlit==1.68.0`, verified with `uv sync --locked`).
  - `app/__init__.py`: added package marker.
  - `app/demo_core.py`: added `DemoSession`, `ChatMessage`, `ToolEvent`, `list_customer_usernames`, `summarize_customer`, and `summarize_ticket`. Supports `v0` vs `v1`, `signed_in_as`, `TicketStore` injection (`v1`), live tool trace extraction (excluding the `Answer` wrapper and parsing JSON tool outputs), `HumanInTheLoopMiddleware` pause detection (`pending_approvals`) + `resolve_approval(approved)` (`resume_command`, including chained interrupts), and `reset(version=..., signed_in_as=..., clear_tickets=...)`.
  - `app/streamlit_app.py`: added the Streamlit UI (`make demo` → `uv run streamlit run app/streamlit_app.py`) with header showing active version, model, and pinned `clock.today()`, sidebar controls (`v0` vs `v1`, signed-in customer selector with order/age summary, `Reset chat`, `Clear tickets` when in-memory), main chat column with pending approval banner (**Approve ticket** / **Decline refund** buttons and disabled chat input while paused), and right trace column showing live tool calls + `v1` issued tickets.
  - `tests/test_demo.py`: added 8 deterministic tests covering `v0` single turn, `v1` pause/approve, `v1` pause/decline (`DECLINED_BY_STAFF` reaching model), chained interrupts and guards, `reset()` store behavior, customer/ticket summaries, and `streamlit.testing.v1.AppTest` import + approve/decline UI flows using `GenericFakeChatModel` (no LLM, no browser).
- **Check results:**
  - `uv sync --locked`: resolved 112 packages, checked 109 packages, exit 0.
  - `uv run pytest tests/test_demo.py -v`: 8 passed.
  - `make verify` (`ruff check .`, `ruff format --check .`, `uv run pytest -q`): passed with 0 errors.
- **Deviations from the card:**
  - None. (`app/streamlit_app.py` also includes a `Clear tickets` button alongside `Reset chat` when `REFUNDTRAIL_TICKET_DB` is unset so in-memory multi-conversation demos can be wiped on demand.)
- **Requests for other files / contracts:**
  - None.
- **Follow-ups:**
  - Optional manual smoke test with a running local Ollama server via `make demo` (`uv run streamlit run app/streamlit_app.py`).
- **Concepts:**
  - **Separating UI (`streamlit_app.py`) from state machine (`demo_core.py`) for deterministic testing:**
    - *What it is:* Keeping conversation state, agent invocation, interrupt handling, and store queries in a plain Python module (`app/demo_core.py`) while keeping `app/streamlit_app.py` strictly as a thin view layer over `st.session_state["demo_session"]`.
    - *Why we used it:* Streamlit re-runs the entire script top-to-bottom on every widget interaction, and testing UI widgets directly is slower and more brittle than unit-testing a stateful Python controller. Separating them lets `tests/test_demo.py` test `DemoSession` directly with `GenericFakeChatModel` and still exercise the UI via `streamlit.testing.v1.AppTest`.
    - *Where it lives:* `app/demo_core.py` (`DemoSession`, `ChatMessage`, `ToolEvent`, summary helpers) and `app/streamlit_app.py` (`_get_session`, `_render_sidebar`, `_render_chat`, `_render_trace`, `main`).
    - *One gotcha:* `streamlit run app/streamlit_app.py` adds `app/` (the script's directory) to `sys.path` rather than the repo root, so `from app.demo_core import ...` can fail with `ModuleNotFoundError` unless the repo root is ensured on `sys.path` before importing `app.*`.
  - **Interactive LangGraph `interrupt()` / `Command(resume=...)` in a stateful web UI:**
    - *What it is:* When `v1`'s `HumanInTheLoopMiddleware` intercepts `issue_refund_ticket`, `agent.invoke(...)` returns a partial state containing `__interrupt__` (`pending_approvals(response)`) without executing the tool or producing `Answer`. Resuming passes `Command(resume={"decisions": [...]})` (`resume_command`) on the same `thread_id` via the LangGraph checkpointer.
    - *Why we used it:* In a terminal (`cli.py`), `input()` blocks synchronously inside a `while` loop; in a web UI, each HTTP/rerun cycle must return so the browser can render **Approve ticket** / **Decline refund** buttons and wait for the staff click on a later rerun.
    - *Where it lives:* `DemoSession.send_message`, `DemoSession.resolve_approval`, and `DemoSession._handle_response` in `app/demo_core.py`, wired to the approval banner and disabled `st.chat_input` in `app/streamlit_app.py`.
    - *One gotcha:* A resumed turn can pause again if the model emits another gated ticket call (chained interrupts), so `resolve_approval` must inspect `pending_approvals(response)` again before extracting `Answer`, and the chat input must stay disabled while `session.pending` is non-empty.
  - **Packaging optional/app dependencies cleanly with `uv.lock`:**
    - *What it is:* Declaring `"streamlit>=1.45.0"` in `pyproject.toml` and updating `uv.lock` via `uv add` so `uv sync --locked` (used in CI) reproduces the exact transitive dependency graph (`streamlit==1.68.0` and its runtime deps).
    - *Why we used it:* Without updating `uv.lock`, `make demo` would fail for fresh environments and `uv sync --locked` in `.github/workflows/ci.yml` would reject a modified `pyproject.toml`.
    - *Where it lives:* `pyproject.toml` (`[project].dependencies`) and `uv.lock`.
    - *One gotcha:* When switching widget-backed settings (like agent version or signed-in customer) in Streamlit, you must reset and rebuild the `DemoSession` (`build_agent`) before rendering/invoking because `signed_in_as` and `version` are compiled into the system prompt and tool list at agent build time.
