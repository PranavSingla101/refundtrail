# T-030 · Judge factory + the 4 trace metrics

| | |
|---|---|
| **Phase / sitting** | 3 / S5 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-030` · `../refundtrail-wt/T-030` (made by `make task T=T-030`) |
| **Depends on** | T-003 (spike), T-010 (settings), T-014 (findings), T-023 (severity) merged |
| **Size** | L (1–2 hrs) |

## Goal
A judge factory that turns the settings (`JUDGE_MODEL`, `JUDGE_FALLBACKS`) into a DeepEval model that works on every judge we use (gpt-oss `think`, fence-stripping JSON repair, 429 backoff, a fallback chain that records which judge actually scored), plus a builder for the 4 trace metrics (TaskCompletion, StepEfficiency, PlanQuality, PlanAdherence) with pinned settings and a trimmed trace so the judge's context isn't overflowed.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-023, D-033
- `docs/models.md` (Settings, Free-tier strategy, Mac memory rules)
- `spikes/chain_spike.py` + `spikes/README.md` (`ThinkOllamaModel`, the gotchas)
- `tasks/T-014-metric-examples.md` → Handoff → Follow-ups 1, 2, 4, 6
- `src/refundtrail/config.py` (`Settings.judge_*`), `src/refundtrail/contracts.py` (`JudgeInfo`, `MetricScore`)
- `evals/severity.py` (`METRIC_SEVERITY`)

## Owned files (edit ONLY these)
- `evals/judges.py` (create)
- `evals/metrics/trace.py` (create)
- `tests/test_judges.py`, `tests/test_trace_metrics.py` (create)

## Interfaces to provide
```python
# evals.judges
class QuotaExhausted(Exception)          # every judge in the chain hit 429 / quota
class JudgeModel(DeepEvalBaseLLM):        # one Ollama model: think, num_ctx 16384, temp 0,
                                          # fence strip + schema validate + retry, 429 backoff
class JudgeChain(DeepEvalBaseLLM):        # tries judges in order on quota errors
    last_used: str                        # model name that produced the last answer
    tokens: int                           # cloud tokens used (prompt + eval counts from Ollama)
def make_judge(settings: Settings, judge: str | None = None) -> JudgeChain
    # judge=None → default + fallbacks; "local" → local Qwen only; any model name → that one only
def judge_infos(chain: JudgeChain) -> tuple[JudgeInfo, ...]

# evals.metrics.trace
TRACE_METRICS: tuple[str, ...]           # the 4 names as they appear in MetricScore.metric
def trace_metrics(judge: JudgeChain) -> list[BaseMetric]   # eval_mode="llm", async off, thresholds
def has_plan(trace) -> bool              # T-014 #2: PlanQuality/PlanAdherence → n/a when False
def trim_trace(trace, max_chars: int) -> trace   # T-014 #1: drop repeated history/tool schemas
```

## Steps (suggested)
1. Port `ThinkOllamaModel` from the spike into `JudgeModel`; add 429/quota detection with backoff, and a fake-client seam for tests.
2. `JudgeChain` over `JudgeModel`s; on `QuotaExhausted` from one, move to the next; record `last_used` and tokens.
3. The 4 metrics with `eval_mode="llm"` pinned; check how DeepEval feeds the trace to them and where trimming can hook in.
4. Tests with a fake Ollama client: fenced JSON, bad shape then good, 429 then success, 429 on all → `QuotaExhausted`, chain fallback order, `judge="local"`.
5. One manual smoke with `JUDGE=local` on a real v0 trace (record the token size before/after trimming).

## Acceptance criteria
- [ ] `make verify` passes; no network, no LLM in the tests
- [ ] The chain falls back only on quota/429, not on bad JSON (that retries the same judge)
- [ ] `last_used` and token counts are right after a fallback (tested)
- [ ] PlanQuality/PlanAdherence can be reported as n/a when the trace has no plan
- [ ] A real v0 refund trace fits in 16k after `trim_trace` (manual check, numbers in Handoff)

## Out of scope
- The 3 reference metrics (T-031); running cases, the results store, resume, the lock (T-032).
- Changing `num_ctx` for the local model (memory rule).

## Concepts to document (in Handoff → Concepts)
- LLM-as-a-judge and why the judge is a different model family
- Structured output / JSON schema repair
- Fallback chains and rate limits (429)
- Trace-based (agentic) metrics vs end-to-end metrics

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
