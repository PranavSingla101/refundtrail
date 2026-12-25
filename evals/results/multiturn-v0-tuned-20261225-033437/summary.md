# Multi-turn Run `multiturn-v0-tuned-20261225-033437`

- **Status:** complete (20 of 20 scores, 0 of them errors)
- **Set:** multiturn_dev, 10 cases × 1 (all)
- **Agent:** v0-tuned on qwen3.6-35b-iq3:latest, prompt 866075e4, pinned date 2026-10-16
- **Judged by:** code metrics only
- **Code:** 97455fcb
- **Cost:** 0 cloud tokens, 184 s
- **Replies not sent through `Answer`:** 5 of 22
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 1 of 10 (10%)**

- critical: 1
- high: 0
- medium: 0
- low: 1

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.90 | 90% | 9 | 1 | 0 | 0 |
| Tool Correctness | 0.98 | 90% | 9 | 1 | 0 | 0 |

## Critical and high cases

- **critical** `mt-dev-0008` (repeat 0): [critical] tickets total $30.00; the policy refunds $15.00; [low] the refund was split over 2 tickets instead of one
