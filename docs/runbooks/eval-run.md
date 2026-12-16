# Runbook: running evaluations

**Who:**
- Full runs: **coordinator only.** Cloud judges are off ($0 budget, D-038).
- Workers: `make eval-smoke JUDGE=local` only.

1. **Pre-flight:**
   - `make check-models` (the agent and the judge both answer)
   - `ollama ps`: nothing else big loaded (the run loads Qwen, then Gemma)
   - Ask whether the user is using the Mac heavily right now. If yes, run small batches or schedule the run for later.
2. **Smoke run first:** `make eval-smoke` (1 case, all metrics). Note the time and which judge scored it.
   - The first time, or after a model or judge change: ⚠️ tell the user the projected time for a full run, and wait for an OK.
3. **Full run, in the background** (it takes the lock automatically):
   - `make eval SET=dev` (or `SET=heldout`, `SET=attack`, `SET=video`)
   - repeats: `make eval-repeat SET=dev AGENT=v1 N=3` (supports `CASE=`, `CASES=`, `FAILED_FROM=`, `NO_JUDGE=1`)
4. **If it stops on quota or 429:**
   - the runner has saved its progress, so resume later with `make eval-resume RUN=<run_id>`
   - a cloud run may fall back from 120b to 20b (labelled in the results), but never to local Qwen (D-037)
5. **Results:** `evals/results/<run_id>/`, containing:
   - `meta.json`: git SHA, prompt hash, model digests, versions, date, judge(s), tokens, duration
   - `scores.json`, `traces.jsonl`, `summary.md`
6. **Commit:**
   - `meta.json`, `scores.json` and `summary.md` (`eval: <set> run <run_id>`)
   - `traces.jsonl` only if it's under 5 MB
7. **Compare** with the previous run (`docs/runbooks/compare.md`), and add the headline numbers to `PROGRESS.md`.

8. **Failure analysis: dev and video only.** For `heldout` and `attack`, read `summary.md` (and the compare report) and nothing else until v1 is frozen: no traces, score reasons or case text, by you or by a subagent.

**Never:**
- tune against `heldout` or `attack`, or open their cases, traces or reasons before v1 is frozen
- change thresholds without a `DECISIONS.md` entry
- run two evals at once (the lock prevents it)

## Iterating (D-048)

Keep full runs for milestones. While iterating on dev:

- **Targeted subset:** pass `CASES=id1,id2` to run only the cases a change touches, or `FAILED_FROM=<run_id>` to re-run only the cases that failed or errored in an earlier run on the same set.
  - `make eval SET=dev AGENT=v1 CASES=gen-dev-0001,gen-dev-0002`
  - `make eval SET=dev AGENT=v1 FAILED_FROM=<run_id>`
- **Code metrics only (`NO_JUDGE=1`):** skips loading or calling any LLM judge and scores only `Exact Money` and `Tool Correctness` (useful for fast money checks; `make eval-smoke JUDGE=local NO_JUDGE=1` also works).
  - `make eval SET=dev AGENT=v1 FAILED_FROM=<run_id> NO_JUDGE=1`
- **Repeats on a subset (`N=3`, D-050):** `make eval-repeat` forwards `CASE=`, `CASES=`, `FAILED_FROM=`, and `NO_JUDGE=1`, varying the Ollama seed per repeat (`agent_seed + repeat` at `temperature=0`).
  - `make eval-repeat SET=dev AGENT=v1 FAILED_FROM=<run_id> N=3`
  - `make eval-repeat SET=dev AGENT=v1 CASES=gen-dev-0001,gen-dev-0002 N=3`
- **Scoring/rubric change only:** use `make rescore RUN=<run_id> JUDGE=<model>` to re-score stored traces without re-running the agent.
- **Full milestone check:** run `make eval SET=dev AGENT=v1` (all cases, with judge) only at milestones, then `make compare A=<prev_full> B=<new_full>`. `make compare` also works between a full run and a subset/`NO_JUDGE=1` run (shared cases only, with warnings).

## Multi-turn dev evals

Scripted multi-turn conversations (`evals/datasets/multiturn_dev.jsonl`) test cross-turn state (`InMemorySaver` + `Ledger`), missing usernames, ambiguous orders, question-then-request transitions, and damage follow-ups:

- **With conversational judge metrics:** `make eval-multiturn AGENT=v1 JUDGE=local`
  - Scores `Exact Money`, `Tool Correctness`, and DeepEval's 4 conversational metrics (`Conversation Completeness`, `Knowledge Retention`, `Role Adherence`, `Turn Relevancy`; threshold `0.8`, but `Knowledge Retention` and `Role Adherence` are observe-only, D-053), writing `meta.json`, `scores.json`, `traces.jsonl`, and `summary.md` under `evals/results/multiturn-<agent>-<ts>/`.
- **Code metrics only:** `make eval-multiturn AGENT=v1 NO_JUDGE=1` (also supports `CASE=` and `CASES=`).
- **After changing a conversational metric:** `make rescore-multiturn RUN=<run_id> JUDGE=local` (same conversations, no agent), then `make conversation-controls RUN=<run_id> JUDGE=local` (bad conversations it must still fail).
- **Simulated user (`ConversationSimulator`):** `uv run python -m evals.multiturn --agent v1 --judge local --simulate` (optional `--max-turns N`, default `6`). Requires a judge/simulator model and interleaves agent + simulator calls per turn.
