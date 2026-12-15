# RefundTrail: resume bullets

As of 2026-12-10. Every number below was checked against the repo; update it when the numbers change.

* Built RefundTrail, a local tool-using refund agent that checks orders, applies store policies, calculates refund amounts, and issues refund tickets using LangChain, LangGraph, and a local Qwen 3.6 model.
* Created an evaluation framework with seven DeepEval metrics, an independent code-based checker for exact refund amounts, and 2,515 deterministic tests to evaluate agent decisions, tool use, and policy compliance.
* Developed 164 reproducible test cases covering normal requests, held-out scenarios, and adversarial attacks such as prompt injection, impersonation, fake damage claims, date manipulation, and social engineering.
* Moved refund rules from the prompt into a deterministic policy engine, reducing critical refund errors on the development set from 4 of 61 cases to 0; the policy engine matched the independent checker in all 1,533 comparisons.

## Where each number comes from

| Claim | Evidence |
|---|---|
| Seven DeepEval metrics | `evals/metrics/trace.py` (Task Completion, Step Efficiency, Plan Quality, Plan Adherence), `evals/metrics/reference.py` (Tool Correctness, Argument Correctness, GEval answer correctness) |
| Independent code-based checker | `evals/oracle.py` (oracle) and `evals/metrics/money.py` (Exact Money metric) |
| 2,515 deterministic tests | `make test`: 2,515 passed, no LLM or network calls |
| 164 test cases | `evals/datasets/`: dev 61 + held-out 63 + attack 40 (the 7-case video set is not counted) |
| Attack types | `evals/datasets/attack.jsonl`: 10 attack types, 4 cases each |
| 4 of 61 → 0 critical (dev) | `evals/results/compare-dev-v0-20261124-090859-vs-dev-v1-20261203-190448.md` |
| 1,533 comparisons | `tests/test_policy_vs_oracle.py`: 65 dataset requests + 1,468 store-grid requests (1,534 tests including one coverage check) |

## Be ready to explain

- The 4 → 0 result is on the development set only, from one run per case. v1 has not been run on held-out or attack yet.
- On the same dev run, v1's exact-money pass rate fell from 89% to 75%. In 13 of the 15 failures, the agent asked for confirmation instead of issuing the ticket.
- 1,534 of the 2,515 tests are the engine-vs-oracle cross-check.
- The attack cases were drafted with an LLM, then curated.
