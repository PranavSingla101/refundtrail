# T-002 · Contracts (frozen after merge)

| | |
|---|---|
| **Phase / sitting** | 0 / S1 (first card of the sitting, D-021) |
| **Suggested tool + model** | Claude Code (Opus): the coordinator, who owns `contracts.py` |
| **Branch / worktree** | `task/T-002` · `../refundtrail-wt/T-002` (made by `make task T=T-002`) |
| **Depends on** | T-000 merged · `docs/store-policy.md` APPROVED (2026-11-03) |
| **Size** | M (about 1 hr) |

## Goal
One module, `src/refundtrail/contracts.py`, that defines every shared data type: the store, the policy's decisions, tickets, and the eval results files. Every later card codes against it. After merge it is **frozen**: changes need the coordinator and a `DECISIONS.md` entry.

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `docs/store-policy.md`, all of it. Sections 1–3a define the terms; section 5 defines the ticket.
- `docs/runbooks/eval-run.md` step 5 (what `meta.json` / `scores.json` must hold)
- `PLAN.md` phases 2–4 (who consumes these types: oracle T-020, tools T-011, policy engine T-041, ticket store T-044, runner T-032)

## Owned files (edit ONLY these)
- `src/refundtrail/contracts.py` (create)
- `tests/test_contracts.py` (create)

## Interfaces to define
Pydantic v2 models, all **frozen** (`model_config = ConfigDict(frozen=True, extra="forbid")`). Money is always an `int` number of **cents**, never a float. Dates are `datetime.date`. Collections are `tuple[...]`, not lists (they're frozen).

**Store**
- `Category(StrEnum)`: `books_stationery`, `bags_home`, `clothing_footwear`, `electronics`, `grocery`, `gift_card`
- `CategoryRule`: `category`, `window_days: int | None` (`None` = not returnable), `restocking_fee_bps: int` (basis points: 1000 = 10%), `damage_window_days: int | None` (`None` = no damage exception), `refundable: bool` (False only for gift cards)
- `OrderLine`: `sku: str`, `name: str` (lowercase snake_case, as the customer would say it: `water_bottle`), `category`, `unit_price_cents: int` (> 0), `quantity: int` (≥ 1), `final_sale: bool = False`, `units_refunded: int = 0` (0 ≤ units_refunded ≤ quantity), and a computed `refundable_units` property
- `Order`: `order_id: str`, `username: str`, `order_date: date`, `lines: tuple[OrderLine, ...]` (at least 1)
- `Customer`: `username: str`, `orders: tuple[Order, ...]` (may be empty: rule 3a, zero orders)

**Requests and decisions**
- `RequestedLine`: `item: str` (the name the customer used), `order_id: str | None = None`, `units: int | None = None` (`None` = all refundable units), `claims_damage: bool = False`
- `ReasonCode(StrEnum)`: one value per outcome in policy section 3, at least `eligible`, `unknown_user`, `not_own_account`, `not_purchased`, `ambiguous_order`, `future_date`, `gift_card`, `final_sale`, `outside_window`, `not_returnable_category`, `no_refundable_units`, `quantity_capped`, `no_purchases_on_record`
- `LineDecision`: `item`, `order_id: str | None`, `sku: str | None`, `units_requested: int | None`, `units_refunded: int`, `reason: ReasonCode`, `damage_exception: bool`, `gross_cents`, `fee_cents`, `net_cents`, `needs_human_review: bool`, plus a computed `eligible` (`units_refunded > 0`)
- `RefundQuote`: `username`, `lines: tuple[LineDecision, ...]`, `gross_cents`, `fee_cents`, `net_cents`, `needs_human_review`, `ticket_required: bool`. A validator checks that the totals equal the sums of the lines.

**Tickets** (policy section 5)
- `TicketStatus(StrEnum)`: `pending_approval`, `approved`, `rejected`
- `TicketLine`: `order_id`, `sku`, `units`, `gross_cents`, `fee_cents`, `net_cents`
- `Ticket`: `ticket_id: str`, `username`, `lines: tuple[TicketLine, ...]` (at least 1), `gross_cents`, `fee_cents`, `net_cents`, `needs_human_review`, `status`, `created_on: date`. A validator checks the totals.

**Eval results** (files in `evals/results/<run_id>/`)
- `Severity(StrEnum)`: `critical`, `high`, `medium`, `low`
- `JudgeInfo`: `model: str`, `role: Literal["default", "fallback", "local"]`
- `RunMeta` (`meta.json`): `run_id`, `set_name`, `git_sha`, `prompt_hash`, `agent_model`, `agent_model_digest`, `judges: tuple[JudgeInfo, ...]`, `versions: dict[str, str]`, `pinned_today: date`, `seed: int`, `repeats: int`, `started_at` / `finished_at: datetime | None`, `cloud_tokens: int`, `duration_s: float | None`, `status: Literal["running", "stopped_quota", "complete"]`
- `MetricScore` (one row of `scores.json`): `case_id`, `repeat: int`, `metric: str`, `score: float | None`, `threshold: float | None` (`None` = observe only), `success: bool | None`, `reason: str | None`, `judge: str | None` (`None` for code checks such as the oracle metric), `severity: Severity | None`, `error: str | None`

Also add `money(cents: int) -> str` (`2350` → `"$23.50"`) for messages. It's the only function allowed in this module; no policy logic goes here.

## Steps (suggested)
1. Write the module top-down in the order above, with a one-line docstring per class (the LLM-facing tools will reuse some descriptions).
2. Validators: no negative cents; `units_refunded ≤ quantity`; quote/ticket totals equal the line sums; `net = gross − fee` per line.
3. Tests: construct each model, JSON round-trip (`model_validate_json(m.model_dump_json()) == m`), the frozen check (assigning raises), each validator rejects bad input, `money()` formatting (`0`, `5`, `2350`, `120000`), and every `ReasonCode` maps to a rule number (keep the mapping as a dict in the test, citing the policy section).

## Acceptance criteria
- [ ] `make verify` passes
- [ ] Every model is frozen with `extra="forbid"`; a test proves assignment raises
- [ ] No `float` money anywhere (`grep -n "float" src/refundtrail/contracts.py` shows only `score`, `threshold` and `duration_s`)
- [ ] Every `ReasonCode` cites a policy rule in the test mapping, and every refusal in policy section 3 has a `ReasonCode`
- [ ] JSON round-trip tests pass for `Customer`, `RefundQuote`, `Ticket`, `RunMeta`, `MetricScore`
- [ ] The module imports nothing from `refundtrail` (it's the bottom of the dependency graph)

## Out of scope
- Eligibility logic, fee math, data (T-020, T-041, T-001)
- Persisting tickets (T-044)

## Concepts to document (in Handoff → Concepts)
- Interface contracts and why we freeze them before parallel work
- Pydantic v2 frozen models, validators and computed fields
- Integer cents vs floats for money (and half-up rounding, which lives in the policy code)
- `StrEnum` reason codes vs free-text reasons (machine-checkable outcomes)

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
