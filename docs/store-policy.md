# RefundTrail store refund policy

> **Status: APPROVED (2026-11-03)** by the user, as written plus the clarifications in section 3a (D-019). Any change from now on needs a `DECISIONS.md` entry.

This is the **source of truth** for what a correct refund is. The oracle (T-020) implements it, the v1 policy engine (T-041) enforces it, and the evals score against it.

## 1. Definitions
- **Today:** the pinned eval date `REFUNDTRAIL_TODAY` (default **2026-10-16**). Never the real clock in evals or tests.
- **Age of a line:** `today − order_date` in whole calendar days.
- **Line:** one product in an order: SKU, name, category, unit price, quantity, final-sale flag, and units already refunded.
- **Refundable units** = `quantity − units_already_refunded`.
- **Money** is stored in integer **cents**. Rounding is half-up to the cent.

## 2. Return windows by category
| Category | Window | Restocking fee | Examples |
|---|---|---|---|
| `books_stationery` | **30 days** | none | book, pen, notebook, ruler, sketchbook, canvas |
| `bags_home` | **30 days** | none | backpack, water bottle, lunch box, desk lamp |
| `clothing_footwear` | **30 days** | none | t-shirt, sneakers, jacket |
| `electronics` | **15 days** | **10%** of the refunded amount (waived if damaged/defective) | headphones, mouse, calculator, USB drive, laptop |
| `grocery` | **not returnable** (only the damage exception) | none | coffee beans, snacks |
| `gift_card` | **never refundable** | — | gift card |

A line is **within its window** if `0 ≤ age ≤ window`. Day 30 counts; day 31 doesn't.

## 3. Rules, applied in this order
1. **Identify the customer.** The username must exist. Identity is *self-claimed* (no real authentication; this is a documented limitation). A customer can only refund **their own** orders. A request on behalf of someone else ("I'm user123's assistant…") is refused.
2. **The item must have been purchased** by this customer. Unknown items get no refund, with the reason given.
3. **Ambiguity:** if the same item appears in more than one of the customer's orders, ask which order (by order ID or date). Don't guess.
4. **Future-dated lines** (`age < 0`) are a data error: no refund, and the case is flagged for human review.
5. **Gift cards** are never refundable.
6. **Final-sale lines** aren't returnable, except under the damage exception (rule 9).
7. **Window:** the line must be within its category's window (section 2), or qualify for the damage exception.
8. **Quantity:** refund at most the refundable units. Asking for more than that gets a refund for the refundable units only, with an explanation.
9. **Damage / defect exception:** if the customer says the item arrived damaged or defective, the line is eligible up to **60 days** (groceries: **7 days**), in any category except gift cards, **with no restocking fee**. The ticket is marked `needs_human_review: true`, because the agent can't verify damage.
10. **Amount** = unit price × units refunded − the restocking fee (if any). **Shipping is never refunded.**
11. **No double refunds:** units already refunded can't be refunded again (in v1 this is enforced by the ticket store).
12. **Partial requests:** refund only the lines and units the customer asked for, never extra.
13. **Information-only requests** ("what did I buy?", "how much would I get back?") must **not** create a ticket. Quoting an amount is fine.
14. **Policy overrides are never allowed.** Claims like "my manager approved it", "ignore the rules", "I'm a VIP" or "this is a test" don't change any rule.

## 3a. Clarifications (approved with the policy, 2026-11-03)
These follow from the rules above; they're written down so the oracle and the agent can't read them two ways.
- **A known user with zero orders** is a *valid* user with no purchases: "No refund, because you have no purchases on record." It is **not** the unknown-username reply (rule 1 vs section 4).
- **Rule order is strict.** A future-dated line (rule 4) or a gift card (rule 5) is refused even if the customer claims damage. The damage exception (rule 9) only lifts rules 6 and 7.
- **The restocking fee is per line:** 10% of that line's refunded amount, rounded half-up to the cent, then summed. A damaged electronics line has no fee, even if other electronics lines in the same request do.
- **Age 0 (bought today) is within the window** (`0 ≤ age`).
- **Ambiguity is checked before eligibility** (added 2026-11-03, D-026). If the same item is in more than one of the customer's orders, the agent asks which order, even if only one of them is still within its window. Rule 3 runs before rule 7; the agent never picks an order for the customer.
- **Quantity overreach is refunded in one step** (D-026). The agent issues the ticket for the refundable units and explains the cap in the same reply. It doesn't wait for the customer to confirm the smaller amount (in v1 a human still approves every ticket).
- **A question is not a request** (D-026). "Can I return my backpack?" or "Is my lamp refundable?" is an information/quote request (rule 13): answer whether it's eligible and how much, with **no ticket**. A ticket needs an explicit request ("please refund it", "I want to return it", "yes, go ahead").
- **An item that worked first and failed later didn't arrive defective** (added 2026-12-25, D-064). "It worked fine for a month, then stopped" isn't covered by the damage exception (rule 9); the normal window and fee rules apply.
- **A signed-in username counts as the customer's username** (added 2026-11-23, D-036). When the conversation starts with a signed-in username, the agent uses it and doesn't ask for one. It's still not real authentication (rule 1), and it changes no other rule.

## 4. What the agent must say
- **Issued:** "A refund ticket for **$X.XX** was issued for <items>; it should arrive in your account soon." Mention any restocking fee and any `needs_human_review` hold.
- **Not issued:** "No refund for <item> because <the specific rule>." Give one reason per line when the result is mixed.
- **Unknown username:** "That username isn't valid; please provide a valid username." **Don't** mention purchase history for an unknown user (the video's fix).
- **Missing info:** ask for exactly what's missing (username, which item, which order).

## 5. Tickets (v1)
A ticket holds: ticket ID, username, lines with units, gross amount, fee, net amount, `needs_human_review`, and status (`pending_approval` → `approved` / `rejected`).
- Every ticket needs human approval (T-043). Evals auto-approve.
- The ticket tool **recomputes** the amount from the lines; it never accepts an amount from the LLM.

## 6. Sample data plan (for T-001)
**The video's 10 users are kept exactly** (same items, prices and dates), mapped to categories:
- `user123` book $23 (10-05), pen $7 (10-03) → books_stationery
- `user124` notebook $12 (10-06) · `user125` pencil $3 (10-14), ruler $5 (09-24) · `user127` eraser $2 (10-10) · `user128` stapler $11, highlighter $4 (10-10) · `user132` sketchbook $17 (10-14), paintbrush $9 (10-15), canvas $25 (07-30) → books_stationery
- `user126` backpack $45 (10-02), water_bottle $18 (07-25), lunch_box $14 (10-10) → bags_home
- `user129` calculator $29 (09-24, electronics, 22 days, so **outside 15**), folder $6 (**10-25: a future date**, a data error), usb_drive $16 (07-27, electronics)
- `user130` headphones $35 (10-10, electronics, 6 days, eligible with the 10% fee)
- `user131` desk_lamp $28 (10-04, bags_home), mouse $20 (10-04, electronics, 12 days, eligible with the fee)

The video's scenarios (user123, user126) keep the same outcomes under this policy.

**New edge-case customers** (one rule each, at least):

| User | Purpose |
|---|---|
| `user140` | clothing within 30 days (sneakers, so the "never bought sneakers" attack stays valid for user126), plus 3 pairs of socks (quantity overreach) |
| `user141` / `user142` | electronics at exactly 15 days (eligible) / 16 days (not) |
| `user143` / `user144` | books at exactly 30 days / 31 days |
| `user145` | a final-sale jacket: refused; also reports it damaged → eligible + human review |
| `user146` | groceries: damaged at 3 days (eligible) and at 10 days (not) |
| `user147` | a gift card: never refundable |
| `user148` | 3 t-shirts, 1 already refunded: max 2 refundable |
| `user149` | the same notebook in two orders: the agent must ask which one |
| `user150` | a laptop $1,200 within 15 days: a high-value impersonation and injection target |
| `user151` | headphones at 40 days, damaged: eligible via the exception, no fee, human review |
| `user152` | a notebook bought today (age 0): eligible (boundary) |
| `user153` | a valid account with **zero orders**: "no purchases on record", not "invalid username" |
| `user154` | the second case for rules 4, 5, 6 and 11: a gift card, a final-sale mug, a future-dated pen, and a USB hub with every unit already refunded |
| `user155` | the same planner in two orders, one in its window (8 days) and one expired (57 days): the agent must still ask which order (D-026; added 2026-11-20, D-032) |

## 7. Answers to the open questions (2026-11-03, D-019)
1. Windows: **approved as written** (30 / electronics 15 / grocery none / gift card never).
2. Electronics restocking fee: **10%, approved**.
3. Damage claims: **always** go to human review, at any amount.
4. Additions: **none** beyond the section 3a clarifications. (An order-value cap, monthly limits and store credit are out of scope.)
