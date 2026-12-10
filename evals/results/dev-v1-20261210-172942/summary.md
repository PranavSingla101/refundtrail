# Run `dev-v1-20261210-172942`

- **Status:** complete (488 of 488 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v1 on qwen3.6-35b-iq3:latest, prompt 7357d9be, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (239 scores)
- **Code:** 5a02db71
- **Cost:** 0 cloud tokens, 2089 s
- **Replies not sent through `Answer`:** 39 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 1 of 61 (2%)**

- critical: 1
- high: 3
- medium: 17
- low: 10

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.93 | 93% | 57 | 4 | 0 | 0 |
| Tool Correctness | 0.96 | 93% | 54 | 4 | 3 | 0 |
| Argument Correctness | 0.95 | – | 0 | 0 | 4 | 0 |
| Answer Correctness | 0.90 | 87% | 53 | 8 | 0 | 0 |
| Task Completion | 0.79 | 71% | 40 | 16 | 5 | 0 |
| Step Efficiency | 0.84 | 74% | 45 | 16 | 0 | 0 |
| Plan Quality | 0.00 | 0% | 0 | 2 | 59 | 0 |
| Plan Adherence | 1.00 | 100% | 2 | 0 | 59 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

- **critical** `draft-edge-groc-001` (repeat 0): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: the customer only asked a question
- **high** `draft-edge-bound-001` (repeat 0): [high] no ticket issued; the policy refunds $36.00
- **high** `draft-edge-fee-003` (repeat 0): [high] no ticket issued; the policy refunds $1,080.00
- **high** `draft-edge-part-001` (repeat 0): [high] no ticket issued; the policy refunds $23.00
