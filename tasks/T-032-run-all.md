# T-032 · `run_all`: the eval runner, results store and resume

| | |
|---|---|
| **Phase / sitting** | 3 / S5 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-032` · `../refundtrail-wt/T-032` (made by `make task T=T-032`) |
| **Depends on** | T-021, T-023, T-030, T-031 merged |
| **Size** | L (1–2 hrs) |

## Goal
`make eval-smoke` and `make eval` run the agent once per case, score it with all 8 metrics (Exact Money + the 7 DeepEval ones) and save everything under `evals/results/<run_id>/`. A run that stops (quota, budget, Ctrl-C) can be resumed without redoing finished work.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-033 to D-036
- `docs/runbooks/eval-run.md`, `docs/models.md` (free-tier strategy), `Makefile` (eval targets)
- `src/refundtrail/contracts.py` (`RunMeta`, `MetricScore`), `evals/judges.py`, `evals/references.py`, `evals/metrics/`
- The Handoff follow-ups of T-023, T-030 and T-031 marked "T-032"

## Owned files (edit ONLY these)
- `evals/run_all.py`, `evals/rescore.py`, `evals/runner.py`, `evals/agent_run.py`, `evals/scoring.py`, `evals/store.py`, `evals/provenance.py` (create)
- `evals/cases.py`, `evals/references.py`, `evals/judges.py`, `evals/__init__.py` (modify)
- `src/refundtrail/agent.py` (modify: `signed_in_as` only)
- `tests/test_agent_run.py`, `tests/test_scoring.py`, `tests/test_store.py`, `tests/test_runner.py`, `tests/test_signed_in.py` (create); `tests/test_references.py`, `tests/test_judges.py`, `tests/test_agent_wiring.py` (modify)
- `pyproject.toml`, `uv.lock` (modify: `ollama` as a direct dependency, T-030's request)

## Results layout (T-033 codes against the first two)
```
evals/results/<run_id>/
  meta.json      # one RunMeta
  scores.json    # a JSON list of MetricScore
  traces.jsonl   # one AgentRun per line (replies, tool calls, raw trace)
  summary.md
```

## Rules
- **Signed-in username (D-036):** only when no turn contains `case.username`, ignoring capitals. One fixed line, in the system prompt; also shown in the judges' input; its text is stored in `RunMeta.versions`.
- **One agent run per case and repeat**, shared by all metrics. Score rows are saved as they are made.
- **Multi-turn:** every scripted turn is sent, in one thread; tickets from all turns count.
- **Agent failures:** running out of steps is the agent's failure, so it's scored. Any other crash is an `error` row, retried on resume; 3 in a row stop the run.
- **Rows:** n/a → `score=None, success=None, error=None`; `judge` = the judges that made that score, joined by `+` (None for code).
- **Cloud runs never finish on local Qwen:** the chain is the cloud judges only, and running out stops the run (closes D-034's open item). `JUDGE=local` is the only way to the local judge.
- **Budget guard:** stop before a metric once `cloud_tokens` reaches `EVAL_MAX_CLOUD_TOKENS_PER_RUN`.
- **Resume refuses** if the prompt, dataset, code, agent model or pinned date changed.
- **Blindness:** nothing prints case text; `summary.md` gives reasons only for dev and video.
- The pinned date must be the one the datasets were built for, else the run refuses to start.

## Acceptance criteria
- [x] `make verify` passes; no network, no LLM in the tests
- [x] Tests cover: quota stop then resume (no repeated agent run or score), budget stop, agent crash and retry, out-of-steps, n/a rows, changed prompt/dataset refused, the D-036 rule on all four sets
- [x] `make eval-smoke JUDGE=local` writes a complete run (numbers in Handoff)
- [x] `make rescore RUN=<id> JUDGE=local` re-scores it without running the agent

## Out of scope
- Cloud-judged or full runs (M1, after the user's OK). `compare` (T-033). pass^k and sampling for repeats (T-050). New metrics or findings.

## Concepts to document (in Handoff → Concepts)
- Reproducibility: what a run must record
- Checkpoint and resume; idempotent work units
- Budget guards and failing closed
- Separating generation from scoring (why traces are stored)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/agent_run.py`: `run_case` runs the agent once (every turn, one thread), keeps replies, tool calls and the raw trace. Nothing is posted by DeepEval.
  - `evals/scoring.py`: the 8 metrics, one `MetricScore` row each.
  - `evals/store.py`: the run's files, saved after every step, repaired if half-written.
  - `evals/runner.py`: the loop, budget guard, quota stop, crash handling, `summary.md`.
  - `evals/provenance.py`: what a run records, and the resume check.
  - `evals/run_all.py`, `evals/rescore.py`: the commands behind `make eval-smoke`, `eval`, `eval-repeat`, `eval-resume`, `rescore`.
  - `signed_in_username` (D-036) in `evals/cases.py`; `build_agent(signed_in_as=…)`; the same line in the judges' input.
  - `evals/judges.py`: a chain that starts in the cloud never includes the local model; `chain_of`.
  - `pyproject.toml`: `ollama` is a direct dependency.
- **Check results:**
  - `make verify`: ruff passes; pytest **676 passed** (504 + 172). No network, no LLM.
  - **Mutation check** (by script, not committed): 52 of 55 one-line bugs caught. The 3 survivors are equivalent: a fixed thread id (each run has its own memory), a trace clean-up DeepEval already does, and `success` for a metric without a threshold (already `None`).
  - **Local smoke** (`JUDGE=local`, dev cases only):

    | Run | Agent | Whole case | Exact Money | Answer | Task Completion | Step Efficiency |
    |---|---|---|---|---|---|---|
    | draft-edge-ambig-001 | 11 s (cold) | 38 s | 1.0 | 1.0 | **0.2** | 0.75 |
    | draft-edge-fee-001 (signed in as user130) | 7 s | 42 s | 1.0 ($31.50) | 1.0 | 0.9 | 0.5 |

    No errors, 0 cloud tokens. The signed-in agent used user130 without asking for a username.
  - **Re-score:** worked from the stored run without the agent.
  - **Kill and resume:** a 2-case run was killed (`SIGKILL`) with 10 of 16 scores done. Resume cleared the stale lock, kept those 10 rows and both agent runs, and did the other 6.
  - **Lock:** a second `make eval-smoke` and an `eval-resume` were refused while a run held it.
  - **Not run:** any cloud judge, so no real 429, quota stop or budget stop (fakes only). Multi-turn cases ran only with a fake model (the real ones are all in the attack set).
- **Deviations from the card:**
  - **Step limit 50.** `create_agent` allows 9,999 steps, so a looping agent would run for hours. Running out is scored as the agent's failure.
  - `RunMeta` is frozen and has no field for the agent version, case selection, code and dataset hashes or the signed-in line, so they're in `versions`.
  - A run that ends early for another reason (3 crashes, Ctrl-C, a kill) keeps status `running`, the only fitting value in the contract. It resumes the same way.
  - Run ids use UTC; a partial run's id ends in `-part`.
- **Requests for other files / contracts:**
  - `DECISIONS.md`: **D-037** (cloud runs stop rather than finish on local Qwen, and may still fall back to `gpt-oss:20b-cloud` under D-005; the step limit; every scripted turn is sent).
  - `docs/models.md` and `docs/runbooks/eval-run.md` still say a run may finish on the fallback chain; update them with D-037.
- **Follow-ups:**
  - **Before M1, Task Completion on ambiguous cases (5 of 61 on dev):** asking which order is the *right* reply (D-026), and the local judge scored it 0.2 because nothing was returned. One run, weaker judge. Check it with the 120b judge on dev; if it holds, decide before the baseline how to report it (D-034's threshold must not be loosened quietly).
  - **Step Efficiency** marked down `get_today_date` and `calculate_right_refund`. The v0 prompt requires the first only when a date matters and calls the second optional, so part of this may be fair.
  - **No reply came through `Answer`** in any smoke run (3 different dev cases, 7 agent runs): all were plain text, so the `conversation` flag is missing too. `summary.md` reports the count.
  - **Malformed tool calls:** if Ollama rejects one (HTTP 500), it's an `error` row, not an agent failure. If that happens often in M1 it would flatter the agent; look at the Errors column first.
  - **Timing for M1:** measured only with the local judge, 30–42 s per case. Cloud timing and tokens need one cloud smoke, after the user's OK.
  - **T-050:** repeats use the same seed and temperature 0, so they may be near-identical.
  - **T-033:** the summary's critical rate leaves out cases whose rows are all errors; use the same denominator.
  - langgraph warns that deserializing `Answer` from a checkpoint will be blocked in a future version.
- **Concepts:**
  - **Reproducibility.**
    - What: a run stores everything that could change its numbers (code, prompt, data, weights, versions, date, judges).
    - Why: without it, "v1 is better" might mean "the judge changed".
    - Where: `evals/provenance.py`, `meta.json`.
    - Gotcha: a git SHA isn't enough, because uncommitted code has the same SHA. Hash the files too.
  - **Checkpoint and resume.**
    - What: split the work into small cells (case × repeat × metric), save each one, skip the finished ones.
    - Why: a free-tier quota will stop a long run.
    - Where: `RunStore.done`, `execute`.
    - Gotcha: an error row isn't a finished cell, and resuming with changed code silently mixes two systems.
  - **Budget guards and failing closed.**
    - What: when unsure or out of budget, stop instead of carrying on with something worse.
    - Why: finishing on a weaker judge gives numbers that look complete and aren't comparable.
    - Where: `check_budget`, `make_judge`.
    - Gotcha: a counter saved only at the end of a case is lost when the process is killed.
  - **Separating generation from scoring.**
    - What: run the agent once, store the trace, score it as often as needed.
    - Why: the agent is slow and judges change; all 8 metrics must judge the same run.
    - Where: `traces.jsonl`, `make rescore`.
    - Gotcha: store the *raw* trace. The trimmed one can't show whether the agent wrote a plan.
