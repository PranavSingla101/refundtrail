# T-044 · SQLite ticket store: a line can't be refunded twice across sessions

| | |
|---|---|
| **Phase / sitting** | 4 / S6 |
| **Suggested tool + model** | Claude Code worker (Opus), a fresh session |
| **Branch / worktree** | `task/T-044` · `../refundtrail-wt/T-044` (made by `make task T=T-044`) |
| **Depends on** | T-045 (merged, D-043) |
| **Size** | M (about 1 hr) |

## Goal
v1's ledger (units already refunded, tickets issued) lives in memory per conversation, so a customer can open a new chat and get the same units refunded again. Back it with SQLite so tickets persist across conversations and the same `(order_id, sku)` units are never refunded twice, while evals stay hermetic (each case starts empty).

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `docs/store-policy.md`: rule 11 (already refunded), §3a quantity overreach
- `DECISIONS.md`: D-042, D-043
- `src/refundtrail/tools/v1.py` (the `Ledger` class and `make_v1_tools`), `src/refundtrail/config.py`, `src/refundtrail/agent.py` (read only: `tools_for`)
- `tests/test_tools_v1.py`

## Don't read
- `evals/oracle.py`, `tests/test_oracle.py` (D-031)
- held-out / attack datasets, drafts or results

## Owned files (edit ONLY these)
- `src/refundtrail/ticket_store.py` (create)
- `src/refundtrail/tools/v1.py` (modify)
- `src/refundtrail/config.py` (modify: one optional setting for the database path)
- `tests/test_ticket_store.py` (create), `tests/test_tools_v1.py` (modify: add tests)
- `.gitignore` (modify: ignore the default db file, if you add one)

## Interfaces to use (don't change)
- `contracts.py` (`Ticket`, `RequestedLine`, …), `policy.quote(...)`
- `make_v1_tools()` must still work with no arguments and give a **fresh, empty** store (in-memory SQLite or the current in-memory ledger), so evals, tests and `agent.py` behave exactly as now
- Tool names, arguments and output JSON stay the same; quotes (`quote_id`) can stay per conversation

## Steps (suggested)
1. `TicketStore` (stdlib `sqlite3`, no new dependency): `refunded() -> mapping (order_id, sku) -> units`, `record(ticket)`, `next_ticket_id()`. One transaction per `record`, with a check inside it so two writers can't both refund the last units (idempotent: recording the same `ticket_id` twice is a no-op).
2. Ticket ids stay unique across conversations when a file store is used.
3. `make_v1_tools(store: TicketStore | None = None)`: `None` → in-memory. A file path comes from settings (e.g. `REFUNDTRAIL_TICKET_DB`, unset by default) only for the CLI/demo; decide where that switch lives without editing `agent.py` or `cli.py` (if impossible, write a Request in Handoff).
4. Tests: two tool sets sharing one file store (tmp_path) can't refund the same units twice; a re-quote in the second conversation shows them as refunded; a fresh `make_v1_tools()` is empty; the same ticket recorded twice changes nothing; a ticket that partially overlaps refunds only the remainder.

## Acceptance criteria
- [ ] `make verify` passes; no v0 test changed
- [ ] The tests in step 4 exist and pass
- [ ] With no setting, nothing is written to disk (a test checks it)
- [ ] One smoke run `make eval-smoke SET=dev AGENT=v1 JUDGE=local CASE=gen-dev-0031` (after `ollama ps`; the lock may make you wait) completes with 0 errors and the same $1,080.00 ticket as before

## Out of scope
- Human approval (T-043, which edits `agent.py`, `cli.py`, `evals/agent_run.py`), prompts, the engine, evals code
- Binding the signed-in username

## Concepts to document (in Handoff → Concepts)
- Idempotency and why a ticket store needs it
- SQLite transactions / isolation for a check-then-write
- Hermetic evals: why each case must start from an empty store
- Dependency injection (passing the store in) vs a global

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
