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
  - New `src/refundtrail/ticket_store.py`: `TicketStore(path=None)` on stdlib `sqlite3` (None = `:memory:`). `refunded()`, `next_ticket_id()` (from `MAX(seq)`, so unique per file), `tickets()`, `record(ticket, *, seen=None)`, `transaction()` (`BEGIN IMMEDIATE`, re-entrant). `record` is one transaction and idempotent: same `ticket_id` + same payload → no-op (returns False); same id, different payload → `TicketIdConflict`; if `seen` (the `refunded()` snapshot the ticket was decided from) no longer matches for the ticket's lines → `StaleRefunds`, nothing written. `store_from_settings(settings)` for the CLI/demo.
  - `tools/v1.py`: `make_v1_tools(store: TicketStore | None = None)`. `Ledger` → `QuoteBook` (quotes only, still per conversation). `issue_refund_ticket` reads refunded units, decides, takes the id and records all inside one `store.transaction()`. Tool names, arguments and output JSON unchanged.
  - `config.py`: `ticket_db: Path | None = None` from `REFUNDTRAIL_TICKET_DB` (unset by default).
  - Tests: `tests/test_ticket_store.py` (9) and 4 new tests in `tests/test_tools_v1.py` (two tool sets on one file can't refund twice and the re-quote shows `no_refundable_units`; partial overlap refunds only the remainder with `TKT-0002`; no store writes nothing to disk even with the env var set; a fresh `make_v1_tools()` is empty). Idempotency is in the store tests.
- **Check results:** `make verify` green (ruff + full pytest, exit 0). No v0 test changed; existing v1 tests unchanged and passing. Smoke `make eval-smoke SET=dev AGENT=v1 JUDGE=local CASE=gen-dev-0031`: **not run** — the lock refused it (coordinator eval pid 33045 running; `with_lock.sh` exits 75 instead of waiting). Coordinator: please run it after your eval; expect $1,080.00 on `TKT-0001`.
- **Deviations from the card:** none in behaviour. `.gitignore` untouched (no default db file). The "check inside the transaction" is the `seen` snapshot comparison plus the tool holding `BEGIN IMMEDIATE` across read-decide-write (the store can't check purchase limits itself; the engine does).
- **Requests for other files / contracts:** **the switch is not wired yet** — it needs `agent.py`/`cli.py` (T-043's files). Proposed: `build_agent(..., ticket_store: TicketStore | None = None)` → `tools_for(version, store)` → `make_v1_tools(store)`; `cli.py` passes `store_from_settings(get_settings())`. `evals/agent_run.py` must keep passing nothing.
- **Follow-ups:** ticket status updates (approve/reject from T-043) could write back to the store; a rejected ticket should probably free its units — needs a policy decision.
- **Concepts:**
  - *Idempotency:* doing an operation twice has the same effect as once. Tool calls get retried/replayed (timeouts, resumed graphs); without it a retry double-refunds. Lives in `TicketStore.record` (ticket_id UNIQUE + payload compare). Gotcha: idempotency on the id alone would silently swallow a *different* ticket with a reused id — hence `TicketIdConflict`.
  - *SQLite transactions for check-then-write:* `BEGIN IMMEDIATE` takes the write lock before the read, so no second writer can read the same "free" units. In `TicketStore.transaction()` and `issue_refund_ticket`. Gotcha: Python's `sqlite3` opens implicit deferred transactions by default; we set `isolation_level=None` so only our explicit BEGINs count, and a deferred `BEGIN` would allow the race.
  - *Hermetic evals:* each case must start from an empty store, or one case's tickets change the next case's expected money and results depend on run order. `make_v1_tools()` with no args → `:memory:`; the env var is never read there (a test checks no file appears). Gotcha: reading the setting inside the factory "for convenience" would quietly break this whenever the var is set in `.env`.
  - *Dependency injection vs a global:* the store is passed into `make_v1_tools(store)` instead of being a module-level singleton, so tests/evals choose isolation and the CLI chooses persistence without either knowing about the other. Gotcha: the injection point has to reach the caller — here that means `agent.py` must grow a parameter (Request above).
