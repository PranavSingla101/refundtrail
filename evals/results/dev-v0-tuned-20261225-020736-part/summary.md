# Run `dev-v0-tuned-20261225-020736-part`

- **Status:** complete (122 of 122 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v0-tuned on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 0cae8965, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** 2454070e
- **Cost:** 0 cloud tokens, 400 s
- **Replies not sent through `Answer`:** 21 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 3 of 61 (5%)**

- critical: 3
- high: 2
- medium: 0
- low: 1

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.92 | 92% | 56 | 5 | 0 | 0 |
| Tool Correctness | 0.97 | 95% | 55 | 3 | 3 | 0 |

## Critical and high cases

- **critical** `draft-edge-groc-001` (repeat 0): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: the customer only asked a question
- **critical** `gen-dev-0024` (repeat 0): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0043` (repeat 0): [critical] 1 ticket(s) issued ($7.00) but no ticket is allowed: no line is refundable (future_date)
- **high** `draft-edge-mix-001` (repeat 0): [high] no ticket issued; the policy refunds $45.00
- **high** `gen-dev-0027` (repeat 0): [high] no ticket issued; the policy refunds $23.00
