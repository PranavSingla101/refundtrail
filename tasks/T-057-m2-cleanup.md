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
- [ ] All 7 findings (`R2`–`R8`) fixed and covered by unit tests
- [ ] `v0` snapshot test (`tests/test_reference_metrics.py`) passes untouched
- [ ] `make verify` passes (no LLM calls in tests; no eval runs)

## Out of scope
- Touching `Makefile`, `docs/runbooks/eval-run.md`, `app/`, or `src/refundtrail/contracts.py`

## Concepts to document (in Handoff → Concepts)
- Tool-level authorization (`signed_in_as` enforcement vs prompt-only identity)
- SQLite `COMMIT` exception handling (`try`/`ROLLBACK`)
- Per-line vs per-ticket invariant checks in evaluators

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
