# GEMINI.md

This repo's rules for all AI tools are in **[AGENTS.md](AGENTS.md)**; read and follow it before doing anything.

You're most likely a **worker**. Your job is one task card: `tasks/T-XXX-*.md`. Follow `docs/runbooks/worker-start.md`.

Antigravity-specific notes:
- Run in a mode that asks before edits and commands. Never use `--dangerously-skip-permissions`.
- Work only inside your task worktree (`../refundtrail-wt/T-XXX`).
- Use `make` commands for everything (see AGENTS.md).

## If you're the coordinator (from S7, 2026-12-11)
The user moved the coordinator role from Claude Code to Antigravity. Claude Code's skills (`.claude/skills/`) are thin wrappers around `docs/runbooks/`, so follow the runbooks directly:

| Job | Runbook |
|---|---|
| Start of a sitting | read `PROGRESS.md` (top entry), `tasks/BOARD.md`, `PLAN.md` |
| Assign a card | fill `tasks/_TEMPLATE.md`, set it `ready` on BOARD, `make task T=T-XXX`, give the user the prompt from `docs/runbooks/worker-start.md` |
| Merge a card | `docs/runbooks/coordinator-merge.md` |
| Eval runs | `docs/runbooks/eval-run.md`: always through `make` (takes the lock), in the background, low concurrency. Follow D-048: subsets while iterating, full dev only at milestones, `make rescore` when only scoring changed |
| Compare runs | `docs/runbooks/compare.md` |
| Milestone review | `docs/runbooks/review.md` |
| End of sitting | `docs/runbooks/wrap-up.md` |

- Same hard rules as AGENTS.md: no `.env`, no auto-approve or Turbo modes, ask the user before every `git push`, never tune on held-out or attack, pinned date.
- For held-out and attack runs, read only `summary.md` and the compare report.
