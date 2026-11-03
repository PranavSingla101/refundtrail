# PROGRESS

The latest state is on top. Every session reads this first. The coordinator adds an entry at the end of each sitting (see `docs/runbooks/wrap-up.md`).

Entry format:
```
## YYYY-MM-DD · S<n> · <one-line summary>
- Done: cards merged (T-…), what now works
- Scores: latest run_id + headline numbers (or "no eval yet")
- Open issues / blockers:
- Waiting on user (⚠️):
- Next sitting: cards to start, in which tools
```

---

## 2026-11-03 · S0 · Scaffold, policy approved, risky chain proven
- **Done:**
  - **T-000** merged: git + uv package (`src/refundtrail`, Python 3.12), deps pinned in `uv.lock`, ruff + pytest, git hook enabled (it blocks private files; tested on a dummy file in a throwaway repo). `make verify` green.
  - **T-003** merged: `spikes/chain_spike.py` proves `create_agent` + ChatOllama → DeepEval `CallbackHandler` trace → TaskCompletion + GEval with all 3 judges. Confirmed settings in `docs/models.md` and `spikes/README.md`.
  - **Policy APPROVED** (D-019), with §3a clarifications and sample users `user152`–`user154`.
  - Harness fixes: `new_task.sh` let untracked cards through; 7 goldens, not 8; the Ollama context-size reload warning; tools set to agy CLI + OpenCode on a cloud model (D-022); `KICKOFF-PROMPT.md` and `SETUP-GUIDE.md` are now private (gitignored).
  - Cards written for S1: **T-002** (contracts) and **T-001** (store data, built on the contracts), in that order (D-021).
- **Scores:** no eval yet. Spike only (1 trivial case): TaskCompletion 0.96–1.0 and GEval 1.0 for every judge.
- **Open issues:**
  - `gpt-oss:20b-cloud` ignores the JSON schema; it works only through our fence-stripping wrapper (D-023, built for real in T-030).
  - DeepEval's Ollama retries don't handle 429s → T-030.
  - The `Answer` structured output shows up as a tool call → filter it in T-031/T-032.
  - D-018 (oracle vs v1 engine independence) is still open; decide in T-020.
- **Waiting on user (⚠️):**
  - Ollama free-tier limits for `docs/models.md` → "Your account" (per-session / weekly / monthly, concurrency).
  - Which cloud model OpenCode uses (`docs/models.md` → "Your tools").
  - Approve the first push (2 commits + this wrap-up).
- **Next sitting (S1):** coordinator does T-002, then T-001 (Claude Code, in worktrees via `make task`). No parallel workers in S1.

## 2026-11-03 · Pre-S0 · Harness set up (no code yet)
- **Done:**
  - the harness files: rulebooks, plan, cards, runbooks, Makefile, scripts, git hook, Claude settings, subagents and skills
  - the GitHub repo `PranavSingla101/refundtrail` (private, empty)
  - local Qwen tool calls, plus `gpt-oss:20b-cloud` and `gpt-oss:120b-cloud` judge JSON, all tested OK (`make check-models` passes)
  - harness tested in a throwaway copy: the git hook blocks private files and keys, worktrees get their own branch plus an `.env` link, the eval lock is shared across worktrees
  - `agy` 1.4.12 tested headless
- **Scores:** no eval yet.
- **Open issues:**
  - The Ollama free-tier limits are unknown; fill them in under `docs/models.md` → "Your account".
  - It's unconfirmed which rules file Antigravity reads (`GEMINI.md` and `AGENTS.md` both exist).
- **Waiting on user (⚠️):** approve `docs/store-policy.md`; record the free-tier limits; say how OpenCode and Antigravity will be used (`docs/models.md`).
- **Next sitting (S0):** the coordinator does T-000 (scaffold + first push) and T-003 (the test script). Not git-initialized yet.
