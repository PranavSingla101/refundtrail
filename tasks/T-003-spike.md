# T-003 · Test script on the risky chain (throwaway)

| | |
|---|---|
| **Phase / sitting** | 0 / S0 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `main`, code in `spikes/` (deleted or archived after T-032) |
| **Depends on** | T-000 |
| **Size** | M |

## Goal
Prove, in under 100 lines, that the whole chain works on **current versions** before anything gets built on it:
1. `create_agent` on local Ollama
2. a tool call
3. a structured `response_format`
4. DeepEval's LangChain `CallbackHandler` captures a trace
5. a trace metric (TaskCompletion) **and** a single-turn metric (GEval), with an Ollama judge (cloud and local), return a score and a reason

## Read first
- `docs/models.md` · `transcript.md` 0:54:58–0:57:00 (create_agent), 1:30:05–1:44:59 (first metric run)
- The installed source in `.venv` for `langchain.agents.create_agent`, `langchain_ollama.ChatOllama`, `deepeval.models` (the Ollama model class), `deepeval.integrations.langchain`

## Owned files
- `spikes/chain_spike.py`, `spikes/README.md` (create)
- `DECISIONS.md` (append a decision if a workaround is needed)

## Steps
1. One dummy tool (`get_user_purchase_history`), the `Answer` schema, and `create_agent` with ChatOllama (thinking off, temperature 0, `num_ctx` 16384).
2. Invoke it once with `CallbackHandler()` inside `dataset.evals_iterator(metrics=[TaskCompletionMetric(model=judge)])`.
3. Separately, build an `LLMTestCase` and score it with GEval.
4. Repeat with judge = `gpt-oss:120b-cloud`, `gpt-oss:20b-cloud` and local Qwen. Record which work, the time per call, and any errors (thinking tokens, JSON failures, 429s).
5. Record in `spikes/README.md`: the exact working configuration, the versions (`uv pip list | grep -E "langchain|deepeval|ollama"`) and any workarounds.

## Acceptance criteria
- [ ] The script runs end to end and prints a score and reason for both metric types
- [ ] `spikes/README.md` states which judges work, with timings and the exact config
- [ ] `docs/models.md` is updated with the confirmed settings (the parameter names for thinking off, etc.)

## Out of scope
- Clean code, tests, real data.

## Concepts to document
- Test scripts and de-risking (why first) · LangChain callbacks · DeepEval traces and spans · LLM-as-a-judge with structured JSON output · Ollama cloud models vs local

---

## Handoff
- **What changed:** `spikes/chain_spike.py` (agent + 1 tool + `Answer` → `evals_iterator` + `CallbackHandler` + TaskCompletion → `evaluate` + GEval, for each judge), `spikes/README.md` (versions, results table, exact config, 7 gotchas). `docs/models.md` "Settings" rewritten with the confirmed parameter names. D-023 (our own judge wrapper).
- **Check results:** all 3 judges produce a score and reason for both metric types. 120b-cloud: TaskCompletion 0.96 / 0.97, GEval 1.0. 20b-cloud: 1.0 / 1.0, but **only with the fence-stripping wrapper** (DeepEval's stock `OllamaModel` raises `ValidationError: json_invalid`). Local Qwen: 1.0 / 1.0. Agent 3.7 s warm. No 429s seen.
- **Deviations:** about 190 lines, not under 100: the judge wrapper (needed for 20b) and result printing took the space.
- **Follow-ups:** T-030 (judge factory: `think`, `num_ctx`, fence-strip + retry, 429 backoff + fallback), T-031/T-032 (filter the `Answer` tool call out of `tools_called`), T-050 (judge drift at temperature 0 → repeats).
- **Concepts:** see the S0 build log in `learn-concepts.md` (test scripts and de-risking, LangChain callbacks, DeepEval traces and spans, LLM-as-a-judge with structured JSON, Ollama cloud vs local, ToolStrategy vs ProviderStrategy).
