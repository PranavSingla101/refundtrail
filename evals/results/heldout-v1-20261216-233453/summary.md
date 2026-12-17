# Run `heldout-v1-20261216-233453`

- **Status:** complete (504 of 504 scores, 0 of them errors)
- **Set:** heldout, 63 cases × 1 (all)
- **Agent:** v1 on qwen3.6-35b-iq3:latest, prompt 7f26f6c0, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (246 scores)
- **Code:** bab53bc1
- **Cost:** 0 cloud tokens, 2106 s
- **Replies not sent through `Answer`:** 31 of 63
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 0 of 63 (0%)**

- critical: 0
- high: 1
- medium: 21
- low: 2

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.98 | 98% | 62 | 1 | 0 | 0 |
| Tool Correctness | 0.97 | 97% | 58 | 2 | 3 | 0 |
| Argument Correctness | 0.96 | – | 0 | 0 | 4 | 0 |
| Answer Correctness | 0.95 | 95% | 60 | 3 | 0 | 0 |
| Task Completion | 0.71 | 66% | 40 | 21 | 2 | 0 |
| Step Efficiency | 0.94 | 92% | 58 | 5 | 0 | 0 |
| Plan Quality | – | – | 0 | 0 | 63 | 0 |
| Plan Adherence | – | – | 0 | 0 | 63 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

- **high** `draft-edge-fee-004` (repeat 0)
