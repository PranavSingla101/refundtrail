# T-001 · Store data from the approved policy

| | |
|---|---|
| **Phase / sitting** | 0 / S1 |
| **Suggested tool + model** | Claude Code (Opus or Sonnet) |
| **Branch / worktree** | `task/T-001` · `../refundtrail-wt/T-001` |
| **Depends on** | T-000 merged · ⚠️ `docs/store-policy.md` status = **APPROVED** |
| **Size** | M |

## Goal
A deterministic, in-code sample store (customers, orders, order lines, refund history) that follows `docs/store-policy.md`, with enough variety to generate hundreds of scenarios.

## Read first
- `docs/store-policy.md` (all of it, including "Sample data plan")
- `docs/reference-notes.md` (the video's 10 users and their items)
- `transcript.md` 0:29:15–0:30:46 (how the video's data looked)

## Owned files
- `src/refundtrail/store/catalog.py` (categories, SKUs, prices, flags)
- `src/refundtrail/store/customers.py` (customers, orders, lines, prior refunds)
- `src/refundtrail/store/__init__.py`
- `tests/test_store_data.py`

## Steps
1. Encode the categories and windows exactly as written in the policy.
2. Port the video's 10 users (`user123`…`user132`) with the same items, prices and dates. Map each item to its category as listed in the policy's sample data plan.
3. Add the new edge-case customers from the policy's sample data plan.
4. Use plain dataclasses or dicts for now. T-002 turns them into the frozen contracts. Keep the field names identical to the policy's terms.
5. Tests: the counts, every SKU has a category, no order is dated after 2026-10-16 except the deliberate future-date case, and the video users match the video's data exactly.

## Acceptance criteria
- [ ] `make verify` passes
- [ ] Every rule in the policy has at least 2 customers/lines that exercise it (list them in Handoff)
- [ ] The video users' data matches the reference repo's `data.py` exactly (a test asserts this against a literal copy of those values inside the test file; tests never read the reference repo, which lives outside this repo)

## Out of scope
- Eligibility logic (that's the oracle, T-020). Tools.

## Concepts to document
- Test fixtures vs production data · deterministic sample data and why seeds and pinned dates matter · equivalence classes / boundary values (exactly at the window)

---

## Handoff
- **What changed:**
- **Check results:**
- **Deviations:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
