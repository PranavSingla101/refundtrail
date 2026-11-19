# Task board

Only the **coordinator** edits this file. Statuses: `draft` → `ready` (card written, worktree made) → `in-progress` → `review` (worker handed back) → `merged` · or `blocked`.

| Card | Title | Phase | Tool | Status | Branch / worktree | Notes |
|---|---|---|---|---|---|---|
| T-000 | Scaffold project + first push | 0 | Claude (coordinator) | merged | main | committed S0; ⚠️ push approval |
| T-001 | Store data from approved policy | 0 | Claude Code worker (Ghostty) | merged | `task/T-002` | S1 · 25 customers; coverage gap accepted (D-025) |
| T-002 | Contracts (frozen after merge) | 0 | Claude Code worker (Ghostty) | merged | `task/T-002` | S1 · **FROZEN** + invariants (D-025) |
| T-003 | Test script on the risky chain | 0 | Claude (coordinator) | merged | `spikes/` on main | S0 · all 3 judges work (20b needs the wrapper, D-023) |
| T-010 | config + clock + tests | 1 | Claude Code worker | in-progress | `task/T-010` · `../refundtrail-wt/T-010` | S2, start first |
| T-011 | Tools v0 (video-faithful) | 1 | Claude (coordinator) | draft | — | card written; after T-010 |
| T-012 | Prompt v0 (our policy, prompt-only) + agent + CLI | 1 | Claude (coordinator) | draft | — | card written; after T-011 (D-027) |
| T-013 | Unit tests for tools v0 | 1 | Claude Code worker | draft | — | card written; after T-011 |
| T-014 | understanding_metrics toy examples | 1 | Claude Code worker | in-progress | `task/T-014` · `../refundtrail-wt/T-014` | S2, start first; local judge only; switched from `agy` (D-029) |
| T-022 | Attack + edge-case scenario drafts | 2 | Antigravity (`agy`, Ghostty) | merged | `task/T-022` | S1 · 78 drafts (40 attack, 19 dev, 19 held-out); 3 ambiguities → D-026 |

Later cards (T-020…T-055) are listed in `PLAN.md`; they get added here when written.
