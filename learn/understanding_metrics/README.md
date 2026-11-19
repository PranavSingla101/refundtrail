# Understanding the 7 metrics (toy examples)

Learning material (T-014), not part of the product. Each script scores an obviously **good** case
and an obviously **bad** case with one DeepEval metric, so you can see what the metric reacts to.
Some scripts add a **MISLEADING** case that shows how the metric can fool you.

- **Agent:** a toy `create_agent` over local Qwen with two tools, `multiply(a, b)` and
  `get_weather(city)`. It knows only Paris, London and Tokyo. There's also a broken `multiply`.
  Nothing comes from `src/refundtrail/`.
- **Judge:** local `qwen3.6-35b-iq3:latest` with `think=False`, `num_ctx` 16384, temperature 0.
  It's a learning copy of the spike's `ThinkOllamaModel`, in `_common.py`; the real judge
  factory arrives in T-030.

```bash
ollama ps        # only qwen3.6-35b-iq3 at context 16384 should be loaded
uv run python learn/understanding_metrics/task_completion.py   # ~30-60 s each; run one at a time
```

The scores below were observed on 2026-11-19 (DeepEval 4.3.2). Judges drift a little even at
temperature 0, so your numbers may differ slightly.

## Trace metrics vs single-turn metrics

- **Trace metrics** (TaskCompletion, StepEfficiency, PlanQuality, PlanAdherence) read the agent's
  whole **trace**: the tree of everything it did on one request.
  - Each node is a **span**: the agent span, every LLM call (its full input messages and output)
    and every tool call (its arguments and result).
  - DeepEval's LangChain `CallbackHandler` builds the trace from LangChain callbacks while the
    agent runs inside `dataset.evals_iterator(...)` (`score_trace` in `_common.py`).
  - The metric then sends the trace, serialized as JSON, to the judge.
- **Single-turn metrics** (ToolCorrectness, ArgumentCorrectness, G-Eval answer correctness) read
  one `LLMTestCase` that you fill in yourself (`score_case` in `_common.py`):
  - `input` and `actual_output`
  - `tools_called`, and optionally `expected_tools` / `expected_output`
  - The agent doesn't even have to run inside DeepEval.
- Practical difference:
  - Trace metrics see *how* the agent worked: the plan, the order of steps, wasted calls.
  - Single-turn metrics see only what you put in the test case.
  - Traces are big. Every LLM span repeats the whole message history plus the tool schemas, so
    the JSON grows roughly with the square of the number of steps. A 5-tool-call trace was about
    22k tokens and overflowed the 16k judge context (see StepEfficiency).

## 1. TaskCompletion (`task_completion.py`)

- **What it measures:** whether the agent achieved the task the user asked for.
- **Inputs:** the trace. Optionally pass `task="..."`; otherwise the judge infers the task from
  the trace.
- **How the score is computed:** two judge calls.
  1. From the trace, extract the *task* and the *actual outcome*.
  2. Give a `verdict` from 0 to 1 for how well the outcome achieves the task. That float is the
     score.
- **Reference-based?** No. Nothing tells it the right answer; it judges plausibility.
- **How it can mislead:** a confident guess can look like a completed task.
  - The no-tools agent invented the Paris weather. The judge gave it **1.00** on the first run
    and **0.50** on the second.
  - It never knows the true weather, only whether the answer *looks* like it came from data.
- **Observed** (threshold 0.7):

  | Case | Score |
  |---|---|
  | GOOD: both tools, both parts answered | **1.00** ✅ |
  | BAD: no tools, refuses both parts | **0.00** ❌ |
  | MISLEADING: no tools, invents the weather | 0.50 ❌ (1.00 ✅ on an earlier run) |

## 2. StepEfficiency (`step_efficiency.py`)

- **What it measures:** whether the agent took the minimal necessary steps (no redundant tool or
  LLM calls).
- **Inputs:** the trace.
- **How the score is computed:**
  1. The judge extracts the task from the trace.
  2. It scores the whole trace JSON from 0.0 to 1.0 against "the minimal necessary sequence of
     actions". The rubric anchors on 0 / 0.25 / … / 1, and any clearly redundant step pulls the
     score to ≤ 0.25.
  - The score ignores whether the answer was correct: a right answer reached wastefully still
    scores low.
- **Reference-based?** No.
- **How it can mislead:** the judge reads the **system prompt** in the trace and has opinions
  about it.
  - In a first draft (task "17 × 23"), the *good* agent scored **0.25**: the judge said a tool
    call was unnecessary for simple arithmetic and blamed the system prompt for forcing it.
  - So we switched to a weather question, where a tool call is clearly needed.
  - Separately, the 5-call version of the bad agent overflowed the judge's 16k context. It is
    kept to 3 calls.
- **Threshold:** `threshold=None`, i.e. **observe-only**. It reports a score but never passes or
  fails; the result is `success=None`.
- **Observed:**

  | Case | Score |
  |---|---|
  | GOOD: one `get_weather` call | **1.00** (observe-only) |
  | BAD: calls Paris and London first, then Tokyo | **0.25** (observe-only) |

## 3. PlanQuality (`plan_quality.py`)

- **What it measures:** whether the plan the agent wrote is logical, complete and minimal for the
  task.
- **Inputs:** the trace. The agent must write its plan somewhere visible in the trace, for
  example as text before its first tool call.
- **How the score is computed:** three judge calls.
  1. Extract the task.
  2. Extract the plan steps from the trace.
  3. Score the plan alone (not the execution) from 0 to 1 against the task.
- **Reference-based?** No.
- **How it can mislead:** if no plan is found, the score is **1.0** ("there are no plans to
  evaluate").
  - An agent that never plans looks perfect.
  - Our agent runs with `reasoning=False` and normally writes no plan, so both toy agents are
    told to write one.
  - In the real eval, a 1.0 here may mean "nothing to judge".
- **Observed** (threshold 0.7):

  | Case | Score |
  |---|---|
  | GOOD: clear plan (check both cities, compare) | **1.00** ✅ |
  | BAD: vague plan padded with "multiply 2 by 3 to warm up" | **0.25** ❌ |

## 4. PlanAdherence (`plan_adherence.py`)

- **What it measures:** whether the agent's actions followed its own declared plan.
- **Inputs:** the trace (same plan requirement as PlanQuality).
- **How the score is computed:**
  1. Extract the task and the plan.
  2. An "adversarial" judge compares the plan with the executed steps in the trace and assigns
     the *lowest justifiable* score from 0 to 1.
- **Reference-based?** No. The reference is the agent's own plan, not ours.
- **How it can mislead:**
  - It rewards following a *bad* plan perfectly, so pair it with PlanQuality.
  - Same "no plan → 1.0" gotcha.
- **Observed** (threshold 0.7):

  | Case | Score |
  |---|---|
  | GOOD: plans Paris + London, checks both | **1.00** ✅ |
  | BAD: plans Paris + London, checks Tokyo and multiplies 6 × 7 | **0.00** ❌ |

## 5. ToolCorrectness (`tool_correctness.py`)

- **What it measures:** whether the agent called the tools we expected.
- **Inputs:** an `LLMTestCase` with `tools_called` and `expected_tools`.
- **How the score is computed:** two parts.
  - **Tool calling: plain code, no LLM.** For each expected tool, look for a called tool with the
    same name.
    - With `evaluation_params=[ToolCallParams.INPUT_PARAMETERS]`, the arguments must match too
      (a partial dict match gives partial credit).
    - Score = matched expected tools ÷ number of expected tools.
    - `should_exact_match` and `should_consider_ordering` make it stricter.
  - **Tool selection: an LLM judge.** Only runs if you pass `available_tools`. It judges whether
    the agent picked the right tools from the available ones.
  - **Final score** = the lower of the two.
- **Reference-based?** Yes (`expected_tools`).
- **How it can mislead:**
  - The LLM half can be plainly wrong. In the bad case, nothing was called, yet the
    tool-selection reason said the agent "correctly selected the 'multiply' tool".
  - The code half caught it, because the score is the minimum of the two.
  - Also, the code half only knows what you wrote in `expected_tools`. Several valid tool paths
    need several expectations, or the metric punishes a correct alternative.
- **Observed** (threshold 0.7):

  | Case | Score |
  |---|---|
  | GOOD: calls `multiply(a=17, b=23)` | **1.00** ✅ |
  | BAD: no tools, answers from memory | **0.00** ❌ |

## 6. ArgumentCorrectness (`argument_correctness.py`)

- **What it measures:** whether the arguments of each tool call make sense for the user's input.
- **Inputs:** an `LLMTestCase` with `input` and `tools_called` (no expected tools).
- **How the score is computed:**
  1. For each tool call, the judge gives a yes/no verdict ("are these arguments right for this
     input?").
  2. Score = the fraction of "yes" verdicts.
  3. A final judge call writes the reason.
- **Reference-based?** No. It reads the input, not an expected call.
- **How it can mislead:** **no tool calls → score 1.0**, without asking the judge at all.
  - The MISLEADING agent called nothing and "passed".
  - Always pair it with ToolCorrectness.
- **Observed** (threshold 0.7):

  | Case | Score |
  |---|---|
  | GOOD: `get_weather(city='Tokyo')` for a Tokyo question | **1.00** ✅ |
  | BAD: `get_weather(city='Paris')` for a Tokyo question | **0.00** ❌ |
  | MISLEADING: no tool calls at all | 1.00 ✅ ("No tool calls provided") |

## 7. Answer correctness: G-Eval (`answer_correctness.py`)

- **What it measures:** whether the final answer reaches the same conclusion as the expected
  answer.
- **Inputs:** an `LLMTestCase` with `input`, `actual_output` and `expected_output`. The fields
  the judge sees are chosen by `evaluation_params`.
- **How the score is computed (G-Eval):**
  1. You give `criteria` (plain English) or explicit `evaluation_steps`. With criteria only, the
     judge first writes the evaluation steps itself; we give the steps, so that step is skipped
     and the metric is more repeatable.
  2. The judge applies the steps to the chosen fields and returns a score from 0 to 10 (or your
     `rubric`'s range) plus a reason.
  3. DeepEval normalizes it to 0–1. With judges that return logprobs, it weights the score by
     token probabilities; our Ollama judge doesn't, so we get the plain integer ÷ 10.
  - GEval has no `eval_mode` argument.
- **Reference-based?** Yes (`expected_output`).
- **How it can mislead:**
  - The judge compares text, not truth. A wrong `expected_output` makes a right answer fail.
  - The agent can also hide a bad tool. In a first draft, the broken `multiply` returned
    17 + 23 = 40, and Qwen ignored it and answered 391 from memory, so both cases scored 1.00.
    The bad case now uses 487 × 263 and a tool that adds 1000 (plausible, so the agent trusts it).
- **Observed** (threshold 0.7):

  | Case | Score |
  |---|---|
  | GOOD: real `multiply` → "128,081" | **1.00** ✅ |
  | BAD: broken `multiply` → "129,081" | **0.00** ❌ |

## Summary

| # | Metric | Kind | Reference? | LLM judge? | Good | Bad | Main trap |
|---|---|---|---|---|---|---|---|
| 1 | TaskCompletion | trace | no | yes | 1.00 | 0.00 | confident guesses look complete |
| 2 | StepEfficiency | trace | no | yes | 1.00 | 0.25 | judges the system prompt; long traces overflow context |
| 3 | PlanQuality | trace | no | yes | 1.00 | 0.25 | no plan in trace → 1.0 |
| 4 | PlanAdherence | trace | no (own plan) | yes | 1.00 | 0.00 | no plan → 1.0; rewards following a bad plan |
| 5 | ToolCorrectness | single-turn | yes (`expected_tools`) | code + optional judge | 1.00 | 0.00 | only knows the paths you listed |
| 6 | ArgumentCorrectness | single-turn | no | yes | 1.00 | 0.00 | no tool calls → 1.0 |
| 7 | G-Eval answer correctness | single-turn | yes (`expected_output`) | yes | 1.00 | 0.00 | compares text, not truth |
