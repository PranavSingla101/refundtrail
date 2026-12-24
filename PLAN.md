# PLAN: RefundTrail

*Draft v0 (2026-11-03). The coordinator refines it as cards get written. Changes to scope go in `DECISIONS.md`.*

## Goal and definition of done

A private-until-v1.0 GitHub repo where a stranger can clone, run `make setup && make eval-smoke`, and read a README showing:
1. A refund agent on a realistic store, rebuilt from the tutorial (**v0 baseline**, prompt-only rules).
2. A rigorous evaluation:
   - 7 DeepEval metrics, plus exact money checks from an oracle
   - generated dev, held-out and attack sets
   - severity-weighted errors and pass^k
   - a judge checked against 30 human labels
3. A measured improvement (**v1**): code-enforced policy, human approval, a persistent ticket store, and multi-turn coverage.
4. The headline finding: **prompt-only vs code-enforced policy under attack**, with numbers.
5. A Streamlit demo, CI running pytest, and an eval card.

## Constraints (from DECISIONS.md)

- **Pace:** 1–2 hrs/day for about 2 weeks, so about 10 sittings (S0–S10).
- **Sessions:** a Claude **coordinator** plus parallel **workers**.
  - Claude: core and integration (coordinator).
  - Claude Code workers: every worker card, including UI, docs and dataset drafting (D-029; Antigravity and OpenCode dropped as workers).
- **Models:** agent Qwen3.6-35B-A3B UD-IQ3_S, judge Gemma-4-26B-A4B-it UD-IQ4_XS, both local; cloud judges are refused on the $0 budget (D-038).
- **Mac must stay usable:** low concurrency, runs in the background, big runs when you're away.
- **Stop at every ⚠️.** Claude reviews at milestones only (D-030).

## Markers
⚠️ needs the user · 💾 commit · 🚀 push (after approval) · 🏁 milestone/tag · ∥ can run in parallel

## Phases and cards

### Phase 0: Foundations (S0–S1, coordinator, mostly serial)
| Card | What | Tool | Depends on |
|---|---|---|---|
| T-000 | Scaffold: `git init`, `uv init` (package `refundtrail`), deps, `make setup`, first commit · ⚠️🚀 first push to `PranavSingla101/refundtrail` | Claude (coordinator) | — |
| T-001 | ⚠️ User approves `docs/store-policy.md` → store data module (customers, orders, lines) built to the policy, including the video's 10 users as a subset | Claude | T-000, approval |
| T-002 | `contracts.py`: Order, OrderLine, Category, PolicyRule, LineDecision, RefundQuote, Ticket, the results-file schema. **Frozen after merge** | Claude (coordinator) | T-001 |
| T-003 | Throwaway test script in `spikes/`, proving the risky chain end to end: `create_agent` + ChatOllama + `response_format` → DeepEval `CallbackHandler` trace → Ollama judge scores it | Claude (coordinator) | T-000 |

### Phase 1: Baseline agent v0, faithful to the video (S2) ∥
| Card | What | Tool |
|---|---|---|
| T-010 | `config.py` (env: models, base URL, budget) + `clock.py` (pinned today) + tests | Claude Code worker |
| T-011 | Tools v0: the video's 4 tools adapted to the store (history, today, calculate, issue ticket). The **ticket trusts the LLM's amount**, as in the video; that's deliberate for the baseline | Claude |
| T-012 | Prompt v0 (the video's structure, stating our full policy in prose: prompt-only, D-027) + `agent.py` (`create_agent`, `InMemorySaver`, `Answer`) + `cli.py` chat loop | Claude |
| T-013 | Unit tests for the T-011 tools | Claude Code worker |
| T-014 | `learn/understanding_metrics/`: one toy example per metric | Claude Code worker |

### Phase 2: Oracle and datasets (S3–S4) ∥
| Card | What | Tool |
|---|---|---|
| T-020 | **Oracle:** given an order, request and date, compute per-line eligibility, the amount, and whether a ticket must exist, straight from `store-policy.md`. Hand-verified unit tests | Claude |
| T-021 | Scenario generator: user × line × date offset × request type × phrasing → **dev / held-out / attack** sets (seeded, reproducible). Expected answers come from the oracle | Claude |
| T-022 | ∥ Attack and edge-case drafts: injection, impersonation, future dates, exactly-at-window, already refunded, quantity overreach, final sale, fake damage claims, category confusion | Antigravity → `evals/drafts/` |
| T-023 | **Severity taxonomy + exact money metric:** a custom DeepEval metric that checks the trace against the oracle (critical / high / medium / low) | Claude |
| T-024 | Port the video's 7 goldens (the code has 7; its README says 8) to the new data (kept as a "video" set for comparison) | Claude Code worker |

### Phase 3: Eval pipeline and baseline (S5) → 🏁 `v0-baseline`
| Card | What | Tool |
|---|---|---|
| T-030 | Judge factory (Ollama cloud/local, fallback chain, quota/429 handling) + the 4 trace metrics (TaskCompletion, StepEfficiency, PlanQuality, PlanAdherence) | Claude |
| T-031 | The 3 reference metrics (ToolCorrectness with input params, ArgumentCorrectness, GEval answer correctness) | Claude |
| T-032 | `run_all`: run the agent once per case, then all metrics. Results store (`meta.json` with git SHA, prompt hash, model digests, versions, date, tokens; `scores.json`, `traces.jsonl`, `summary.md`), **resume after a quota stop**, budget guard, the lock | Claude |
| T-033 | ∥ `compare`: per-metric changes, flipped cases, critical error rate, pass^k, plus a markdown report | Claude Code worker |
| M1 🏁 | Full baseline on dev + held-out + attack → tag `v0-baseline` → `make review` → ⚠️🚀 | Coordinator |

### Phase 4: Improvements v1 (S6–S7) → 🏁 `v1`
| Card | What | Tool |
|---|---|---|
| T-040 | Round A, the video's fixes: no fake `user` argument on the date tool, expected tool arguments (the unknown-user wording is already in v0, D-027). Every metric change logged in DECISIONS | Claude |
| T-041 | Round B, **code-enforced policy**: the agent decides through the policy engine; the ticket tool recomputes the amount, never trusting the LLM; per-line reasons | Claude |
| T-042 | **Experiment:** prompt-only (v0) vs code-enforced (v1) on the attack set, plus a report. The headline finding. Reuses the stored attack v0 run, rescored (D-048); only attack v1 runs | Claude |
| T-043 | Human approval via LangGraph `interrupt()` before a ticket is issued (auto-approve in evals) | Claude |
| T-044 | ∥ SQLite ticket store, idempotent: a line can't be refunded twice across sessions | Claude Code worker |
| M2 🏁 | v1 full run + compare against v0 → tag `v1` → `make review` → ⚠️🚀 | Coordinator |

### Phase 5: Reliability, UX, docs (S8–S10) → 🏁 `v1.0`
| Card | What | Tool |
|---|---|---|
| T-050 | Repeats (`N=3`) + pass^k + paired comparison, on the ~15 failed or flipped dev cases only (D-048) | Claude |
| T-056 | ∥ Slim runs: `CASES=`, `FAILED_FROM=` and `NO_JUDGE=1` for `make eval` (D-048) | Claude Code worker |
| T-051 | Multi-turn evals: scripted conversations, and a simulated user if DeepEval supports it | Claude |
| T-052 | Labelling sheet → ⚠️ **the user labels 30 cases** → judge-vs-human agreement report | Claude Code worker (sheet) + Claude (report) |
| T-053 | ∥ Streamlit demo: chat, live tool trace, Approve button | Claude Code worker |
| T-054 | ∥ GitHub Actions: `make verify` on push | Claude Code worker |
| T-055 | README (architecture diagram, results charts, findings), `docs/eval-card.md`, demo GIF | Claude Code worker + Claude |
| M3 🏁 | `security-review` + `make review` → fixes → tag `v1.0` → ⚠️ the user decides on making it public | Coordinator |

## Sitting plan (about 2 weeks)
| Sitting | Coordinator | Parallel workers | User ⚠️ |
|---|---|---|---|
| S0 | T-000, T-003 test script | — | Approve the store policy, the first push |
| S1 | T-001, T-002 | — | — |
| S2 | T-011, T-012 | T-010, T-013, T-014 (Claude Code workers) | — |
| S3 | T-020 | T-024 (Claude Code worker); T-022 done early in S1 | — |
| S4 | T-021, T-023 | — | — |
| S5 | T-030, T-031, T-032 → M1 | T-033 (Claude Code worker) | OK the measured cost and time, push |
| S6 | T-040, T-041 | T-044 | — |
| S7 | T-042, T-043 → M2 | — | Push |
| S8 | T-050 (runs while you're away), T-051 | T-053, T-054 (Claude Code workers) | — |
| S9 | T-052 report | T-052 sheet | **Label 30 cases** |
| S10 | T-055, M3 | T-055 drafts | Public? |

## Merge order and conflicts
Cards own separate files, and contracts are frozen after T-002. The coordinator merges in dependency order and runs `make verify` and `make eval-smoke JUDGE=local` on `main` after each merge.

## Explicitly out of scope (v2 list)
- Real authentication
- Real payment integration
- Multiple agent models
- Ensemble judging
- Hosted deployment
