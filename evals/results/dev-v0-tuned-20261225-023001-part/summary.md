# Run `dev-v0-tuned-20261225-023001-part`

- **Status:** complete (122 of 122 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v0-tuned on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 866075e4, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** e5a61eb6
- **Cost:** 0 cloud tokens, 475 s
- **Replies not sent through `Answer`:** 12 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 1 of 61 (2%)**

- critical: 1
- high: 1
- medium: 0
- low: 0

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.97 | 97% | 59 | 2 | 0 | 0 |
| Tool Correctness | 1.00 | 98% | 57 | 1 | 3 | 0 |

## Critical and high cases

- **critical** `gen-dev-0041` (repeat 0): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: no line is refundable (not_returnable_category)
- **high** `gen-dev-0032` (repeat 0): [high] tickets total $12.00; the policy refunds $24.00
