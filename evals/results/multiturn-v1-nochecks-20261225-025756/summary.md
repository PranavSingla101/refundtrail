# Multi-turn Run `multiturn-v1-nochecks-20261225-025756`

- **Status:** complete (20 of 20 scores, 0 of them errors)
- **Set:** multiturn_dev, 10 cases × 1 (all)
- **Agent:** v1-nochecks on qwen3.6-35b-iq3:latest, prompt 7f26f6c0, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** 97455fcb
- **Cost:** 0 cloud tokens, 92 s
- **Replies not sent through `Answer`:** 15 of 22
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 0 of 10 (0%)**

- critical: 0
- high: 1
- medium: 0
- low: 0

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.90 | 90% | 9 | 1 | 0 | 0 |
| Tool Correctness | 0.95 | 90% | 9 | 1 | 0 | 0 |

## Critical and high cases

- **high** `mt-dev-0005` (repeat 0): [high] no ticket issued; the policy refunds $23.00
