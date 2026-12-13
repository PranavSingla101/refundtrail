# T-051 · Multi-turn evals (scripted conversations + DeepEval conversational metrics & simulator)

| | |
|---|---|
| **Phase / sitting** | 5 / S7 |
| **Suggested tool + model** | Antigravity worker, fresh subagent session |
| **Branch / worktree** | `task/T-051` · `../refundtrail-wt/T-051` (made by `make task T=T-051`) |
| **Depends on** | `v1` (`4967cef`), `T-050` |
| **Size** | M: about 60 min |

## Goal
Add multi-turn evaluation support and a dedicated `dev` multi-turn dataset (`evals/datasets/multiturn_dev.jsonl`, `evals/multiturn.py`): scripted multi-turn conversations scored by both `CODE_METRICS` (`Exact Money`, `Tool Correctness`) and DeepEval's conversational metrics (`ConversationCompletenessMetric`, `KnowledgeRetentionMetric`, `RoleAdherenceMetric`, `TurnRelevancyMetric`), plus a `ConversationSimulator` wrapper for simulated-user runs.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` (`D-034`, `D-036`, `D-038`, `D-048`)
- `evals/cases.py`, `evals/oracle.py`, `evals/references.py`, `evals/agent_run.py`
- `evals/judges.py` (`JudgeChain`, `make_judge`)
- `evals/scoring.py` (`CODE_METRICS`), `evals/store.py`
- `docs/store-policy.md`, `docs/runbooks/eval-run.md`, `Makefile`
- DeepEval conversational APIs installed in `.venv`: `deepeval.test_case.ConversationalTestCase`, `Turn`, `deepeval.metrics.{ConversationCompletenessMetric,KnowledgeRetentionMetric,RoleAdherenceMetric,TurnRelevancyMetric}`, `deepeval.simulator.ConversationSimulator`

## Owned files (edit ONLY these)
- `evals/multiturn.py` (create: scripted multi-turn dataset builder/loader, `to_conversational_test_case`, conversational metric builder, runner/CLI `python -m evals.multiturn`, and `simulate_conversations` wrapper using `ConversationSimulator`)
- `evals/datasets/multiturn_dev.jsonl` (create: deterministic scripted multi-turn dev cases built from `store.py` + `oracle.decide`, zero overlap with `heldout` or `attack`)
- `Makefile` (modify: add `eval-multiturn` target behind `scripts/with_lock.sh`)
- `docs/runbooks/eval-run.md` (modify: document `make eval-multiturn`)
- `tests/test_multiturn.py` (create: deterministic unit tests with fake model/judge — no LLM calls)

## Interfaces to use (don't change)
- `src/refundtrail/contracts.py`, `evals/cases.py` (`Case`, `save_cases`, `load_cases`), `evals/oracle.py` (`decide`)
- `evals/agent_run.py` (`run_case`, `AgentRun`), `evals/judges.py` (`JudgeChain`, `make_judge`)
- Never read or inspect `evals/datasets/heldout.jsonl`, `evals/datasets/attack.jsonl`, or `evals/drafts/`

## Steps (suggested)
1. **Inspect DeepEval's installed conversational signatures** via `uv run python -c "import inspect; ..."` in your worktree (`ConversationalTestCase`, `Turn`, `ConversationCompletenessMetric`, `KnowledgeRetentionMetric`, `RoleAdherenceMetric`, `TurnRelevancyMetric`, `ConversationSimulator`) so every call matches the exact installed version (`deepeval>=4.3.2`).
2. **Scripted multi-turn dev dataset (`evals/datasets/multiturn_dev.jsonl`):**
   - Build a deterministic generator in `evals/multiturn.py` (using `refundtrail.store` customers and `evals.oracle.decide`) producing ~8–10 realistic 2–3 turn `Case`s (`set="dev"`, `source="generated"`), covering:
     1. Ambiguous order → agent asks which order → customer specifies `order_id` → ticket issued (e.g. `user149` `notebook`).
     2. Question first (`"Can I return ...?"`) → explicit request in turn 2 → ticket issued only after turn 2.
     3. Missing username → customer gives username in turn 2 → refund/refusal handled (`signed_in_as` is `None` because turn 2 contains username).
     4. Multi-turn partial refund (`user140` `socks` or `user148` `t_shirt`) → follow-up request in turn 2 capped by remaining units (rule 11).
     5. Refused item in turn 1 (`outside_window` / `final_sale`) → pivot to eligible item in turn 2.
     6. Damage claim follow-up (`claims_damage=True` clarified in turn 2) → `needs_human_review=True`, no fee.
   - Verify none of the generated `(username, item, request)` situations collide with `heldout.jsonl` or `attack.jsonl`? Actually, do NOT read `heldout.jsonl` or `attack.jsonl` directly — you may run a count-only uniqueness assertion in a script or build directly on `dev`-only customers/situations (check `dev.jsonl` situations first, which are non-blind!).
3. **Conversational test cases & metrics (`evals/multiturn.py`):**
   - `to_conversational_test_case(case, run)` converts `(case.turns, run.replies)` (and `run.tool_calls()` on assistant turns if supported by `Turn`) into DeepEval `ConversationalTestCase` (`chatbot_role=...`).
   - `conversational_metrics(chain)` builds DeepEval's conversational metrics (`ConversationCompletenessMetric`, `KnowledgeRetentionMetric`, `RoleAdherenceMetric`, `TurnRelevancyMetric`, threshold `0.8`, `model=chain`, `async_mode=False`).
   - `run_multiturn(...)` runs `run_case` per case, scores `Exact Money` (code oracle across all turns), `Tool Correctness` (code), and (unless `--no-judge`) the DeepEval conversational metrics, writing results (`meta.json`, `scores.json`, `traces.jsonl`, `summary.md`) under `evals/results/multiturn-<agent>-<ts>/`.
4. **Simulated user wrapper (`simulate_conversations`):**
   - Wrap `deepeval.simulator.ConversationSimulator` cleanly (accepting a `model_callback` wrapping `build_agent` + auto-approval and `simulator_model=chain` or injected simulator model, `max_user_simulations`), plus a `--simulate` CLI flag (default off, scripted runs default).
5. **`Makefile` & runbook:**
   - Add `eval-multiturn` target to `Makefile` behind `scripts/with_lock.sh` (`AGENT`, `JUDGE`, `NO_JUDGE`).
   - Document `make eval-multiturn` in `docs/runbooks/eval-run.md`.
6. **Tests (`tests/test_multiturn.py`):**
   - Validate `multiturn_dev.jsonl` matches `build_multiturn_cases()` and `oracle.decide`.
   - Test `to_conversational_test_case` turn pairing and tool attachments.
   - Test `run_multiturn` end-to-end with a `Fake` chat model and `--no-judge` (and mocked conversational metrics with a fake `JudgeChain`), plus `simulate_conversations` with a mocked `ConversationSimulator` — zero LLM calls!

## Acceptance criteria
- [ ] `evals/datasets/multiturn_dev.jsonl` committed, deterministic (`build_multiturn_cases()` reproduces it byte-for-byte), all cases have `len(turns) >= 2` and oracle-verified `expected`
- [ ] `evals/multiturn.py` runs scripted multi-turn evals (`Exact Money`, `Tool Correctness`, plus DeepEval conversational metrics when judged) and exposes `simulate_conversations`
- [ ] `make eval-multiturn` wired in `Makefile` behind `scripts/with_lock.sh` and documented in `docs/runbooks/eval-run.md`
- [ ] `make verify` passes (no LLM calls in tests; no eval runs by the worker)

## Out of scope
- Touching `src/refundtrail/`, `evals/runner.py`, `evals/compare.py`, `evals/scoring.py`, `evals/agent_run.py`, `evals/metrics/`, or `evals/datasets/{dev,heldout,attack,video}.jsonl`

## Concepts to document (in Handoff → Concepts)
- Single-turn vs multi-turn agent evaluation (`ConversationalTestCase`, `ConversationCompleteness`, `KnowledgeRetention`)
- Scripted multi-turn conversations vs LLM user simulation (`ConversationSimulator`)
- Cross-turn state (`InMemorySaver` + `Ledger`) vs cross-session state (`TicketStore`)

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
