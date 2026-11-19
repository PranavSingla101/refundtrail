# T-014 · Toy examples, one per metric (learning)

| | |
|---|---|
| **Phase / sitting** | 1 / S2 |
| **Suggested tool + model** | Claude Code worker (D-029) |
| **Branch / worktree** | `task/T-014` · `../refundtrail-wt/T-014` (made by `make task T=T-014`) |
| **Depends on** | T-000, T-003 merged (the judge wrapper to copy lives in `spikes/chain_spike.py`) |
| **Size** | L (1–2 hrs) |

## Goal
Seven tiny, runnable scripts, one per DeepEval metric we use, plus a README. They show the user what each metric measures by scoring an obviously **good** case and an obviously **bad** case side by side, so the scores visibly differ. These are learning material, not part of the product.

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `spikes/README.md` (the working config and the 7 gotchas) and `spikes/chain_spike.py` (`ThinkOllamaModel`, `build_agent`, and how to read scores from `evals_iterator`)
- `docs/models.md` → "Settings" and "Mac memory rules"
- The installed DeepEval source for each metric's constructor: `.venv/lib/python3.12/site-packages/deepeval/metrics/<metric>/`. **Check every argument name there**; DeepEval 4.3 differs from older tutorials.
- If you have `transcript.md` (private; skip it if it's missing): 1:28:40–2:32:20 (the 7 metrics)

## Owned files (edit ONLY these)
- `learn/understanding_metrics/README.md` (create)
- `learn/understanding_metrics/_common.py` (create: the local judge + a toy agent factory)
- `learn/understanding_metrics/task_completion.py`, `step_efficiency.py`, `plan_quality.py`, `plan_adherence.py` (create: trace metrics)
- `learn/understanding_metrics/tool_correctness.py`, `argument_correctness.py`, `answer_correctness.py` (create: single-turn metrics)

## Rules for this card
- **Judge = local Qwen only** (`qwen3.6-35b-iq3:latest`, `think=False`, `num_ctx` 16384). Workers never use cloud judges (AGENTS.md). Copy `ThinkOllamaModel` from the spike into `_common.py`, with a comment saying it's a learning copy and the real one arrives in T-030.
- **The toy agent** is `create_agent` + `ChatOllama(model="qwen3.6-35b-iq3:latest", reasoning=False, temperature=0, num_ctx=16384, seed=7)` with 1–2 toy tools (e.g. `multiply(a, b)`, `get_weather(city)`). No OpenAI, no API keys, nothing from `src/refundtrail/` (it's a toy).
- **Good vs bad:** each script scores at least one good and one bad case. Ways to make a bad case: a second agent whose system prompt says "never use tools, guess", a tool that returns a wrong value, a missing expected tool, wrong tool arguments, or a wrong final answer.
- Each script prints, for each case: the metric name, the score, pass/fail and the reason. Use `DisplayConfig(print_results=False, show_indicator=False, inspect_after_run=False)` and `AsyncConfig(max_concurrent=1)`, and print the results yourself (see the spike for reading them).
- Pin `eval_mode="llm"` on every metric that accepts it.
- Run scripts **one at a time**. Before running, check `ollama ps`: only `qwen3.6-35b-iq3` may be loaded, at context 16384. If an eval lock is held (`ls "$(git rev-parse --git-common-dir)"/refundtrail-eval.lock` exists), wait.
- Filter the structured-output tool out of `tools_called` if you use `response_format` (spike gotcha 4), or simply don't use `response_format` here.

## README contents
One section per metric: **what it measures** (one sentence) · **inputs** (trace vs `LLMTestCase`; which fields) · **how the score is computed** (from the DeepEval source, in plain words) · **reference-based or not** · **how it can mislead** (one example) · **the run command** and the scores you got (good vs bad). Start with a short "trace metrics vs single-turn metrics" section, and end with a table of all 7.

## Acceptance criteria
- [x] Each of the 7 scripts runs with `uv run python learn/understanding_metrics/<name>.py` and prints a score and reason for a good and a bad case
- [x] For every metric, the good case scores higher than the bad case (paste the numbers in Handoff; if one doesn't, explain why: that's a finding, not a failure)
- [x] The README has all 7 sections plus the summary table, with the scores you observed
- [x] `grep -rn "openai\|cloud" learn/understanding_metrics/*.py` is empty (local judge only)
- [x] `make verify` passes (ruff lints `learn/` too)

## Out of scope
- Anything under `src/`, `evals/`, `tests/` or `spikes/`. The real judge factory (T-030) and metric runners (T-031/T-032).

## Concepts to document (in Handoff → Concepts)
- Trace metrics vs single-turn metrics (and what a trace/span is)
- Reference-based vs reference-free metrics
- How G-Eval works (criteria → evaluation steps → a score)
- Thresholds and "observe-only" metrics (`threshold=None`)
- Why a judge can be wrong, and how good-vs-bad pairs sanity-check a metric

---

## Handoff (the worker fills this in)
- **What changed:**
  - New folder `learn/understanding_metrics/`:
    - `_common.py`: learning copy of `ThinkOllamaModel`, the toy tools (`multiply`, `get_weather`, a deliberately broken `multiply`), `make_agent`, `ask`, and `score_trace` / `score_case` / `show`.
    - 7 metric scripts, each scoring GOOD vs BAD (3 add a MISLEADING case).
    - `README.md`: 7 sections plus the summary table.
  - Nothing outside the owned files was touched.
- **Check results:** local Qwen judge, 2026-11-19, run one at a time; `ollama ps` showed only `qwen3.6-35b-iq3:latest` at 16384; no eval lock held.

  | Script | Good | Bad | Extra |
  |---|---|---|---|
  | task_completion | 1.00 ✅ | 0.00 ❌ | MISLEADING (invents the weather): 0.50, and 1.00 on an earlier run |
  | step_efficiency (`threshold=None`) | 1.00 | 0.25 | – |
  | plan_quality | 1.00 ✅ | 0.25 ❌ | – |
  | plan_adherence | 1.00 ✅ | 0.00 ❌ | – |
  | tool_correctness | 1.00 ✅ | 0.00 ❌ | – |
  | argument_correctness | 1.00 ✅ | 0.00 ❌ | MISLEADING (no tool calls): 1.00 ✅ |
  | answer_correctness (GEval) | 1.00 ✅ | 0.00 ❌ | – |

  - Good beats bad for all 7 metrics.
  - `grep -rn "openai\|cloud" learn/understanding_metrics/*.py` is empty.
  - `make verify`: ruff "All checks passed!", 54 files formatted, 53 tests passed.
- **Deviations from the card:**
  - Some scripts have a third MISLEADING case, on purpose, to show each metric's trap.
  - No `response_format` in the toy agent, so there's no `Answer` tool to filter.
  - `_common.py` sets `DEEPEVAL_TELEMETRY_OPT_OUT=1` itself (before importing deepeval), because the scripts run with bare `uv run python`, not through `make`.
  - The scripts hide DeepEval's summary banner (it prints even with `print_results=False`) with `redirect_stdout`.
- **Requests for other files / contracts:** none.
- **Follow-ups (findings for later cards):**
  1. **Trace size vs judge context (T-031/T-032, T-030):**
     - A 5-tool-call toy trace serialized to about 22k tokens, more than the 16k `num_ctx`, so the local judge returned HTTP 400.
     - Every LLM span repeats the full history and the tool schemas.
     - The real refund traces (more tools, longer policy prompt) will hit this with the local judge. Decide whether to trim span payloads, use a larger context for the judge only (memory rule!), or use only the larger-context cloud judges for trace metrics.
  2. **PlanQuality / PlanAdherence return 1.0 when no plan is in the trace.**
     - Our agent runs with `reasoning=False` and writes no plan text unless told to.
     - T-031 must either make the agent state a plan, or report "no plan" separately (not as a 1.0).
  3. **ArgumentCorrectness returns 1.0 when no tools were called.** Report it next to ToolCorrectness, or treat it as n/a when `tools_called` is empty.
  4. **The judge reads the system prompt from the trace.** StepEfficiency marked a good agent down because the prompt "forced" tool use. Worth checking with the v0 policy prompt (D-027).
  5. **The judge's tool-selection half of ToolCorrectness gave a wrong reason** (it said multiply was "correctly selected" when nothing was called). Only the min() with the code half saved the score.
  6. **TaskCompletion varied between runs:** 1.00 then 0.50 on the same invented-weather case at temperature 0 (agent output differed slightly). This confirms spike gotcha 5; it matters for T-050.
- **Concepts:**
  - **Trace metrics vs single-turn metrics (trace, span)**
    - *What:*
      - A trace is the tree of everything an agent did on one request.
      - Each node is a span: an agent span, LLM calls (input messages and output), tool calls (args and result).
      - Trace metrics judge that tree. Single-turn metrics judge one hand-filled `LLMTestCase` (input, output, tools_called, expected…).
    - *Why:* process questions (plan, efficiency, adherence) need the trace. Correctness questions only need the test case and are cheaper.
    - *Where:* `_common.py` `score_trace` (runs the agent inside `evals_iterator` with `CallbackHandler`) vs `score_case` (`evaluate(test_cases=...)`).
    - *Gotcha:* the trace JSON is big and grows about quadratically with steps. 5 tool calls overflowed the 16k judge context.
  - **Reference-based vs reference-free**
    - *What:*
      - Reference-based metrics compare against something we provide: `expected_tools` (ToolCorrectness), `expected_output` (G-Eval answer correctness).
      - Reference-free metrics judge plausibility from the input or trace alone (TaskCompletion, StepEfficiency, Plan*, ArgumentCorrectness).
    - *Why:* reference-free metrics scale (no labels needed) but can't know the truth. Reference-based metrics catch wrong-but-plausible answers.
    - *Where:* the `LLMTestCase` fields used in each script.
    - *Gotcha:* TaskCompletion gave up to 1.00 to an invented weather report. Only a reference (or the oracle) catches that.
  - **How G-Eval works**
    - *What:*
      1. You give `criteria` (or explicit `evaluation_steps`) and the fields to show.
      2. With criteria only, the judge first writes evaluation steps.
      3. The judge applies the steps and returns a score from 0 to 10, which DeepEval normalizes to 0–1. With logprob-capable judges, the score is weighted by token probabilities; with Ollama, it's the plain integer.
    - *Why:* a custom "answer correctness" metric in plain English, with no new code.
    - *Where:* `answer_correctness.py` `metric()`.
    - *Gotcha:* fixed `evaluation_steps` make it more repeatable than `criteria` (the steps aren't regenerated each run). GEval has no `eval_mode` argument.
  - **Thresholds and observe-only metrics**
    - *What:*
      - `threshold` turns a score into pass/fail (`score >= threshold`).
      - `threshold=None` makes the metric observe-only: `success=None`, the score is reported but never gates.
    - *Why:* some metrics (like StepEfficiency) are useful to watch before we trust them enough to gate on.
    - *Where:* `step_efficiency.py` (None); the others use 0.7. `show()` prints "observe-only".
    - *Gotcha:* `strict_mode=True` silently changes the threshold to 1 and turns any score below it into 0.
  - **Why a judge can be wrong, and good-vs-bad pairs**
    - *What:* the judge is itself an LLM:
      - it judges text, not truth
      - it reads things it shouldn't (the system prompt)
      - it drifts between runs
      - some metrics short-circuit to 1.0 (no plan, no tool calls)
    - *Why:* a good/bad pair is a cheap sanity check. If the metric can't separate an obviously good case from an obviously bad one, it's broken for our use before we look at real data.
    - *Where:* every script.
    - *Gotcha:* three of my first-draft "bad" cases did not score lower, each for a different reason (agent ignored its prompt, judge penalized the system prompt, agent ignored a broken tool). Build the pair, then *check* that the bad case really behaves badly.
