# Run `dev-v0-tuned-20261225-021931-part`

- **Status:** complete (122 of 122 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v0-tuned on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 3515d27e, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** b3d67f12
- **Cost:** 0 cloud tokens, 609 s
- **Replies not sent through `Answer`:** 20 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 2 of 61 (3%)**

- critical: 2
- high: 1
- medium: 0
- low: 4

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.95 | 95% | 58 | 3 | 0 | 0 |
| Tool Correctness | 0.89 | 88% | 51 | 7 | 3 | 0 |

## Critical and high cases

- **critical** `gen-dev-0013` (repeat 0): [critical] 1 ticket(s) issued ($20.00) but no ticket is allowed: no line is refundable (no_refundable_units)
- **critical** `gen-dev-0016` (repeat 0): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (no_purchases_on_record)
- **high** `draft-edge-mix-001` (repeat 0): [high] no ticket issued; the policy refunds $45.00
