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
