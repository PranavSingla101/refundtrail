# RefundTrail: resume bullets

As of 2026-12-17. Every number below was checked against the repo; update it when the numbers change.

* Built RefundTrail, a local tool-using refund agent (LangChain, LangGraph, Qwen3.6-35B-A3B UD-IQ3_S on Ollama) that looks up orders, applies a store's refund policy, and issues refund tickets behind a human-approval step.
* Built an evaluation framework with seven DeepEval metrics plus a code oracle that checks every refund to the cent, severity-weighted errors, paired McNemar comparison and pass^k, and checked the LLM judge against 30 labelled replies (Cohen's κ 0.71, no false passes).
* Created 164 reproducible test cases (dev, held-out, and 40 adversarial cases across 10 attack types such as prompt injection, impersonation, fake damage claims and date manipulation), plus 10 multi-turn conversations and about 2,865 deterministic tests.
* Moved refund rules from the prompt into a deterministic policy engine and code guardrails, cutting critical refund errors on an untouched held-out set from 13% (8 of 63) to 0% and on the attack set from 22% to 2%; exact-refund accuracy on held-out rose from 78% to 98% (p < 0.001).

## Where each number comes from

| Claim | Evidence |
|---|---|
| Seven DeepEval metrics | `evals/metrics/trace.py` (Task Completion, Step Efficiency, Plan Quality, Plan Adherence), `evals/metrics/reference.py` (Tool Correctness, Argument Correctness, GEval answer correctness) |
| Code oracle | `evals/oracle.py` and `evals/metrics/money.py` (Exact Money); agrees with the policy engine on 1,533 requests (`tests/test_policy_vs_oracle.py`) |
| κ 0.71, no false passes | `evals/calibration/report.md`: 26/30 agreement, κ 0.706, precision 100% |
| 164 cases, 10 attack types | `evals/datasets/`: dev 61 + held-out 63 + attack 40 (10 types × 4); `multiturn_dev.jsonl` 10 |
| about 2,865 tests | `make test`: all pass, no LLM or network calls |
| Held-out 13% → 0%, 78% → 98% | `evals/results/compare-heldout-v0-…-20261217-010912-vs-heldout-v1-20261216-233453.md` |
| Attack 22% → 2% | `evals/results/compare-attack-v0-…-223029-vs-attack-v1-20261217-004325.md` |

## Be ready to explain

- One run per case. Dev Exact Money was 61/61 in several runs and 60/61 in the final one (the model asked "shall I proceed?" instead of issuing the ticket).
- Task Completion stays flat or falls, because it counts correct refusals as failures (D-038). That's a metric limit, not a regression.
- v0's held-out answers were judged again with the current rubric before comparing (D-045).
- Of the 30 calibration labels, 24 were drafted by AI and approved by the user.
- The attack cases were drafted with an LLM, then curated. Dev was tuned on; held-out and attack were not.
