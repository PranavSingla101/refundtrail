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
- [ ] `make verify` passes; no network, no LLM in the tests
- [ ] Tests cover: quota stop then resume (no repeated agent run or score), budget stop, agent crash and retry, out-of-steps, n/a rows, changed prompt/dataset refused, the D-036 rule on all four sets
- [ ] `make eval-smoke JUDGE=local` writes a complete run (numbers in Handoff)
- [ ] `make rescore RUN=<id> JUDGE=local` re-scores it without running the agent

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
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
