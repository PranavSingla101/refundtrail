# Task board

Only the **coordinator** edits this file. Statuses: `draft` → `ready` (card written, worktree made) → `in-progress` → `review` (worker handed back) → `merged` · or `blocked`.

| Card | Title | Phase | Tool | Status | Branch / worktree | Notes |
|---|---|---|---|---|---|---|
| T-000 | Scaffold project + first push | 0 | Claude (coordinator) | merged | main | committed S0; ⚠️ push approval |
| T-001 | Store data from approved policy | 0 | Claude Code worker (Ghostty) | in-progress | `task/T-002` · `../refundtrail-wt/T-002` | S1: same branch, after T-002 (D-024) |
| T-002 | Contracts (frozen after merge) | 0 | Claude Code worker (Ghostty) | in-progress | `task/T-002` · `../refundtrail-wt/T-002` | S1: coordinator reviews before freezing |
| T-003 | Test script on the risky chain | 0 | Claude (coordinator) | merged | `spikes/` on main | S0 · all 3 judges work (20b needs the wrapper, D-023) |
| T-010 | config + clock + tests | 1 | OpenCode (cloud) | draft | — | |
| T-011 | Tools v0 (video-faithful) | 1 | Claude | draft | — | |
| T-012 | Prompt v0 + agent + CLI | 1 | Claude | draft | — | |
| T-013 | Unit tests for tools v0 | 1 | OpenCode (cloud) | draft | — | |
| T-014 | understanding_metrics toy examples | 1 | Antigravity (`agy`) | draft | — | |
| T-022 | Attack + edge-case scenario drafts | 2 | Antigravity (`agy`, Ghostty) | in-progress | `task/T-022` · `../refundtrail-wt/T-022` | pulled forward to S1; drafts only, no expected answers |

Later cards (T-020…T-055) are listed in `PLAN.md`; they get added here when written.
