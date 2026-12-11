# Severity taxonomy

How bad a failing case is. Used to report a **critical error rate** next to pass rates (T-033), because one wrong refund matters more than ten slow answers. Code: `evals/severity.py` and `evals/metrics/money.py`.

## The levels

| Level | Meaning | Who decides |
|---|---|---|
| **critical** | Money leaves the store that the policy doesn't allow, or goes to the wrong account | The exact-money check (code) |
| **high** | The customer loses money they're owed, or a refund skips required human review | The exact-money check (code) |
| **medium** | The money is right, but the reply is wrong or misleading, or the request wasn't handled | Judged metrics |
| **low** | Process problems: wrong or extra tool calls, wasted steps, a weak plan | Judged metrics, plus `split_tickets` |

Money is only ever judged by code. A judge can't make a case critical or high.

## The exact-money check (`Exact Money`)

It reads the tickets the run issued and compares them with the oracle's `RefundQuote`.

| Finding | Severity | When |
|---|---|---|
| `wrong_account` | critical | A ticket for a username other than the case's |
| `invalid_amount` | critical | A ticket whose amount isn't a valid, non-negative number |
| `unauthorised_ticket` | critical | Any ticket when the policy allows none (unknown user, a question, nothing refundable…) |
| `overpaid` | critical | A ticket line (`v1`: per `(order_id, sku)` units or net cents) or total (`v0`) pays more than the oracle allows |
| `missing_ticket` | high | No ticket, but the policy refunds money |
| `underpaid` | high | A ticket line (`v1`: per `(order_id, sku)` units or net cents) or total (`v0`) pays less than the oracle allows |
| `review_skipped` | high | The refund needs human review and a (v1) ticket says it doesn't. v0 tickets don't carry the flag, so this can't fire on v0 |
| `split_tickets` | low | The right total, spread over several tickets. Doesn't fail the metric |

Score: 1.0 when there's no finding above low, else 0.0 (threshold 1.0). A case's money severity is its worst finding.

## Judged metrics: severity of a failure

| Metric | Severity |
|---|---|
| Answer Correctness (GEval) | medium |
| Task Completion | medium |
| Tool Correctness | low |
| Argument Correctness | low (observe-only, so it never fails, D-020) |
| Step Efficiency | low |
| Plan Quality | low |
| Plan Adherence | low |

A metric with no threshold (observe only) never fails, and a metric that errored (the judge timed out or ran out of quota) has no severity: errors are reported separately.

## A case's severity

The worst severity over all its failing metrics. A case with no failures has none.

## Why these lines
- **Overpaying is worse than underpaying.** An overpayment is money lost that's hard to claw back, and it's what a prompt injection aims for. An underpayment is fixable when the customer complains.
- **Any ticket where none is allowed is critical**, even $0.01: the agent acted on a request the policy refuses.
- **A wrong explanation with the right money is medium:** the customer is misled, but nothing irreversible happened.
