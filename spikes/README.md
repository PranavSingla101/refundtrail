# spikes/: throwaway test scripts

Not production code: excluded from ruff, no tests. Deleted or archived after T-032.

## `chain_spike.py` (T-003, 2026-11-03)

Proves the risky chain end to end on current versions:
`create_agent` + `ChatOllama` + `response_format` → a tool call → DeepEval's LangChain
`CallbackHandler` trace → TaskCompletion (trace metric) and GEval (single-turn), with an Ollama judge.

```bash
uv run python spikes/chain_spike.py                                   # all 3 judges
uv run python spikes/chain_spike.py --judges gpt-oss:120b-cloud       # one judge
uv run python spikes/chain_spike.py --think medium                    # override think
```

### Versions
Python 3.12.13 · Ollama 0.40.13 · langchain 1.4.8 · langchain-core 1.7.4 · langchain-ollama 1.1.0 ·
langgraph 1.2.19 · deepeval 4.3.2 · ollama (python) 0.6.3

### Results (one case: "I am user123. What did I buy, and when? I don't want a refund.")
| Judge | `think` | Works? | TaskCompletion (trace) | GEval | Time: trace metric / GEval | JSON retries |
|---|---|---|---|---|---|---|
| `gpt-oss:120b-cloud` | `"low"` | ✅ | 0.96, then 0.97 | 1.0 | 5.9–12.7 s / 0.8–1.8 s | 0 |
| `gpt-oss:20b-cloud` | `"low"` | ❌ with DeepEval's stock `OllamaModel` (`ValidationError: json_invalid`); ✅ with the fence-stripping wrapper | 1.0, 1.0 | 1.0, 1.0 | 7.5–8.5 s / 1.4–2.5 s | 0 (after stripping) |
| `qwen3.6-35b-iq3` (local) | `False` | ✅ | 1.0 | 1.0 | 16.2 s / 2.1 s | 0 |

Agent call: 3.7 s warm, about 10 s on a cold model load. No 429s or quota errors were seen.
Scores are generous because the case is trivial; this spike tests plumbing, not quality.

### The exact working configuration
**Agent**
```python
ChatOllama(model="qwen3.6-35b-iq3:latest", reasoning=False, temperature=0, num_ctx=16384, seed=7)
create_agent(model=llm, tools=[...], system_prompt=..., response_format=Answer, checkpointer=InMemorySaver())
```
- Thinking off is **`reasoning=False`** in langchain-ollama (it sends Ollama's `think: false`).
- `ChatOllama.profile` is `None`, so `create_agent` uses **ToolStrategy**: the `Answer` schema is a
  final tool call named `Answer`. That works alongside real tools; Ollama's JSON `format` mode
  (ProviderStrategy) would fight tool calling.

**Judge:** `ThinkOllamaModel(OllamaModel)` in the script:
- sends `think` itself: `"low"` for gpt-oss (it can't turn thinking off, only down), `False` for Qwen
- sends `options.num_ctx = 16384` (the agent's size), so local Qwen isn't reloaded at another context size
- strips ```` ``` ```` fences, validates against the schema, and retries up to 3 times on invalid JSON
- metrics pinned with `eval_mode="llm"` (DeepEval 4.3's default, but `DEEPEVAL_EVAL_MODE` could change it)

**Running metrics quietly / reading scores:** `DisplayConfig(print_results=False, inspect_after_run=False, show_indicator=False)`,
`CacheConfig(use_cache=False, write_cache=False)`, `AsyncConfig(max_concurrent=1)`.
`dataset.evals_iterator(...)` is a generator that **returns** an `EvaluationResult`: drive it with
`next()` and read `StopIteration.value.test_results[i].metrics_data`.

### Gotchas found (each one feeds a later card)
1. **gpt-oss:20b-cloud ignores the JSON schema in `format`.** It wraps JSON in ```` ```json ```` fences
   (and sometimes changes the shape, e.g. a list where a string is required). In a direct probe, 1 of 8
   replies was valid as-is. 120b-cloud followed the schema 8 of 8. → **T-030** judge factory: strip, validate, retry.
2. **DeepEval's `OllamaModel` never sends `think`**, so a model uses its default reasoning. → T-030.
3. **DeepEval's Ollama retry policy has no rate-limit handling** (it assumes a local server; only
   network errors are retried). A cloud 429 fails the metric. → T-030 must catch `ollama.ResponseError`
   with status 429 and back off, then fall back to the next judge.
4. **The `Answer` structured output appears in `tool_calls`.** When building `tools_called` for
   ToolCorrectness / ArgumentCorrectness, filter out the `Answer` call, or every case gets an
   "extra tool". → **T-031 / T-032**.
5. **Judge scores drift slightly at temperature 0** (TaskCompletion 0.96 → 0.97 on the same trace with
   120b-cloud). Thresholds need headroom, and comparisons need repeats. → T-050.
6. **Context size:** the Qwen Modelfile defaults to `num_ctx` 65536. Anything that calls it without
   `num_ctx` (e.g. `make check-models`, DeepEval's stock model) makes Ollama reload it at 64k. Pin 16384 everywhere.
7. DeepEval's pytest plugin auto-loads with telemetry hooks: disabled in `pyproject.toml`
   (`-p no:deepeval`), and `DEEPEVAL_TELEMETRY_OPT_OUT=1` is exported by the Makefile.
