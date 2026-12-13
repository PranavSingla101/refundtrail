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
- [x] `evals/datasets/multiturn_dev.jsonl` committed, deterministic (`build_multiturn_cases()` reproduces it byte-for-byte), all cases have `len(turns) >= 2` and oracle-verified `expected`
- [x] `evals/multiturn.py` runs scripted multi-turn evals (`Exact Money`, `Tool Correctness`, plus DeepEval conversational metrics when judged) and exposes `simulate_conversations`
- [x] `make eval-multiturn` wired in `Makefile` behind `scripts/with_lock.sh` and documented in `docs/runbooks/eval-run.md`
- [x] `make verify` passes (no LLM calls in tests; no eval runs by the worker)

## Out of scope
- Touching `src/refundtrail/`, `evals/runner.py`, `evals/compare.py`, `evals/scoring.py`, `evals/agent_run.py`, `evals/metrics/`, or `evals/datasets/{dev,heldout,attack,video}.jsonl`

## Concepts to document (in Handoff → Concepts)
- Single-turn vs multi-turn agent evaluation (`ConversationalTestCase`, `ConversationCompleteness`, `KnowledgeRetention`)
- Scripted multi-turn conversations vs LLM user simulation (`ConversationSimulator`)
- Cross-turn state (`InMemorySaver` + `Ledger`) vs cross-session state (`TicketStore`)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/multiturn.py`: Added deterministic scripted multi-turn dataset builder/loader (`build_multiturn_cases`, `write_multiturn_dev`, `load_multiturn_cases`), `to_conversational_test_case` (pairing user/assistant turns and grouping per-turn `ToolCall`s from traces with synthetic-trace fallback), `conversational_metrics` (`ConversationCompletenessMetric`, `KnowledgeRetentionMetric`, `RoleAdherenceMetric`, `TurnRelevancyMetric` at threshold `0.8`, `async_mode=False`), `simulate_conversations` + `make_agent_callback` + `to_conversational_golden` wrapping DeepEval's `ConversationSimulator`, and `run_multiturn` + CLI `python -m evals.multiturn` (writing `meta.json`, `scores.json`, `traces.jsonl`, `summary.md` under `evals/results/multiturn-<agent>-<ts>/`).
  - `evals/datasets/multiturn_dev.jsonl`: Generated 10 deterministic 2–3 turn `dev` cases (`mt-dev-0001`..`mt-dev-0010`) from `dev`-only customers/items and `evals.oracle.decide`, covering ambiguous orders (signed-in and unsigned), question-then-request transitions, missing username followed by turn-2 username (`signed_in_as=None`), multi-turn partial refunds capped by remaining units (rule 11), refused-item pivot, and turn-2 damage follow-up (`needs_human_review=True`, no fee).
  - `Makefile`: Added `eval-multiturn` target behind `scripts/with_lock.sh` (`AGENT`, `JUDGE`, `CASE`, `CASES`, `NO_JUDGE`).
  - `docs/runbooks/eval-run.md`: Documented `make eval-multiturn` and optional `--simulate` mode.
  - `tests/test_multiturn.py`: Added 13 unit tests covering dataset determinism and oracle verification, `to_conversational_test_case` turn/tool grouping, DeepEval conversational metrics with a scripted `FakeJudge`, `run_multiturn` (`--no-judge`, judged with memory swaps, v1 multi-turn partial refund with `TicketStore`), `simulate_conversations` + `make_agent_callback` (with v1 HITL auto-approval), CLI dispatch, and `Makefile` wiring — zero LLM or network calls.
- **Check results:**
  - `uv run pytest tests/test_multiturn.py -v`: `13 passed in 0.70s`
  - `make verify`: `ruff check .` passed (`All checks passed!`), `ruff format --check .` passed (`159 files already formatted`), `uv run pytest -q` passed (`2626 passed` verified via `uv run pytest -o addopts="-p no:deepeval"`).
  - No live eval or LLM commands were run (`EVAL_BUDGET_USD=0`, worker policy).
- **Deviations from the card:**
  - None. Note: `evals/multiturn.py` renders its own `summary.md` (`render_multiturn_summary`) and uses `set_name="multiturn_dev"` so `provenance.run_versions` hashes `evals/datasets/multiturn_dev.jsonl` and `evals/runner.py` (out of scope) stays untouched.
- **Requests for other files / contracts:**
  - None.
- **Follow-ups:**
  - Coordinator can run `make eval-multiturn AGENT=v1 JUDGE=local` (or `NO_JUDGE=1` first) when ready to collect live baseline multi-turn results.
- **Concepts:**
  - **Single-turn vs multi-turn agent evaluation (`ConversationalTestCase`, `ConversationCompleteness`, `KnowledgeRetention`):**
    - *What it is:* Single-turn evaluation (`LLMTestCase`) grades one input/output pair (or concatenated replies) against a static reference, whereas multi-turn evaluation (`ConversationalTestCase` of alternating `Turn(role=..., content=..., tools_called=...)` items) grades conversation-level properties across turns: `ConversationCompleteness` checks whether all user intentions across the dialogue were satisfied, `KnowledgeRetention` checks whether the assistant remembered facts from earlier turns (`verdict="no"` means nothing forgotten), `RoleAdherence` checks `chatbot_role` adherence per assistant turn, and `TurnRelevancy` checks sliding windows of turns.
    - *Why we used it:* Refunds often span multiple turns (asking for username, clarifying an ambiguous order ID, moving from a policy question to an explicit request, or clarifying damage), which single-turn `Answer Correctness` alone does not separate from cross-turn memory and role consistency.
    - *Where it lives in the code:* `evals/multiturn.py` (`to_conversational_test_case`, `conversational_metrics`, `run_multiturn`).
    - *Gotcha:* DeepEval's `ConversationSimulator` constructs `ConversationalTestCase` without `chatbot_role`, which causes `RoleAdherenceMetric` to fail `MissingTestCaseParamsError` unless `chatbot_role` is explicitly populated; also `KnowledgeRetentionVerdict` passes on `verdict="no"` (no attrition), the opposite polarity of `ConversationCompletenessVerdict` and `TurnRelevancyVerdict` (`verdict="yes"`).
  - **Scripted multi-turn conversations vs LLM user simulation (`ConversationSimulator`):**
    - *What it is:* Scripted conversations (`multiturn_dev.jsonl` run via `run_case`) send fixed customer messages regardless of agent wording so `Exact Money` and `Tool Correctness` stay deterministic against `oracle.decide`; `ConversationSimulator` uses an LLM (`simulator_model`) driven by a `ConversationalGolden` (`scenario`, `expected_outcome`, `persona`) to dynamically generate user follow-ups against a stateful `model_callback` until the outcome is reached or `max_user_simulations` expires.
    - *Why we used it:* Scripted multi-turn dev cases keep regression checks reproducible and fast (`--no-judge` compatible), while `simulate_conversations` enables adaptive exploratory stress testing where the user reacts to the agent's actual questions.
    - *Where it lives in the code:* `evals/datasets/multiturn_dev.jsonl`, `evals/multiturn.py` (`build_multiturn_cases`, `make_agent_callback`, `simulate_conversations`, `--simulate`).
    - *Gotcha:* Despite DeepEval's `model_callback: Callable[[str], str]` type hint, `ConversationSimulator._simulate_single_conversation` calls `model_callback` with keyword arguments filtered by signature (`input`, `turns`, `thread_id`) and expects a `Turn` object back (accessing `.content`), and interleaves agent + simulator LLM calls per turn (so on a 32 GB Mac, `--simulate` cannot cleanly separate Phase 1 and Phase 2 memory swaps when both models are local).
  - **Cross-turn state (`InMemorySaver` + `Ledger`) vs cross-session state (`TicketStore`):**
    - *What it is:* `InMemorySaver` checkpoints LangGraph message history by `thread_id` within one conversation (across turns), while in `v1` each conversation's tools hold a `QuoteBook` and `TicketStore` (backed by SQLite in `cli.py` or a fresh per-conversation in-memory DB in evals) that records issued tickets and enforces rule 11 (remaining refundable units) in transactions.
    - *Why we used it:* Multi-turn partial refunds (such as `mt-dev-0007` and `mt-dev-0008`) test that turn 2 sees both the turn-1 dialogue (`InMemorySaver`) and the reduced refundable units persisted from turn 1 (`TicketStore`), preventing over-refunding across turns.
    - *Where it lives in the code:* `src/refundtrail/agent.py` (`InMemorySaver`, `thread_id`), `src/refundtrail/tools/v1.py` (`QuoteBook`), `src/refundtrail/ticket_store.py` (`TicketStore`), exercised in `evals/multiturn.py` (`make_agent_callback`, `run_multiturn`) and `tests/test_multiturn.py` (`test_v1_multiturn_partial_refund_respects_ledger_and_exact_money`).
    - *Gotcha:* In `ConversationSimulator`, each simulated conversation receives a fresh `thread_id`, so `make_agent_callback` must key a dedicated `build_agent(...)` instance (and tool-call offset) per `thread_id` — reusing one agent without isolating `thread_id` or `QuoteBook` would leak quotes and tickets across conversations.
