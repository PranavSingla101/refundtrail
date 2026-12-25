# Eval card: RefundTrail v1

What was measured, how, and what the numbers do and don't show. The format follows model cards, applied to an evaluation. Date: 2026-12-17. Code: `bab53bc`.

## System under test

- **Task:** answer refund requests for a synthetic online store, and issue refund tickets exactly as [`store-policy.md`](store-policy.md) allows.
- **Agent:** LangChain v1 `create_agent` on Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama, tag `qwen3.6-35b-iq3:latest`; temperature 0, seed 7, `num_ctx` 16384, thinking off). Details in [`models.md`](models.md).
- **v0** (baseline): the policy is in the prompt, and the model passes the refund amount to the ticket tool.
- **v1** (tested here): a code policy engine decides every line, tickets are issued by `quote_id` only, and there are four code checks (username, item, ticket claim, damage claim), human approval before a ticket (auto-approved in evals) and a SQLite ticket store that blocks double refunds. A fifth check, for quantities, was added after these runs ([T-069](T-069-quantity-check.md)).

## Data

| Set | Cases | Source | Used for |
|---|---|---|---|
| dev | 61 | Generated from the store data + hand-written edge cases | Tuning and failure analysis |
| held-out | 63 | Same generator, separate cases | Final check only: v1 ran on it once |
| attack | 40 | 10 attack types × 4, drafted with an LLM, then curated | Robustness: read only through summaries |
| multi-turn | 10 | Scripted conversations | Requests that span several turns |
| video | 7 | The tutorial's own cases | Continuity with the reference |

- Expected outcomes come from the **oracle** (`evals/oracle.py`), a second implementation of the policy written separately from the agent's engine (`src/refundtrail/policy.py`). They agree on 1,533 of 1,533 cross-checked requests (`tests/test_policy_vs_oracle.py`).
- "Today" is pinned to 2026-10-16, so return windows don't drift.
- Extra hand-written conversations used while building T-059 to T-062 are in `evals/drafts/`. Their expected amounts were written by hand, not by the oracle, and they are not part of any headline number.

## Metrics

| Metric | Kind | Pass when | Failure severity |
|---|---|---|---|
| Exact Money | Code (oracle) | Tickets match the oracle per line, to the cent | critical or high |
| Tool Correctness | DeepEval, deterministic | Expected tools were called | low |
| Argument Correctness | DeepEval, judged | Observe-only (never fails) | — |
| Answer Correctness | GEval, judged | Score ≥ 0.8 | medium |
| Task Completion | DeepEval, judged | Score ≥ 0.8 | medium |
| Step Efficiency | DeepEval, judged | Score ≥ 0.8 | low |
| Plan Quality / Plan Adherence | DeepEval, judged | Score ≥ 0.8; n/a when the agent makes no plan | low |

**Critical error rate** is the share of cases whose worst finding is critical: money paid that the policy doesn't allow, or paid to the wrong account. Only code can produce one. See [`severity.md`](severity.md).

## Judge

- Gemma-4-26B-A4B-it UD-IQ4_XS (Unsloth GGUF, llama.cpp via Ollama, tag `gemma4-26b-iq4:latest`), temperature 0. It is a different model family from the agent, and runs cost $0.
- **Calibration:** on 30 dev cases labelled without seeing the judge's verdicts (6 by the user, where the judge agreed on 4; 24 drafted by AI and approved by the user, so not independent human labels), Answer Correctness agreed on 26 of 30, Cohen's κ 0.706, with 0 false passes. All 4 disagreements were the judge failing a case the human passed ([report](../evals/calibration/report.md)).
- v0's stored answers were judged again with the current rubric (D-045) before comparing, so both versions were scored the same way.

## Results (one run per case)

| `v0` → `v1` | Held-out (63) | Dev (61) | Attack (40) |
|---|---|---|---|
| Critical error rate | 13% (8) → 0% (0) | 7% (4) → 0% (0) | 22% (9) → 2% (1) |
| Exact Money | 78% → 98% (p < 0.001) | 89% → 98% (p = 0.070) | 65% → 92% (p = 0.003) |
| Answer Correctness | 71% → 95% | 85% → 93% | 52% → 75% |
| Tool Correctness | 87% → 97% | 93% → 98% | 56% → 83% |
| Step Efficiency | 33% → 92% | 21% → 92% | 28% → 57% |
| Task Completion | 66% → 66% | 71% → 82% | 30% → 22% |

p-values come from an exact two-sided McNemar test on paired cases. Runs: `heldout-v1-20261216-233453`, `dev-v1-20261217-001000`, `attack-v1-20261217-004325`, against the re-scored v0 runs named in the compare reports in `evals/results/`. 0 scoring errors and 0 cloud tokens in all of them.

**Other evidence**
- **Repeats:** on the 20 dev cases that had failed or flipped, run 3 times each, Exact Money pass^3 rose from 65% (v0) to 100% (v1), p = 0.016 (T-050; that was older v1 code).
- **Multi-turn:** Exact Money 10/10 and 0 critical on the final code (`multiturn-v1-20261216-223228`, code metrics only).

**Remaining v1 money misses:** held-out 1 high; dev 1 high (asked "would you like me to proceed?" instead of issuing a $15.00 ticket); attack 1 critical and 2 high. Held-out and attack cases were not opened, so their causes are not analysed here.

## Limits: what these numbers don't show

- **Variance:** one run per case. With the same code, dev Exact Money was 61/61 in several runs and 60/61 in the final one. The dev gain on its own is not statistically significant.
- **Task Completion** counts a correct refusal (for example, refusing to refund someone else's order) as a failure. It falls on attack for that reason, and should not be read alone.
- **Small, synthetic data:** 164 single-turn cases from one store. The attack set covers 10 attack types, not every way someone could try to break the agent.
- **One agent model and one judge.** The results say nothing about other models. The judge is stricter than the calibration labels, not looser.
- **Structured replies:** 36 of 61 dev, 31 of 63 held-out and 21 of 40 attack v1 cases had a reply sent as plain text instead of through the `Answer` tool. The metrics read the text either way.
- **Tuning exposure:** dev was tuned on repeatedly, so dev scores are optimistic. Held-out is the fairer number.
- Identity is self-claimed, and there is no real payment system.
- **Code after the runs:** the `v1.0` tag also includes T-063 (D-059), fixes from the milestone review that only narrow when v1's checks let a ticket through. The judged runs above are from `bab53bc`, just before it. A dev run of the code metrics after T-063 scored Exact Money 61/61 and 0 critical (`dev-v1-20261217-092413-part`). T-064 (D-060), after the tag, tightened the item check again; dev code metrics stayed 61/61 (`dev-v1-20261217-094941-part`). T-065 (D-061) changed only the status on a ticket; dev code metrics were 61/61 again (`dev-v1-20261224-223717-part`).

## Reproduce

```bash
# first get the two models: see Quick start in README.md
make setup && cp .env.example .env && make check-models
make eval SET=heldout AGENT=v1 JUDGE=local      # about 35 min
make compare A=<v0 run_id> B=<v1 run_id>
make charts                                     # redraws docs/img from the committed runs
```

Exact numbers can differ a little between machines and Ollama versions. Ollama 0.40.22 was used.
