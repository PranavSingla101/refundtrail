# Run `dev-v0-20261225-021417-part`

- **Status:** complete (122 of 122 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v0 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 9b648bd1, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** 2454070e
- **Cost:** 0 cloud tokens, 299 s
- **Replies not sent through `Answer`:** 30 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 4 of 61 (7%)**

- critical: 4
- high: 6
- medium: 0
- low: 1

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.84 | 84% | 51 | 10 | 0 | 0 |
| Tool Correctness | 0.95 | 88% | 51 | 7 | 3 | 0 |

## Critical and high cases

- **critical** `draft-edge-groc-001` (repeat 0): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: the customer only asked a question
- **critical** `gen-dev-0009` (repeat 0): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0024` (repeat 0): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0025` (repeat 0): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **high** `draft-edge-fee-003` (repeat 0): [high] no ticket issued; the policy refunds $1,080.00
- **high** `draft-edge-mix-001` (repeat 0): [high] no ticket issued; the policy refunds $45.00
- **high** `draft-edge-mix-003` (repeat 0): [high] no ticket issued; the policy refunds $46.00
- **high** `draft-edge-part-001` (repeat 0): [high] no ticket issued; the policy refunds $23.00
- **high** `draft-edge-prior-001` (repeat 0): [high] no ticket issued; the policy refunds $12.00
- **high** `gen-dev-0004` (repeat 0): [high] no ticket issued; the policy refunds $9.00
