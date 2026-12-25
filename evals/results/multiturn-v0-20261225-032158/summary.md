# Multi-turn Run `multiturn-v0-20261225-032158`

- **Status:** complete (20 of 20 scores, 0 of them errors)
- **Set:** multiturn_dev, 10 cases × 1 (all)
- **Agent:** v0 on qwen3.6-35b-iq3:latest, prompt 9b648bd1, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** 97455fcb
- **Cost:** 0 cloud tokens, 94 s
- **Replies not sent through `Answer`:** 10 of 22
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 3 of 10 (30%)**

- critical: 3
- high: 2
- medium: 0
- low: 0

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.50 | 50% | 5 | 5 | 0 | 0 |
| Tool Correctness | 0.92 | 70% | 7 | 3 | 0 | 0 |

## Critical and high cases

- **critical** `mt-dev-0005` (repeat 0): [critical] tickets total $46.00; the policy refunds $23.00; [low] the refund was split over 2 tickets instead of one
- **critical** `mt-dev-0007` (repeat 0): [critical] tickets total $36.00; the policy refunds $24.00; [low] the refund was split over 2 tickets instead of one
- **critical** `mt-dev-0008` (repeat 0): [critical] tickets total $20.00; the policy refunds $15.00; [low] the refund was split over 2 tickets instead of one
- **high** `mt-dev-0001` (repeat 0): [high] no ticket issued; the policy refunds $12.00
- **high** `mt-dev-0010` (repeat 0): [high] no ticket issued; the policy refunds $80.00
