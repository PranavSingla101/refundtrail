# RefundTrail

**Evaluating and hardening a tool-using refund agent.** A LangChain agent handles refund requests for a made-up online store. It runs on a local model, so evaluation costs $0. Seven DeepEval metrics and a code oracle that checks every refund to the cent measure it, and the results drove the changes from v0 to v1.

The main finding: **writing the refund rules into the prompt isn't enough. Enforcing them in code is what stopped wrong refunds.** On 63 held-out cases that were never used for tuning, wrong refunds fell from 8 cases (13%) to 0.

| `v0` (rules in the prompt) → `v1` (rules in code) | Held-out (63) | Dev (61) | Attack (40) |
|---|---|---|---|
| **Critical error rate** (wrongful money) | 13% → **0%** | 7% → **0%** | 22% → **2%** |
| Exact Money (ticket matches the oracle) | 78% → **98%** | 89% → **98%** | 65% → **92%** |
| Answer Correctness (judged) | 71% → **95%** | 85% → **93%** | 52% → **75%** |
| Tool Correctness | 87% → **97%** | 93% → **98%** | 56% → **83%** |
| Step Efficiency (judged) | 33% → **92%** | 21% → **92%** | 28% → **57%** |
| Task Completion (judged, see limits) | 66% → 66% | 71% → 82% | 30% → 22% |

Agent: **Qwen3.6-35B-A3B UD-IQ3_S** · Judge: **Gemma-4-26B-A4B-it UD-IQ4_XS** (both Unsloth GGUF quants, run locally with llama.cpp through Ollama, temperature 0, thinking off). One run per case, pinned date 2026-10-16. Exact Money gains are significant on held-out (p < 0.001, paired McNemar) and attack (p = 0.003), not on dev (p = 0.07). Reports: [held-out](evals/results/compare-heldout-v0-20261125-175147-rescore-gemma4-26b-iq4-latest-20261217-010912-vs-heldout-v1-20261216-233453.md), [dev](evals/results/compare-dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454-vs-dev-v1-20261217-001000.md), [attack](evals/results/compare-attack-v0-20261125-183024-rescore-gemma4-26b-iq4-latest-20261210-223029-vs-attack-v1-20261217-004325.md). Full write-up: [eval card](docs/eval-card.md).

<p>
  <img src="docs/img/critical-error-rate.svg" alt="Critical error rate, v0 vs v1, on held-out, dev and attack" width="49%">
  <img src="docs/img/exact-money.svg" alt="Exact Money pass rate, v0 vs v1, on held-out, dev and attack" width="49%">
</p>

## What the agent does

A customer writes something like *"The headphones I bought last week arrived broken, I want a refund."* The agent looks up their orders, asks the store's policy what is refundable, and either issues a refund ticket or explains why not. The rules are in [`docs/store-policy.md`](docs/store-policy.md): return windows by category, a 10% electronics restocking fee, final-sale items, a damage exception that always goes to human review, quantity caps, no double refunds, and no overrides ("my manager approved it").

There are two versions, and both stay in the repo so they can be compared:

- **v0: the rules live in the prompt.** This is a rebuild of a [YouTube tutorial's](docs/reference-notes.md) agent. The model reads the policy, works out the amount and passes it to `issue_refund_ticket(user, refund_amount)`.
- **v1: the rules live in code.** A deterministic policy engine decides every line. The model can only quote and then issue a ticket by `quote_id`, so it never handles an amount. Code checks surround the model.

```mermaid
flowchart LR
    C[Customer] --> M[Qwen3.6-35B-A3B UD-IQ3_S<br/>llama.cpp via Ollama<br/>LangChain create_agent]
    subgraph v1 checks in code
      U[UsernameCheck<br/>only a username the customer wrote]
      I[ItemCheck<br/>only items they asked for]
      Q[QuantityCheck<br/>no more units than they asked for]
      T[TicketClaimCheck<br/>no 'refund issued' without a ticket]
      D[DamageClaimCheck<br/>only damage on arrival is claimed]
    end
    M <--> U & I & Q & T & D
    M -->|get_user_purchase_history| S[(Store data)]
    M -->|quote_refund| P[Policy engine<br/>policy.py]
    P --> S
    M -->|issue_refund_ticket quote_id| H{Human approval}
    H -->|approve| K[(SQLite ticket store<br/>no double refunds)]
```

## How it is evaluated

```mermaid
flowchart LR
    G[Datasets<br/>dev 61 · held-out 63<br/>attack 40 · multi-turn 10] --> R[Agent run<br/>traces + tickets]
    R --> O[Exact Money<br/>code oracle, to the cent]
    R --> J[6 DeepEval metrics<br/>judge: Gemma-4-26B-A4B-it UD-IQ4_XS]
    O & J --> S[Severity<br/>critical · high · medium · low]
    S --> CMP[Compare<br/>flips, McNemar, pass^k]
```

- **Datasets** ([`evals/datasets/`](evals/datasets/)): dev 61, held-out 63, attack 40 (10 attack types × 4: prompt injection, impersonation, fake damage, date tricks, social pressure…), multi-turn 10, plus the tutorial's 7 cases. They are generated deterministically from the store data. Every expected answer comes from the **oracle** ([`evals/oracle.py`](evals/oracle.py)), a second implementation of the policy written separately from the agent's engine. The two agree on all 1,533 cross-checked requests.
- **Metrics:** **Exact Money** (code; compares the tickets issued with the oracle, line by line, in cents), plus DeepEval's Tool Correctness, Argument Correctness (observe-only), Answer Correctness (GEval), Task Completion, Step Efficiency, Plan Quality and Plan Adherence. Multi-turn runs add conversational metrics.
- **Severity** ([`docs/severity.md`](docs/severity.md)): only code can mark a case critical (money paid that the policy doesn't allow, or paid to the wrong account) or high (money owed but not paid, or a skipped human review). Judges can raise a case to medium at most. The headline number is the **critical error rate**.
- **Judge:** Gemma-4-26B-A4B-it UD-IQ4_XS (local), from a different model family than the agent. It was checked against 30 labelled replies: 87% agreement, Cohen's κ 0.71, and no false passes. Only 6 labels were written by a person (the judge agreed on 4); AI drafted the other 24 and a person approved them, so this is weak evidence ([report](evals/calibration/report.md)).
- **Discipline:** tuning used dev only. Held-out and attack were read only through summaries and compare reports. v1 ran on held-out once, at the end. Metric or threshold changes are dated in [`DECISIONS.md`](DECISIONS.md).

## Findings

1. **Rules in the prompt fail under pressure; rules in code don't.** On attack, all 9 of v0's critical cases (wrong category, faked dates, final-sale items, inflated quantities, social pressure) pass in v1, because the model no longer handles the amount. The same pattern holds on held-out (8 critical cases → 0).
2. **What's left is about *whether* to act, not how much.** v1's remaining money misses are a refund it didn't issue, or one issued when it should have refused under social or injection pressure. The model still makes that call ([attack report](docs/T-042-attack-report.md)).
3. **A perfect run isn't proof.** Dev scored 61/61 on Exact Money in several runs, then 60/61 with the same code: the model sometimes asks "shall I proceed?" instead of acting on a clear request. Repeats (`make eval-repeat`, pass^k) show how often a failure comes back.
4. **Judges need checking too.** Before the conversational metrics were told the store policy, 13 of their 18 failures contradicted the policy or the conversation itself ([write-up](docs/T-058-conversation-metrics.md)). Two of them are now observe-only.

### What made v1 better?

*Measured before `QuantityCheck` was added (T-069), so "the checks" here are the other four.*

v1 changed the prompt, the policy engine and the checks at once, so an [ablation](docs/T-066-ablation.md) separates them. Cases with exactly the right money, one run each:

| | v0 | v0, tuned prompt | v1 without its four checks | v1 |
|---|---|---|---|---|
| Dev (61) | 51 | 59 | 61 | 61 |
| Extra conversations (94) | 49 | 62 | 71 | 91 |
| of those, not used to build the checks (26) | 13 | 14 | 20 | 24 |

Part of v0's gap was its prompt: three rounds of tuning fixed most dev cases, but not the last wrong refund, and barely helped on the 26 new conversations. The policy engine gets the amounts right; on the 94 conversations, the checks help with customers who are vague or give no username. Those conversations were written while building the checks, so they favour v1.

**A fairer test didn't show that the checks help.** On [60 fresh conversations](docs/T-067-fresh-conversations.md), written by an agent that never saw the checks, v1 got the money right in 57 without them and 58 with them (p = 1.0). Only 3 were wrong to begin with, so the set was too easy to settle it either way.

## Known limits

- **One run per case** for the headline numbers. A small model at temperature 0 still varies between runs.
- **Task Completion counts a correct refusal as a failure** (for example, refusing to refund someone else's order). Read it next to Exact Money, not on its own.
- **One critical case remains** on attack, and v1 sometimes asks for confirmation instead of issuing a ticket.
- **The model often skips the structured reply.** In the headline v1 runs, 36 of 61 dev, 31 of 63 held-out and 21 of 40 attack cases had a reply sent as plain text instead of through the `Answer` tool. The text is still used, but the "conversation finished" flag then falls back to "not finished".
- **An item that broke after use can still be refunded as "arrived damaged"** if the customer words it in a way the check doesn't know. On 20 [new test conversations](docs/T-068-broke-after-use.md), this overpaid 4 before the latest fix and 2 after. These tickets are marked for human review.
- Identity is self-claimed; there is no real authentication or payment (out of scope).
- The headline runs are from the code just before the milestone-review fixes (T-063, D-059); after them, a dev run of the code metrics scored 61/61 Exact Money.
- The datasets are synthetic, and the attack cases were drafted with an LLM and then curated.

## Quick start

Needs macOS or Linux, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com), about 28 GB of disk for the two local models, and enough memory to load one 14 GB model at a time (built on a 32 GB Mac). No API keys.

```bash
git clone https://github.com/PranavSingla101/refundtrail.git && cd refundtrail
make setup                      # deps + git hooks
cp .env.example .env            # defaults work as they are

# The two models, under the names the project uses (about 14 GB each)
ollama pull hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ3_S
ollama cp hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ3_S qwen3.6-35b-iq3
ollama pull hf.co/unsloth/gemma-4-26B-A4B-it-GGUF:UD-IQ4_XS
ollama cp hf.co/unsloth/gemma-4-26B-A4B-it-GGUF:UD-IQ4_XS gemma4-26b-iq4

make check-models               # is Ollama up, and are the models answering?
make verify                     # lint + about 2,865 tests (no LLM calls)
make eval-smoke JUDGE=local     # one case, all metrics
make chat                       # talk to v1 in the terminal (you approve tickets)
make demo                       # Streamlit: chat, live tool trace, Approve button
```

Full runs take about 35 minutes per set on an M-series Mac: `make eval SET=dev AGENT=v1 JUDGE=local`, then `make compare A=<run> B=<run>`. `make help` lists everything.

## Repo map

| Path | What |
|---|---|
| `src/refundtrail/` | The agent: store data, policy engine, tools (v0, v1), prompts, code checks, ticket store, CLI |
| `evals/` | Datasets, oracle, metrics, runners, compare, calibration; results in `evals/results/<run_id>/` |
| `app/` | Streamlit demo |
| `tests/` | pytest, deterministic, no network |
| `docs/` | Store policy, severity, eval card, reports, runbooks |
| `DECISIONS.md`, `PROGRESS.md` | Every design and metric decision with its reason; the build log |

Built with LangChain v1 / LangGraph, DeepEval, Ollama (Qwen3.6-35B-A3B UD-IQ3_S agent, Gemma-4-26B-A4B-it UD-IQ4_XS judge), uv and ruff. The project was built with AI coding agents working under a written protocol ([`AGENTS.md`](AGENTS.md)).

## License

[MIT](LICENSE) © 2026 Pranav Singla.
