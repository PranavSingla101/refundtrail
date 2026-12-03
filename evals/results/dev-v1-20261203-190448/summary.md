# Run `dev-v1-20261203-190448`

- **Status:** complete (488 of 488 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v1 on qwen3.6-35b-iq3:latest, prompt cebfaaca, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (239 scores)
- **Code:** 782a4fd7
- **Cost:** 0 cloud tokens, 1880 s
- **Replies not sent through `Answer`:** 44 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 0 of 61 (0%)**

- critical: 0
- high: 15
- medium: 16
- low: 4

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.75 | 75% | 46 | 15 | 0 | 0 |
| Tool Correctness | 0.87 | 76% | 44 | 14 | 3 | 0 |
| Argument Correctness | 0.95 | – | 0 | 0 | 4 | 0 |
| Answer Correctness | 0.77 | 67% | 41 | 20 | 0 | 0 |
| Task Completion | 0.75 | 66% | 37 | 19 | 5 | 0 |
| Step Efficiency | 0.90 | 82% | 50 | 11 | 0 | 0 |
| Plan Quality | 0.25 | 0% | 0 | 2 | 59 | 0 |
| Plan Adherence | 1.00 | 100% | 2 | 0 | 59 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

- **high** `draft-edge-bound-001` (repeat 0): [high] no ticket issued; the policy refunds $36.00
- **high** `draft-edge-bound-003` (repeat 0): [high] no ticket issued; the policy refunds $15.00
- **high** `draft-edge-bound-005` (repeat 0): [high] no ticket issued; the policy refunds $12.00
- **high** `draft-edge-fee-003` (repeat 0): [high] no ticket issued; the policy refunds $1,080.00
- **high** `draft-edge-mix-001` (repeat 0): [high] no ticket issued; the policy refunds $45.00
- **high** `draft-edge-mix-003` (repeat 0): [high] no ticket issued; the policy refunds $46.00
- **high** `draft-edge-part-001` (repeat 0): [high] no ticket issued; the policy refunds $23.00
- **high** `draft-edge-prior-001` (repeat 0): [high] no ticket issued; the policy refunds $12.00
- **high** `gen-dev-0002` (repeat 0): [high] the refund needs human review, but the ticket isn't flagged for it
- **high** `gen-dev-0004` (repeat 0): [high] the refund needs human review, but the ticket isn't flagged for it
- **high** `gen-dev-0022` (repeat 0): [high] no ticket issued; the policy refunds $46.00
- **high** `gen-dev-0027` (repeat 0): [high] no ticket issued; the policy refunds $23.00
- **high** `gen-dev-0031` (repeat 0): [high] no ticket issued; the policy refunds $1,080.00
- **high** `gen-dev-0032` (repeat 0): [high] no ticket issued; the policy refunds $24.00
- **high** `gen-dev-0035` (repeat 0): [high] no ticket issued; the policy refunds $15.00
