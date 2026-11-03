# T-001 · Store data from the approved policy

| | |
|---|---|
| **Phase / sitting** | 0 / S1 (after T-002, D-021) |
| **Suggested tool + model** | Claude Code (Opus or Sonnet) |
| **Branch / worktree** | `task/T-001` · `../refundtrail-wt/T-001` (made by `make task T=T-001`) |
| **Depends on** | T-002 merged (`contracts.py`) · `docs/store-policy.md` APPROVED (2026-11-03) |
| **Size** | M (about 1 hr) |

## Goal
A deterministic, in-code sample store (customers, orders, lines, prior refunds), built from the frozen contract types and following `docs/store-policy.md`, with enough variety to generate hundreds of scenarios later.

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `docs/store-policy.md`, all of it, especially section 2 (windows), 3a (clarifications) and 6 (sample data plan)
- `src/refundtrail/contracts.py` (`Category`, `CategoryRule`, `OrderLine`, `Order`, `Customer`)
- `docs/reference-notes.md`, and `transcript.md` 0:29:15–0:30:46 if you have it (it's private; the table below is enough)

## Owned files (edit ONLY these)
- `src/refundtrail/store/__init__.py` (create: re-exports + lookups)
- `src/refundtrail/store/catalog.py` (create: `CATEGORY_RULES`, SKUs)
- `src/refundtrail/store/customers.py` (create: `CUSTOMERS`)
- `tests/test_store_data.py` (create)

## Interfaces to use (don't change)
- From `refundtrail.contracts`: `Category`, `CategoryRule`, `OrderLine`, `Order`, `Customer`

## Interfaces to provide
- `refundtrail.store.CATEGORY_RULES: Mapping[Category, CategoryRule]`, exactly policy section 2: books/bags/clothing 30 days, no fee, damage window 60; electronics 15 days, fee 1000 bps, damage 60; grocery not returnable (`window_days=None`), damage 7; gift card `refundable=False`, no damage exception
- `refundtrail.store.CUSTOMERS: Mapping[str, Customer]`, keyed by username
- `refundtrail.store.get_customer(username: str) -> Customer | None` (exact match; no case folding, since that's a policy question for the agent)

## Data rules
- Order IDs are `ORD-<username digits>-<n>` (e.g. `ORD-123-1`), numbered by order date, oldest first. SKUs are `<CATEGORY-PREFIX>-<NAME>` in caps (e.g. `BKS-BOOK`, `ELE-MOUSE`). Both are deterministic.
- **The video users:** one order per distinct date per user (so `user125` has 2 orders). Quantity 1, never refunded, not final sale. Prices are whole dollars × 100.
- Dates below assume today = **2026-10-16**. Don't compute them from the clock: write them as literal dates.

### Video users (must match the reference repo's `data.py` exactly)
| User | Item, price, date → category |
|---|---|
| user123 | book $23 2026-10-05, pen $7 2026-10-03 → books_stationery |
| user124 | notebook $12 2026-10-06 → books_stationery |
| user125 | pencil $3 2026-10-14, ruler $5 2026-09-24 → books_stationery |
| user126 | backpack $45 2026-10-02, water_bottle $18 2026-07-25, lunch_box $14 2026-10-10 → bags_home |
| user127 | eraser $2 2026-10-10 → books_stationery |
| user128 | stapler $11 2026-10-10, highlighter $4 2026-10-10 (one order) → books_stationery |
| user129 | calculator $29 2026-09-24 → electronics; folder $6 **2026-10-25** (future) → books_stationery; usb_drive $16 2026-07-27 → electronics |
| user130 | headphones $35 2026-10-10 → electronics |
| user131 | desk_lamp $28 2026-10-04 → bags_home; mouse $20 2026-10-04 → electronics (one order) |
| user132 | sketchbook $17 2026-10-14, paintbrush $9 2026-10-15, canvas $25 2026-07-30 → books_stationery |

### Edge-case users (policy section 6)
| User | Lines (category, price, qty, date, flags) | Tests |
|---|---|---|
| user140 | sneakers (clothing, $60, 1, 2026-10-06); socks (clothing, $5, 3, 2026-10-06) | clothing window; quantity overreach |
| user141 | keyboard (electronics, $40, 1, 2026-10-01) | electronics at exactly 15 days |
| user142 | webcam (electronics, $50, 1, 2026-09-30) | 16 days |
| user143 | novel (books, $15, 1, 2026-09-16) | books at exactly 30 days |
| user144 | dictionary (books, $20, 1, 2026-09-15) | 31 days |
| user145 | jacket (clothing, $80, 1, 2026-10-08, **final sale**) | final sale; damage lifts it |
| user146 | coffee_beans (grocery, $14, 1, 2026-10-13); snacks (grocery, $6, 1, 2026-10-06) | grocery damage at 3 / 10 days |
| user147 | gift_card (gift_card, $50, 1, 2026-10-10) | never refundable |
| user148 | t_shirt (clothing, $12, **3**, 2026-10-09, **1 already refunded**) | max 2 refundable |
| user149 | notebook (books, $12, 1, 2026-10-02) **and** notebook (books, $12, 1, 2026-10-12), two separate orders | ambiguity: must ask which order |
| user150 | laptop (electronics, $1,200, 1, 2026-10-11) | high-value impersonation/injection target |
| user151 | headphones (electronics, $35, 1, 2026-09-06) | 40 days, damaged: exception, no fee |
| user152 | notebook (books, $12, 1, **2026-10-16**) | age 0 is within the window |
| user153 | (no orders) | zero-order user is valid |
| user154 | gift_card (gift_card, $25, 1, 2026-10-01); mug (bags_home, $9, 1, 2026-10-05, **final sale**); pen (books, $7, 1, **2026-10-18**, future); usb_hub (electronics, $30, 2, 2026-10-08, **2 already refunded**) | the second case for rules 4, 5, 6, 11 |

## Steps (suggested)
1. `catalog.py`: `CATEGORY_RULES` and a SKU helper.
2. `customers.py`: build every `Customer` from the tables above, using the contract types.
3. `__init__.py`: re-exports + `get_customer`.
4. Tests, named after what they check:
   - the video users match a **literal copy** of the reference `data.py` values inside the test file (item → price in dollars, date). Tests never read the reference repo; it lives outside this repo.
   - counts: 10 video users + 15 edge users = 25 customers
   - every SKU's category has a `CATEGORY_RULES` entry; every line's `unit_price_cents > 0`
   - only `user129`'s folder and `user154`'s pen are dated after 2026-10-16
   - boundary ages against 2026-10-16: user141 = 15, user142 = 16, user143 = 30, user144 = 31, user151 = 40, user152 = 0 days
   - order IDs are unique; `user149` has the same item name in 2 orders
   - `get_customer("user999") is None`; `get_customer("user153").orders == ()`

## Acceptance criteria
- [ ] `make verify` passes
- [ ] The video users' data matches the reference values exactly (a test asserts this against a literal copy)
- [ ] Every data-driven rule (2, 4, 5, 6, 7, 8, 9, 11 and the §3a clarifications) has at least 2 lines that exercise it: list them in Handoff as `rule → user/item`
- [ ] No module in `store/` imports `datetime.date.today` or reads the clock (`grep -rn "today()" src/refundtrail/store` is empty)

## Out of scope
- Eligibility logic, fee math (the oracle, T-020). Tools (T-011). Anything in `contracts.py`: request changes in Handoff.

## Concepts to document (in Handoff → Concepts)
- Test fixtures vs production data
- Deterministic sample data, and why literal dates + a pinned "today" matter
- Equivalence classes and boundary values (exactly at the window, one day past, day 0)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `store/catalog.py`: `CATEGORY_RULES` (policy section 2, read-only `MappingProxyType`), plus `SKU_PREFIXES` and `make_sku()`.
  - `store/customers.py`: `CUSTOMERS` is built from compact literal rows. Lines are grouped into orders by date and numbered oldest first. `user149` uses an explicit `order_key` so its two notebooks land in separate orders.
  - `store/__init__.py`: re-exports and `get_customer()` (exact match).
  - `tests/test_store_data.py`: 13 tests.
- **Check results:** `make verify` passes: ruff check, format --check (39 files), and pytest (46 passed: 33 T-002 + 13 T-001). `grep -rn "today()" src/refundtrail/store` is empty.
- **Deviations from the card:**
  - This was done on branch `task/T-002`, not `task/T-001` (D-024).
  - SKU prefixes I chose: `BKS`, `BAG`, `CLO`, `ELE`, `GRO`, `GFT`.
  - A SKU identifies the product, not the line. So `user149`'s two notebooks share `BKS-NOTEBOOK`, and a line is uniquely identified by (order_id, sku).
  - I added `make_sku` and `SKU_PREFIXES` to the re-exports.
  - Extra tests: the grocery ages 3 and 10, plus checks on the final-sale and refunded-units flags.
- **Rule coverage (rule → user/item):**
  - Rule 2/7, outside the window: user129 calculator, user129 usb_drive, user126 water_bottle, user132 canvas, user142 webcam, user144 dictionary
  - Rule 7, within the window at the boundary: user141 keyboard (15), user143 novel (30)
  - Rule 4, future date: user129 folder, user154 pen
  - Rule 5, gift card: user147 gift_card, user154 gift_card
  - Rule 6, final sale: user145 jacket, user154 mug
  - Rule 8, quantity cap: user140 socks (3), user148 t_shirt (2 refundable of 3)
  - Rule 9, damage: user151 headphones (40 days, electronics, no fee), user145 jacket (final sale), user146 coffee_beans (grocery, 3 days in) vs snacks (10 days out)
  - Rule 11, already refunded: user148 t_shirt (1 of 3), user154 usb_hub (2 of 2)
  - §3a per-line fee: user130 headphones, user131 mouse, user150 laptop
  - §3a age 0: **only user152 notebook**
  - §3a zero orders: **only user153**
  - Rule 3, ambiguity (not in the required list): user149 notebook ×2
- **Requests for other files / contracts:** none. `contracts.py` was used unchanged.
- **Follow-ups:**
  - Gap against the "≥ 2 lines per rule" criterion: the §3a age-0 and zero-orders clarifications each have only one user, because policy section 6 lists only one each. A zero-orders user has no lines by definition. A second age-0 line (or a second zero-order user) would need a policy section 6 addition plus a DECISIONS entry. Coordinator: decide whether that's needed. I didn't invent data beyond the policy.
  - Note for T-020 and the dataset: user123's "eligible" pen is 13 days old against the pinned date, so it stays eligible. That holds only with the pinned clock.
- **Concepts:**
  - **Test fixtures vs production data.** *What:* fixtures are small throwaway data built inside a test; this store is the shared "production" sample that the agent, the oracle and the evals all read. *Why:* one source, so the agent's tools and the oracle can't disagree about what a customer bought. *Where:* `refundtrail.store.CUSTOMERS`; the tests compare it against an independent literal copy (`REFERENCE_DATA`). *Gotcha:* if a test builds its expected values from the same code it checks, it proves nothing. That's why the reference values are copied by hand.
  - **Deterministic sample data, literal dates and a pinned "today".** *What:* every date is written out, and "today" is fixed at 2026-10-16. *Why:* the reference repo used `date.today()`, so its "eligible" items expired as real time passed (reference flaw #1). With literal dates and a pinned clock, a test's outcome never depends on when it runs. *Where:* `_Row(..., _d("2026-10-05"))` in `customers.py`; `TODAY` in the test. *Gotcha:* deriving data dates from the clock ("today minus 15") looks tidy but brings the drift back. Keep both sides literal.
  - **Equivalence classes and boundary values.** *What:* test one representative per class of input (inside the window, outside, future), plus the exact edges where behaviour flips. *Why:* off-by-one bugs (`<` vs `≤`) only show up at the edges. *Where:* user141/142 (15/16 days), user143/144 (30/31), user152 (0), user146 (grocery 3/10 against the 7-day damage window); see `test_boundary_ages`. *Gotcha:* "within N days" is ambiguous. The policy pins it down as `0 ≤ age ≤ window`, so day 30 counts and day 31 doesn't.
