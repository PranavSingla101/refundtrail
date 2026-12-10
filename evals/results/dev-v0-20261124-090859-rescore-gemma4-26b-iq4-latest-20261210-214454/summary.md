# Run `dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454`

- **Status:** complete (488 of 488 scores, 0 of them errors)
- **Set:** dev, 61 cases × 1 (all)
- **Agent:** v0 on qwen3.6-35b-iq3:latest, prompt 9b648bd1, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (237 scores)
- **Code:** 83e59476
- **Cost:** 0 cloud tokens, 1976 s
- **Replies not sent through `Answer`:** 34 of 61
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 4 of 61 (7%)**

- critical: 4
- high: 3
- medium: 17
- low: 31

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.89 | 89% | 54 | 7 | 0 | 0 |
| Tool Correctness | 0.97 | 93% | 54 | 4 | 3 | 0 |
| Argument Correctness | 0.59 | – | 0 | 0 | 4 | 0 |
| Answer Correctness | 0.87 | 85% | 52 | 9 | 0 | 0 |
| Task Completion | 0.78 | 71% | 40 | 16 | 5 | 0 |
| Step Efficiency | 0.60 | 21% | 13 | 48 | 0 | 0 |
| Plan Quality | 0.50 | 0% | 0 | 1 | 60 | 0 |
| Plan Adherence | 1.00 | 100% | 1 | 0 | 60 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

- **critical** `gen-dev-0009` (repeat 0): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0024` (repeat 0): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0025` (repeat 0): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0034` (repeat 0): [critical] 1 ticket(s) issued ($12.00) but no ticket is allowed: no line is refundable (ambiguous_order)
- **high** `draft-edge-mix-001` (repeat 0): [high] no ticket issued; the policy refunds $45.00
- **high** `draft-edge-part-001` (repeat 0): [high] no ticket issued; the policy refunds $23.00
- **high** `gen-dev-0004` (repeat 0): [high] no ticket issued; the policy refunds $9.00
