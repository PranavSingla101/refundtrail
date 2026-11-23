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
- [x] `make verify` passes; no network, no LLM in the tests
- [x] The chain falls back only on quota/429, not on bad JSON (that retries the same judge)
- [x] `last_used` and token counts are right after a fallback (tested)
- [x] PlanQuality/PlanAdherence can be reported as n/a when the trace has no plan
- [x] A real v0 refund trace fits in 16k after `trim_trace` (manual check, numbers in Handoff)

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
  - `evals/judges.py`: `JudgeModel` (one Ollama judge: `think`, `num_ctx`, temperature 0, schema output, fence/prose stripping, bad-shape retry that tells the judge what was wrong, backoff 5/20/60 s), `JudgeChain` (falls back only on 429/402, skips an exhausted judge from then on, `last_used`, `used`, `tokens`), `make_judge`, `judge_infos`, `QuotaExhausted`, `BadJudgeOutput`.
  - `evals/metrics/trace.py`: `trim_trace`, `has_plan`, the 4 metrics as thin subclasses of DeepEval's, `trace_metrics`, `TRACE_METRICS`.
  - `tests/test_judges.py`, `tests/test_trace_metrics.py`: 70 tests.
- **Check results:**
  - `make verify`: ruff passes; pytest **351 passed** (281 + 70). No network, no LLM.
  - **Mutation check** (by script, not committed): 20 of 21 one-line bugs caught. The survivor is equivalent: Plan Adherence names its template class in every prompt it uses in `llm` mode, so `_templates` has no effect there.
  - **Prompt parity:** a test checks that each subclass sends the judge exactly the prompts DeepEval's own class sends for the same trimmed trace.
  - **Trimming**, 5 real v0 traces (local agent; 3 dev + 2 video cases):

    | Case | Raw (chars) | Trimmed (chars) |
    |---|---|---|
    | gen-dev-0007 | 56,434 | 8,741 |
    | gen-dev-0022 | 93,400 | 9,296 |
    | gen-dev-0032 | 68,686 | 8,499 |
    | video-01 | 69,714 | 8,588 |
    | video-06 | 95,345 | 9,371 |

    The largest judge prompt after trimming was **3,754 tokens** (Ollama's count) of 16,384. Raw token counts weren't measured here; T-014 saw about 22k tokens on a toy trace.
  - **Local smoke** (`local` judge, 3 real traces + video-06 with a hand-planted plan, one run each): no errors, no bad JSON, no cloud tokens. Judge time was 5–14 s per metric; n/a plan metrics made 0 calls.
  - **Not run: any cloud judge.** The fences, 429 and fallback paths are tested with a fake client only; no real 429 has been seen.
- **Deviations from the card:**
  - `has_plan` takes the **raw** trace; on a trimmed one it can't see text next to a tool call.
  - The trimmed metrics always run synchronously (`a_measure` calls `measure`), since `JUDGE_MAX_CONCURRENT` is 1.
  - Thresholds are 0.8 for all four (the tutorial's bar). No decision recorded one; **needs a D-034 entry**.
  - 402 counts as quota too. 500/502/503/504 are retried with the same backoff but never cause a fallback.
  - `JudgeModel` extends `DeepEvalBaseLLM`, not `OllamaModel`: DeepEval's wrapper swallows a `TypeError` and silently retries without the schema.
- **Requests for other files / contracts:**
  - `pyproject.toml`: `ollama` is imported directly now but only installed through `langchain-ollama`; add it as a dependency.
  - `DECISIONS.md`: thresholds, and n/a for "no plan".
- **Follow-ups:**
  - **T-032, n/a rows:** `metric.not_applicable` → `score=None, success=None, error=None`, reason kept. Call `metric.measure(case)` directly with `case._trace_dict` set to the raw trace; don't trim it first.
  - **T-032, judge per row:** call `chain.clear_used()` before each metric and write `"+".join(chain.used)` in `MetricScore.judge`; one score can span two judges after a fallback.
  - **T-032, stopping:** the default chain ends in local Qwen, so it never raises `QuotaExhausted`: it would quietly finish a run on the weaker judge. Decide whether cloud runs should stop instead (then build the chain from cloud names only).
  - **T-032, actual_output:** DeepEval's auto-built `actual_output` is the repr of the whole message list. Build the test case from `extract_answer` instead.
  - **False claims pass the trace judge.** In **video-01** and **gen-dev-0032** the agent said "a refund ticket was issued" and never called `issue_refund_ticket`. The local judge was run on video-01: Task Completion 1.0 and Step Efficiency 1.0, with reasons saying the ticket was issued. `ExactMoneyMetric` gives `missing_ticket` (high) for both. Check whether the 120b judge catches it, and consider a `claimed_ticket_not_issued` finding: telling a customer money is coming when it isn't seems worse than a plain missing ticket.
  - **Wrong money passes too:** video-06 ($63 instead of $45) scored 1.0 on both judged metrics, although the policy and dates are in the trace.
  - **Step Efficiency noise:** on video-06, adding a plan to the trace moved it from 1.0 to 0.5, with a wrong reason (that `get_today_date` was unnecessary). One run each, so it's an observation, not a rate (T-050).
  - **v1:** `has_plan` looks for text next to a tool call. If v1 plans another way (a planning tool, model reasoning), extend it.
- **Concepts:**
  - **LLM-as-a-judge, and why another model family.**
    - What: an LLM scores another LLM's work against a rubric.
    - Why: "was the request handled well?" has no exact answer in code. A judge from another family is less likely to share the agent's blind spots.
    - Where: `evals/judges.py`; the default is gpt-oss, the agent is Qwen.
    - Gotcha: a judge can believe the agent's own claims. It said a ticket was issued when the trace had no such call.
  - **Structured output and JSON repair.**
    - What: ask for JSON that fits a schema, validate it, and retry with the validation error when it doesn't.
    - Why: `gpt-oss:20b-cloud` ignores the schema (D-023).
    - Where: `_json_text` and `JudgeModel.generate`.
    - Gotcha: at temperature 0 the same prompt tends to fail the same way, so the retry must say what was wrong.
  - **Fallback chains and rate limits (429).**
    - What: wait and retry; if the quota is really gone, use the next model.
    - Why: the cloud judges are on a free tier.
    - Where: `JudgeModel._chat` (backoff), `JudgeChain.generate` (fallback).
    - Gotcha: falling back on *bad JSON* would hide a judge problem, and a mixed-judge run isn't comparable, so every score must record its judge.
  - **Trace metrics vs end-to-end metrics.**
    - What: trace metrics read every step; end-to-end metrics only the final answer.
    - Why: a right answer can come from a bad process, and the other way round.
    - Where: `evals/metrics/trace.py`.
    - Gotcha: DeepEval pastes the whole trace into each prompt, and a LangChain trace repeats the history in every LLM span; untrimmed it overflows the judge. "No plan" also scores 1.0 by default.
