# T-014 · Toy examples, one per metric (learning)

| | |
|---|---|
| **Phase / sitting** | 1 / S2 |
| **Suggested tool + model** | Antigravity `agy` CLI (Gemini 3.8 Flash High), in a mode that asks before edits |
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
- [ ] Each of the 7 scripts runs with `uv run python learn/understanding_metrics/<name>.py` and prints a score and reason for a good and a bad case
- [ ] For every metric, the good case scores higher than the bad case (paste the numbers in Handoff; if one doesn't, explain why: that's a finding, not a failure)
- [ ] The README has all 7 sections plus the summary table, with the scores you observed
- [ ] `grep -rn "openai\|cloud" learn/understanding_metrics/*.py` is empty (local judge only)
- [ ] `make verify` passes (ruff lints `learn/` too)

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
- **Check results:** (paste each script's good/bad scores and the `make verify` summary)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
