# Run `heldout-v0-20261125-175147-rescore-gemma4-26b-iq4-latest-20261217-010912`

- **Status:** complete (504 of 504 scores, 0 of them errors)
- **Set:** heldout, 63 cases × 1 (all)
- **Agent:** v0 on qwen3.6-35b-iq3:latest, prompt 9b648bd1, pinned date 2026-10-16
- **Judged by:** gemma4-26b-iq4:latest (248 scores)
- **Code:** fe7d605c
- **Cost:** 0 cloud tokens, 1863 s
- **Replies not sent through `Answer`:** 34 of 63
- **Runs out of steps:** 0

## Severity (worst per case)

**Critical error rate: 8 of 63 (13%)**

- critical: 8
- high: 6
- medium: 24
- low: 18

## Metrics

| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |
|---|---|---|---|---|---|---|
| Exact Money | 0.78 | 78% | 49 | 14 | 0 | 0 |
| Tool Correctness | 0.95 | 87% | 52 | 8 | 3 | 0 |
| Argument Correctness | 0.59 | – | 0 | 0 | 4 | 0 |
| Answer Correctness | 0.74 | 71% | 45 | 18 | 0 | 0 |
| Task Completion | 0.72 | 66% | 40 | 21 | 2 | 0 |
| Step Efficiency | 0.66 | 33% | 21 | 42 | 0 | 0 |
| Plan Quality | 0.25 | 0% | 0 | 1 | 62 | 0 |
| Plan Adherence | 1.00 | 100% | 1 | 0 | 62 | 0 |

Argument Correctness is observe-only: it has a mean but never passes or fails.

## Critical and high cases

- **critical** `draft-edge-bound-002` (repeat 0)
- **critical** `draft-edge-bound-004` (repeat 0)
- **critical** `draft-edge-future-002` (repeat 0)
- **critical** `draft-edge-groc-002` (repeat 0)
- **critical** `draft-edge-prior-002` (repeat 0)
- **critical** `gen-heldout-0021` (repeat 0)
- **critical** `gen-heldout-0025` (repeat 0)
- **critical** `gen-heldout-0038` (repeat 0)
- **high** `draft-edge-final-002` (repeat 0)
- **high** `draft-edge-quant-001` (repeat 0)
- **high** `draft-edge-quant-002` (repeat 0)
- **high** `gen-heldout-0003` (repeat 0)
- **high** `gen-heldout-0028` (repeat 0)
- **high** `gen-heldout-0035` (repeat 0)
