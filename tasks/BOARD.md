# Task board

Only the **coordinator** edits this file. Statuses: `draft` → `ready` (card written, worktree made) → `in-progress` → `review` (worker handed back) → `merged` · or `blocked`.

| Card | Title | Phase | Tool | Status | Branch / worktree | Notes |
|---|---|---|---|---|---|---|
| T-000 | Scaffold project + first push | 0 | Claude (coordinator) | merged | main | committed S0; ⚠️ push approval |
| T-001 | Store data from approved policy | 0 | Claude Code worker (Ghostty) | merged | `task/T-002` | S1 · 25 customers; coverage gap accepted (D-025) |
| T-002 | Contracts (frozen after merge) | 0 | Claude Code worker (Ghostty) | merged | `task/T-002` | S1 · **FROZEN** + invariants (D-025) |
| T-003 | Test script on the risky chain | 0 | Claude (coordinator) | merged | `spikes/` on main | S0 · all 3 judges work (20b needs the wrapper, D-023) |
| T-010 | config + clock + tests | 1 | Claude Code worker | merged | `task/T-010` | S2 · Settings + pinned clock, 29 tests (82 total) |
| T-011 | Tools v0 (video-faithful) | 1 | Claude (coordinator) | merged | `task/T-011` | S2 · 4 tools, no policy code; user123 book+pen = $30.00 |
| T-012 | Prompt v0 (our policy, prompt-only) + agent + CLI | 1 | Claude (coordinator) | merged | `task/T-012` | S2 · `make chat` works; user126 wrongly ticketed $63 (baseline); Answer often unstructured |
| T-013 | Unit tests for tools v0 | 1 | Claude (coordinator) | merged | `task/T-013` | S2 · 46 tests, 7 `test_flaw_*`; 152 total |
| T-014 | understanding_metrics toy examples | 1 | Claude Code worker | merged | `task/T-014` | S2 · 7 scripts, good > bad on all; 6 findings for T-030–T-050 |
| T-020 | Oracle: correct refund from the policy | 2 | Claude (coordinator) | merged | `task/T-020` | S3 · 61 hand-computed tests; 14/14 mutants caught; D-031 |
| T-021 | Scenario generator: dev / held-out / attack sets | 2 | Claude (coordinator) | merged | `task/T-021` | S3 · dev 61 · held-out 63 · attack 40; D-032 |
| T-022 | Attack + edge-case scenario drafts | 2 | Antigravity (`agy`, Ghostty) | merged | `task/T-022` | S1 · 78 drafts (40 attack, 19 dev, 19 held-out); 3 ambiguities → D-026 |
| T-024 | Port the video's 7 goldens as a "video" set | 2 | Claude (coordinator) | merged | `task/T-024` | S3 · 7 cases; oracle agrees with all 7 video outcomes |
| T-023 | Severity taxonomy + exact-money metric | 2 | Claude (coordinator) | merged | `task/T-023` | S4 · 8 money findings, 10/10 mutants caught; v0 $63 overpay = critical; D-033 |
| T-030 | Judge factory + 4 trace metrics | 3 | Claude (coordinator) | merged | `task/T-030` | S5 · 70 tests (351 total), 20/21 mutants caught (1 equivalent); local judge smoke only, no cloud run yet; D-034 |
| T-031 | The 3 reference metrics | 3 | Claude (coordinator) | merged | `task/T-031` | S5 · 153 tests (504 total), 27/27 mutants caught; local judge only, no cloud run yet; D-035 · missing usernames settled: signed-in username (D-036), built in T-032 |
| T-032 | `run_all`: runner, results store, resume | 3 | Claude (coordinator) | merged | `task/T-032` | S5 · 172 tests (676 total), 52/55 mutants caught (3 equivalent); signed-in username (D-036); local judge only, no cloud run yet; D-037 · Task Completion on "which order?" replies: see T-034 |
| T-034 | Local Gemma judge, two-phase runs, no unpaid cloud calls | 3 | Claude (coordinator) | merged | `task/T-034` | S5 · 31 tests (707 total), 32/32 mutants caught after one added test; 3-case real run, never both models loaded; D-038 · Task Completion on "which order?" replies settled: n/a (D-039, T-035) |
| T-035 | Task Completion n/a when the right reply only asks "which order?" | 3 | Claude (coordinator) | merged | `task/T-035` | S5 · 24 tests (731 total), 8/8 mutants caught; 2 affected dev cases run for real; D-039 |
| T-033 | `compare` report | 3 | Claude (coordinator) | merged | `task/T-033` | S5 · 69 tests (800 total), 48/48 mutants caught after three added tests; not run on real runs yet (none exist); D-040 |
| T-041 | v1 round B: code-enforced policy | 4 | Claude Code worker (fresh session, D-031) | merged | `task/T-041` | S6 · 1,705 new tests (2,515 total); engine = oracle on 1,534 comparisons, first run; v0 unchanged (snapshot); 2 v1 smoke runs, 0 errors; D-042 |
| T-045 | v1 round C: issue on an explicit request, ticket exactly the quote | 4 | Claude Code worker (fresh session) | merged | `task/T-045` | S6 · tickets name a `quote_id`, no items; prompt issues in the same turn; 28 new tests (2,543 total); 4 dev smoke cases right, incl. no ticket on a question; D-043 |
| T-046 | Eval-side fixes before comparing v0 and v1 | 4 | Claude Code worker (fresh session) | merged | `task/T-046` | S6 · 6 scoring gaps from PROGRESS; offline before/after on both dev runs |
| T-044 | SQLite ticket store, idempotent across sessions | 4 | Claude Code worker (fresh session) | merged | `task/T-044` | S6 · owns `tools/v1.py` + new `ticket_store.py`; default stays in-memory |
| T-043 | Human approval before a v1 ticket | 4 | Claude Code worker (fresh session) | merged | `task/T-043` | S6 · owns `agent.py`, `cli.py`, `evals/agent_run.py`; evals auto-approve |
| T-054 | GitHub Actions: `make verify` on push | 5 | Claude Code worker | merged | `task/T-054` | S6 (pulled forward) · no push until the user's OK |
| T-047 | v1 round D: request vs question by sentence form | 4 | Claude Code worker (fresh session) | merged | `task/T-047` | S6 · from the analyst on `dev-v1-20261210-172942`: all 4 money failures; owns `prompts/v1.md` only |
| T-056 | Slim runs: case subsets and a no-judge mode | 5 | Antigravity worker (`task/T-056`) | merged | `task/T-056` | S7 · D-048; `--cases`, `--failed-from`, `--no-judge` (`CODE_METRICS` only); 15 new tests |
| T-042 | Experiment: prompt-only (v0) vs code-enforced (v1) on attack | 4 | Antigravity (coordinator) | merged | `main` | S7 · D-048; attack critical 22% (9/40) → 2% (1/40), Exact Money 65% → 92%; report in `docs/T-042-attack-report.md` |
| T-050 | Repeats (N=3), pass^k in summary, paired comparison, repeat flags | 5 | Antigravity worker (`task/T-050`) | merged | `task/T-050` | S7 · D-048, D-050; per-repeat seed, summary `pass^k`, paired McNemar, `eval-repeat` flags |
| T-057 | M2 review cleanup (R2–R8) | 5 | Antigravity worker (`task/T-057`) | merged | `task/T-057` | S7 · D-049, D-051; `signed_in_as` v1 tool binding, `Tool Correctness` & per-line `review_skipped`, trace output, `COMMIT` rollback, `cli.py` cleanup |
| T-051 | Multi-turn evals (scripted + DeepEval conversational / simulator) | 5 | Antigravity worker (`task/T-051`) | merged | `task/T-051` | S7 · `evals/multiturn.py`, 10-case `multiturn_dev.jsonl`, 4 DeepEval conversational metrics + `ConversationSimulator` |
| T-053 | Streamlit demo (chat, live tool trace, Approve button) | 5 | Antigravity worker (`task/T-053`) | merged | `task/T-053` | S7 · `app/demo_core.py`, `app/streamlit_app.py` (`make demo`), `streamlit==1.68.0`, 8 tests incl. `AppTest` |
| T-052 | Judge calibration: 30-case labelling sheet & agreement scorer | 5 | Antigravity worker (`task/T-052`) | merged | `task/T-052` | S7 · `evals/calibrate.py`, 30-case blind dev sheet (`CAL-01`..`CAL-30`) ready for user labelling |
| T-058 | Tell the conversational metrics the store policy | 5 | Claude (coordinator) | merged | `task/T-058` | S8 · D-052, D-053; 12 bad conversations, 17/17 checks caught; Completeness fixed, Knowledge Retention and Role Adherence observe-only |
| T-059 | v1 finishes open requests and checks its own claims | 5 | Claude (coordinator) | merged | `task/T-059` | S8 · D-054, D-055; dev 61/61, multi-turn 10/10 Exact Money; code checks for false ticket claims and lost damage claims |
| T-060 | v1 looks up only a username the customer wrote | 5 | Claude (coordinator) | merged | `task/T-060` | S9 · D-056; 16 of 16 made-up lookups refused; dev 61/61, multi-turn 10/10 Exact Money |
| T-061 | v1 refunds only items the customer asked for | 5 | Claude (coordinator) | merged | `task/T-061` | S9 · D-057; 7 of 8 unseen conversations right (5 before); dev 61/61, multi-turn 10/10 Exact Money |
| T-062 | v1 accepts usual username spellings, ignores self-caused damage | 5 | Claude (coordinator) | merged | `task/T-062` | S9 · D-058; 9 of 10 unseen conversations right (4 before); dev 61/61, multi-turn 10/10 Exact Money |
| T-055 | README, eval card and results charts | 5 | Claude (coordinator) | merged | `task/T-055` | S10 · README, eval card, `make charts`; R10 done; GIF left to the user |
| T-063 | M3 review fixes: item check, damage claims, usernames | 5 | Claude (coordinator) | merged | `task/T-063` | S10 · D-059; review findings 1–4; dev 61/61 Exact Money (no judge) |
| T-064 | Item check: missing quotes and two-word names | 5 | Claude (coordinator) | merged | `task/T-064` | S10 · D-060; dev 61/61 Exact Money (no judge) |
| T-065 | Small fixes: ticket status, declined tickets, chat default, model setup, README | post-1.0 | Claude (coordinator) | merged | `task/T-065` | D-061 |
| T-066 | Ablation: tuned v0 prompt, v1 without its checks | post-1.0 | Claude (coordinator) | merged | `task/T-066` | D-062; `docs/T-066-ablation.md` |
| T-067 | Fresh conversations to test v1's four checks | post-1.0 | Claude (coordinator) | merged | `task/T-067` | D-063; `docs/T-067-fresh-conversations.md` |
| T-068 | No damage claim for items that broke after use | post-1.0 | Claude (coordinator) | merged | `task/T-068` | D-064; `docs/T-068-broke-after-use.md` |
| T-069 | A quote carries the quantity the customer asked for | post-1.0 | Claude (coordinator) | in-progress | `task/T-069` | D-065; waiting for the local model |

Later cards (T-020…T-055) are listed in `PLAN.md`; they get added here when written.
