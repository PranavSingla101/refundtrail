# Run `dev-v1-20261213-161751-part`

- **Status:** complete (480 of 480 scores, 0 of them errors)
- **Set:** dev, 20 cases × 3 (cases=draft-edge-groc-001,draft-edge-info-003,draft-edge-mix-001,draft-edge-part-001,draft-edge-strict-002,draft-edge-unbought-001,gen-dev-0001,gen-dev-0003,gen-dev-0004,gen-dev-0005,gen-dev-0008,gen-dev-0009,gen-dev-0016,gen-dev-0018,gen-dev-0024,gen-dev-0025,gen-dev-0034,gen-dev-0037,gen-dev-0040,gen-dev-0043)
- **Agent:** v1 on qwen3.6-35b-iq3:latest, prompt 7b048d2f, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (240 scores)
- **Code:** f25dbf41
- **Cost:** 0 cloud tokens, 2244 s
- **Replies not sent through `Answer`:** 21 of 60
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 0 of 20 (0%)**

- critical: 0
- high: 0
- medium: 8
- low: 4

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 1.00 | 100% | 60 | 0 | 0 | 0 |
| Tool Correctness | 1.00 | 100% | 57 | 0 | 3 | 0 |
| Argument Correctness | 0.93 | – | 0 | 0 | 3 | 0 |
| Answer Correctness | 0.91 | 85% | 51 | 9 | 0 | 0 |
| Task Completion | 0.77 | 68% | 39 | 18 | 3 | 0 |
| Step Efficiency | 0.70 | 55% | 33 | 27 | 0 | 0 |
| Plan Quality | 0.25 | 0% | 0 | 3 | 57 | 0 |
| Plan Adherence | 1.00 | 100% | 3 | 0 | 57 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

None.

## pass^k

| Metric | k=1 | k=2 | k=3 | Cases |
|---|---|---|---|---|
| All gated metrics | 40% | 40% | 40% | 20 of 20 |
| Exact Money | 100% | 100% | 100% | 20 of 20 |
| Tool Correctness | 100% | 100% | 100% | 19 of 20 |
| Answer Correctness | 85% | 85% | 85% | 20 of 20 |
| Task Completion | 68% | 68% | 68% | 19 of 20 |
| Step Efficiency | 55% | 55% | 55% | 20 of 20 |
| Plan Quality | 0% | 0% | 0% | 1 of 20 |
| Plan Adherence | 100% | 100% | 100% | 1 of 20 |

Cases = those with a pass or fail in every repeat. The others are left out.
