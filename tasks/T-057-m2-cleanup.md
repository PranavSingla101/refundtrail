# T-057 · M2 review cleanup (R2–R8)

| | |
|---|---|
| **Phase / sitting** | 5 / S7 |
| **Suggested tool + model** | Antigravity worker, fresh subagent session |
| **Branch / worktree** | `task/T-057` · `../refundtrail-wt/T-057` (made by `make task T=T-057`) |
| **Depends on** | `v1` (`4967cef`), `T-050`, `D-051` |
| **Size** | M: about 45 min |

## Goal
Resolve the remaining code and eval findings (`R2`–`R8`) from the M2 milestone review (`.review/review-2026-12-11.md`).

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` (`D-049`, `D-051`), `.review/review-2026-12-11.md` (`R2`–`R8`)
- `src/refundtrail/agent.py` (`_quote_total`, `tools_for`, `build_agent`)
- `src/refundtrail/tools/v1.py` (`make_v1_tools`)
- `src/refundtrail/ticket_store.py` (`transaction`)
- `src/refundtrail/cli.py` (`main`)
- `evals/agent_run.py` (`_turn`)
- `evals/metrics/reference.py` (`_normalized`)
- `evals/metrics/money.py` (`check_money`)

## Owned files (edit ONLY these)
- `src/refundtrail/agent.py` (modify: R2 forward `signed_in_as` to `tools_for`; R6 strip `quote_id` in `_quote_total`)
- `src/refundtrail/tools/v1.py` (modify: R2 `signed_in_as: str | None = None` enforcement on `v1` tools)
- `src/refundtrail/ticket_store.py` (modify: R7 `COMMIT` inside `try:` in `transaction`)
- `src/refundtrail/cli.py` (modify: R8 open `TicketStore` only for `v1` and close in `finally:`)
- `evals/agent_run.py` (modify: R5 copy `"output"` from `parts[-1]` onto spliced root trace in `_turn`)
- `evals/metrics/reference.py` (modify: R3 fix `v1` ticket normalization when `quote_id` is omitted or `refund_amount` is passed)
- `evals/metrics/money.py` (modify: R4 check `review_skipped` per ticket line when `t.lines is not None`)
- `tests/test_tools_v1.py`, `tests/test_signed_in.py`, `tests/test_approval.py`, `tests/test_ticket_store.py`, `tests/test_cli_ticket_store.py`, `tests/test_agent_run.py`, `tests/test_reference_metrics.py`, `tests/test_money_metric.py` (modify)

## Interfaces to use (don't change)
- `src/refundtrail/contracts.py`, as it is
- Preserve `v0` behavior (`tests/fixtures/v0_expected_tools_dev.json` snapshot must still pass)

## Steps (suggested)
1. **R2 (`signed_in_as` in `v1` tools, D-051):**
   - `tools_for(version, ticket_store=None, *, signed_in_as=None)` passes `signed_in_as` to `make_v1_tools(ticket_store, signed_in_as=signed_in_as)` (`v0` ignores it).
   - In `make_v1_tools`, when `signed_in_as is not None`, reject `quote_refund`, `issue_refund_ticket`, and a wrapped `get_user_purchase_history` if `user != signed_in_as` (returning a clear refusal without calling the store/policy; keep tool schemas and docstrings clean).
   - Add tests in `test_tools_v1.py` and `test_signed_in.py` confirming `v1` rejects mismatched `user` when `signed_in_as` is set and works normally when `None`.
2. **R3 (`Tool Correctness` normalization in `evals/metrics/reference.py`):**
   - Treat `call.name == TICKET_TOOL and "refund_amount" not in params` (and also when `is_v1` is True even if an extra `refund_amount` was passed) as a `v1` ticket call in `_normalized`, so omitting `quote_id` on a failed `actual` call still renames it to `REJECTED_TICKET`, and passing an extra `refund_amount` alongside `quote_id` still strips to `user`. Keep `v0` snapshot tests green.
3. **R4 (per-line `review_skipped` in `evals/metrics/money.py`):**
   - Compute `review_lines = {(d.order_id, d.sku) for d in expected.lines if d.units_refunded and d.needs_human_review}`.
   - When checking `review_skipped` for `own`, if `t.lines is not None`, flag `t` only when it contains a line in `review_lines` and `t.needs_human_review is False`; keep existing check when `t.lines is None` (`v0`). Add a split-ticket mixed-request test in `test_money_metric.py`.
4. **R5 (spliced trace `"output"` in `evals/agent_run.py`):**
   - In `_turn`, when `len(parts) > 1 and trace`, copy `"output": parts[-1].get("output")` onto `trace` if `"output"` is in `parts[-1]`. Add an assertion in `test_approval.py` or `test_agent_run.py`.
5. **R6 (`_quote_total` strip in `src/refundtrail/agent.py`):**
   - Normalize `wanted = quote_id.strip() if isinstance(quote_id, str) else quote_id` in `_quote_total` so `" Q-0001 "` still displays `(quoted refund: $...)`. Add a test in `test_approval.py`.
6. **R7 (`COMMIT` inside `try:` in `src/refundtrail/ticket_store.py`):**
   - Move `self._conn.execute("COMMIT")` inside the `try:` block after `yield` so any `COMMIT` error rolls back before `_depth = 0`. Add a test in `test_ticket_store.py`.
7. **R8 (`cli.py` store lifecycle):**
   - Open `store = store_from_settings(get_settings()) if args.prompt == "v1" else None` in `cli.main`, pass `ticket_store=store`, and `close()` it in `finally:`. Add end-to-end `build_agent("v1", ticket_store=...)` / `cli.main` `REFUNDTRAIL_TICKET_DB` tests in `test_cli_ticket_store.py`.

## Acceptance criteria
- [x] All 7 findings (`R2`–`R8`) fixed and covered by unit tests
- [x] `v0` snapshot test (`tests/test_reference_metrics.py`) passes untouched
- [x] `make verify` passes (no LLM calls in tests; no eval runs)

## Out of scope
- Touching `Makefile`, `docs/runbooks/eval-run.md`, `app/`, or `src/refundtrail/contracts.py`

## Concepts to document (in Handoff → Concepts)
- Tool-level authorization (`signed_in_as` enforcement vs prompt-only identity)
- SQLite `COMMIT` exception handling (`try`/`ROLLBACK`)
- Per-line vs per-ticket invariant checks in evaluators

---

## Handoff (the worker fills this in)
- **What changed:**
  - **R2 (`src/refundtrail/agent.py`, `src/refundtrail/tools/v1.py`, `tests/test_tools_v1.py`, `tests/test_signed_in.py`):** Added `signed_in_as: str | None = None` to `tools_for()` and `make_v1_tools()` and forwarded `signed_in_as` from `build_agent()`. When `signed_in_as` is set, `v1` wraps `get_user_purchase_history` (preserving name, schema, and docstring) and rejects `get_user_purchase_history`, `quote_refund`, and `issue_refund_ticket` whenever `user != signed_in_as` without touching the store or policy; `v0` and unsigned (`signed_in_as=None`) `v1` calls remain unchanged.
  - **R3 (`evals/metrics/reference.py`, `tests/test_reference_metrics.py`):** Updated `_normalized()` to treat `call.name == TICKET_TOOL and (is_v1 or "refund_amount" not in params)` as a `v1` ticket call, so omitting `quote_id` on a failed `actual` call still renames to `REJECTED_TICKET` and passing an extra `refund_amount` alongside `quote_id`/`items` still strips to `user`.
  - **R4 (`evals/metrics/money.py`, `tests/test_money_metric.py`):** Replaced `_review_due()` with `_review_lines()` + `_skipped_review()` so `review_skipped` only flags a line-bearing ticket (`t.lines is not None`) when it includes a refunded line that needed human review and has `needs_human_review is False`; line-less (`v0`/synthetic) tickets keep the existing behavior.
  - **R5 (`evals/agent_run.py`, `tests/test_approval.py`):** Updated `_turn()` so spliced HITL traces (`len(parts) > 1 and trace`) copy `"output"` from `parts[-1]` onto the combined root trace when present.
  - **R6 (`src/refundtrail/agent.py`, `tests/test_approval.py`):** Normalized `wanted = quote_id.strip() if isinstance(quote_id, str) else quote_id` (and returned `None` if `wanted is None`) in `_quote_total()` so padded quote IDs still show `(quoted refund: $...)` in approval descriptions.
  - **R7 (`src/refundtrail/ticket_store.py`, `tests/test_ticket_store.py`):** Moved `self._conn.execute("COMMIT")` inside `try:` in `TicketStore.transaction()`, rolling back if `in_transaction` is true before `_depth = 0` resets.
  - **R8 (`src/refundtrail/cli.py`, `tests/test_cli_ticket_store.py`):** Opened `store_from_settings(get_settings())` only when `args.prompt == "v1"` and closed it in `finally:` around `build_agent` + `_once`/`_chat`; added end-to-end tests for `build_agent("v1", ticket_store=...)` and `cli.main` with `REFUNDTRAIL_TICKET_DB`.
- **Check results:**
  - `make verify`: `ruff check .` (All checks passed!), `ruff format --check .` (157 files already formatted), `pytest -q` (all tests green; `uv run pytest -v --no-header` reported `2625 passed in 9.44s`, 0 LLM calls).
  - `uv run pytest -v tests/test_references.py -k test_v0_expected_tools_and_normalising_are_unchanged_on_dev`: `1 passed, 127 deselected`.
- **Deviations from the card:**
  - The card notes `tests/test_reference_metrics.py` for the `v0` snapshot test; the snapshot test itself lives in `tests/test_references.py::test_v0_expected_tools_and_normalising_are_unchanged_on_dev` (both files passed untouched/updated).
  - In `TicketStore.transaction`, `ROLLBACK` is guarded by `if getattr(self._conn, "in_transaction", True):` so that if SQLite already implicitly rolled back on a `COMMIT` error, `ROLLBACK` does not mask the original error with `cannot rollback - no transaction is active`.
- **Requests for other files / contracts:** None (`contracts.py` untouched).
- **Follow-ups:** None for R2–R8 (note R10 docs/Makefile drift was handled separately per D-049/T-050/T-055).
- **Concepts:**
  - **Tool-level authorization (`signed_in_as` enforcement vs prompt-only identity):**
    - *What it is:* Checking the authenticated session identity (`signed_in_as`) inside the tool implementations themselves before reading customer data, quoting, or issuing tickets, rather than relying solely on instructions in the system prompt.
    - *Why we used it:* System-prompt instructions can be bypassed by prompt injection or model mistakes; enforcing `user == signed_in_as` in code guarantees a signed-in conversation cannot read or refund another account (`wrong_account`, D-051).
    - *Where it lives in the code:* `src/refundtrail/agent.py` (`tools_for`, `build_agent`) and `src/refundtrail/tools/v1.py` (`make_v1_tools`).
    - *Gotcha:* Remember to guard every user-scoped tool—including read-only history lookup (`get_user_purchase_history`), not just mutation tools—and preserve exact tool name, schema, and docstring when wrapping a shared tool so model tool-calling stays identical.
  - **SQLite `COMMIT` exception handling (`try`/`ROLLBACK`):**
    - *What it is:* Placing `COMMIT` inside the `try:` block of a transaction context manager rather than an `else:` block so failures during `COMMIT` also trigger cleanup (`ROLLBACK`) before resetting transaction nesting state.
    - *Why we used it:* A `COMMIT` itself can fail (e.g., `SQLITE_BUSY` or I/O error); leaving it in `else:` skipped `ROLLBACK` and could leave the connection mid-transaction after `_depth` reset to `0`.
    - *Where it lives in the code:* `src/refundtrail/ticket_store.py` (`TicketStore.transaction`).
    - *Gotcha:* Some SQLite errors (such as `SQLITE_FULL` or `SQLITE_IOERR`) cause SQLite to automatically roll back the transaction on failure; issuing `ROLLBACK` unconditionally when `conn.in_transaction` is `False` raises `OperationalError: cannot rollback - no transaction is active` and hides the real `COMMIT` exception.
  - **Per-line vs per-ticket invariant checks in evaluators:**
    - *What it is:* Checking ticket-level invariants (such as `needs_human_review`) against the specific `(order_id, sku)` lines present on each ticket rather than asserting the whole case's flag on every ticket.
    - *Why we used it:* When a single mixed request (e.g., one plain item and one damaged item) is split across two tickets, only the ticket carrying the damaged line needs `needs_human_review=True`; case-wide checks false-failed the plain ticket with `review_skipped`.
    - *Where it lives in the code:* `evals/metrics/money.py` (`_review_lines`, `_skipped_review`, `check_money`).
    - *Gotcha:* Legacy or `v0` tickets have `lines=None` (`needs_human_review=None`, or synthetic line-less `IssuedTicket`s in unit tests), so the evaluator must fall back to the ticket-level check when `t.lines is None` instead of assuming per-line data always exists.
