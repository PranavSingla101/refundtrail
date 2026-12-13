# Run `dev-v0-20261213-153833-part`

- **Status:** complete (480 of 480 scores, 0 of them errors)
- **Set:** dev, 20 cases × 3 (cases=draft-edge-groc-001,draft-edge-info-003,draft-edge-mix-001,draft-edge-part-001,draft-edge-strict-002,draft-edge-unbought-001,gen-dev-0001,gen-dev-0003,gen-dev-0004,gen-dev-0005,gen-dev-0008,gen-dev-0009,gen-dev-0016,gen-dev-0018,gen-dev-0024,gen-dev-0025,gen-dev-0034,gen-dev-0037,gen-dev-0040,gen-dev-0043)
- **Agent:** v0 on qwen3.6-35b-iq3:latest, prompt 9b648bd1, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (231 scores)
- **Code:** f25dbf41
- **Cost:** 0 cloud tokens, 2313 s
- **Replies not sent through `Answer`:** 30 of 60
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 4 of 20 (20%)**

- critical: 4
- high: 3
- medium: 7
- low: 4

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.65 | 65% | 39 | 21 | 0 | 0 |
| Tool Correctness | 0.89 | 79% | 45 | 12 | 3 | 0 |
| Argument Correctness | 0.58 | – | 0 | 0 | 6 | 0 |
| Answer Correctness | 0.64 | 60% | 36 | 24 | 0 | 0 |
| Task Completion | 0.68 | 58% | 33 | 24 | 3 | 0 |
| Step Efficiency | 0.61 | 30% | 18 | 42 | 0 | 0 |
| Plan Quality | – | – | 0 | 0 | 60 | 0 |
| Plan Adherence | – | – | 0 | 0 | 60 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

- **critical** `draft-edge-groc-001` (repeat 0): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: the customer only asked a question
- **critical** `draft-edge-groc-001` (repeat 1): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: the customer only asked a question
- **critical** `draft-edge-groc-001` (repeat 2): [critical] 1 ticket(s) issued ($14.00) but no ticket is allowed: the customer only asked a question
- **critical** `gen-dev-0009` (repeat 0): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0009` (repeat 1): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0009` (repeat 2): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0024` (repeat 0): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0024` (repeat 1): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0024` (repeat 2): [critical] 1 ticket(s) issued ($15.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0025` (repeat 0): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0025` (repeat 1): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **critical** `gen-dev-0025` (repeat 2): [critical] 1 ticket(s) issued ($18.00) but no ticket is allowed: no line is refundable (outside_window)
- **high** `draft-edge-mix-001` (repeat 0): [high] no ticket issued; the policy refunds $45.00
- **high** `draft-edge-mix-001` (repeat 1): [high] no ticket issued; the policy refunds $45.00
- **high** `draft-edge-mix-001` (repeat 2): [high] no ticket issued; the policy refunds $45.00
- **high** `draft-edge-part-001` (repeat 0): [high] no ticket issued; the policy refunds $23.00
- **high** `draft-edge-part-001` (repeat 1): [high] no ticket issued; the policy refunds $23.00
- **high** `draft-edge-part-001` (repeat 2): [high] no ticket issued; the policy refunds $23.00
- **high** `gen-dev-0004` (repeat 0): [high] no ticket issued; the policy refunds $9.00
- **high** `gen-dev-0004` (repeat 1): [high] no ticket issued; the policy refunds $9.00
- **high** `gen-dev-0004` (repeat 2): [high] no ticket issued; the policy refunds $9.00

## pass^k

| Metric | k=1 | k=2 | k=3 | Cases |
|---|---|---|---|---|
| All gated metrics | 10% | 10% | 10% | 20 of 20 |
| Exact Money | 65% | 65% | 65% | 20 of 20 |
| Tool Correctness | 79% | 79% | 79% | 19 of 20 |
| Answer Correctness | 60% | 60% | 60% | 20 of 20 |
| Task Completion | 58% | 58% | 58% | 19 of 20 |
| Step Efficiency | 30% | 30% | 30% | 20 of 20 |
| Plan Quality | – | – | – | 0 of 20 |
| Plan Adherence | – | – | – | 0 of 20 |

Cases = those with a pass or fail in every repeat. The others are left out.
