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
   - repeats: `make eval-repeat SET=heldout N=3`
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
