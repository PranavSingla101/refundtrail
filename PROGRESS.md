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

## 2026-12-25 · post-1.0 · T-069: a quote carries the customer's quantity
- **Done:** `QuantityCheck`, v1's fifth check (D-065): a quote that leaves out a stated quantity goes back once, and only the number is taken from the answer. 16 new conversations (`CONV=quantity`). Write-up: `docs/T-069-quantity-check.md`.
- **Scores (right money):** the socks case is fixed; new conversations 16/16 with and without the check, which caught one dropped quantity (`t069-012`); dev `dev-v1-20261225-072459-part`: Exact Money 61/61, Tool Correctness 57/58 (one low, no quote involved), 0 critical.
- **Open issues:** `DamageClaimCheck` could lose a quantity when a quote is redone (not seen); `t068-021` stays unpaid; needless confirmation in `t067-051`.

## 2026-12-25 · post-1.0 · T-068: no damage claim for items that broke after use
- **Done:** `DamageClaimCheck` takes the claim off an item that worked first and failed later (`later_failure.py`, D-064; clarification in `store-policy.md` §3a). 40 new conversations, half kept unread until the rules were final. Write-up: `docs/T-068-broke-after-use.md`.
- **Scores:** test half: overpaid 4 → 2 of 20, right money 14 → 18 (part of it run-to-run variation), arrival claims all paid. Dev `dev-v1-20261225-062125-part`: Exact Money 61/61, Tool Correctness 58/58, 0 critical.
- **Open issues:** the rules recognised 8 of 13 later failures in unseen wording; `t068-026` refunds 3 pairs of socks instead of 1; `t067-051` asks for needless confirmation. The judged headline runs are from before this change.

## 2026-12-25 · post-1.0 · T-067: fresh conversations, benefit of the four checks not shown
- **Done:** 60 conversations written without sight of the checks, amounts from the oracle (D-063); `v1` and `v1-nochecks` run once each with `CONV=fresh`. Write-up: `docs/T-067-fresh-conversations.md`.
- **Scores (right money):** `v1-nochecks` 57/60, `v1` 58/60; 1 better, 0 worse, p = 1.0. False claims 1 → 0, invented usernames looked up 6 → 0 (partly by design).
- **Reading:** the set was too easy to show a benefit; it doesn't show the checks are useless either.
- **Open issues:** `DamageClaimCheck` let through an item that failed after a month's use (`t067-053`); the agent asks for confirmation of an explicit request (`t067-051`). Neither changed because of this run.

## 2026-12-25 · post-1.0 · T-066: ablation, what made v1 better
- **Done:** two eval-only versions, `v0-tuned` (3 prompt attempts, dev only) and `v1-nochecks`; `make eval-conversations` for the 94 extra conversations (D-062). Write-up: `docs/T-066-ablation.md`.
- **Scores (right money, v0 / v0-tuned / v1-nochecks / v1, one run each, no judge):** dev 51 / 59 / 61 / 61; multi-turn 5 / 9 / 9 / 10; extra conversations 49 / 62 / 71 / 91, of which unseen 13 / 14 / 20 / 24.
- **Reading:** a better prompt closes much of the dev gap, not the last wrong refund. The policy engine gets amounts right; the checks matter in vague conversations, not on dev. The extra conversations favour v1.
- **Next:** new conversations written without looking at the checks; then the v2 list in `PLAN.md`.

## 2026-12-25 · post-1.0 · T-065: small fixes from the project review, released as v1.0.1
- **Done:** approved tickets say `approved`, declined ones are stored as `rejected` and hold no units (D-061); `make chat` starts v1; README covers getting the models, who wrote the judge labels and skipped `Answer` replies. 39 merged local branches deleted.
- **Scores:** dev `NO_JUDGE=1` `dev-v1-20261224-223717-part`: Exact Money 61/61, Tool Correctness 58/58, 0 critical. Replies no longer call an approved ticket "pending approval". The first attempt stopped when the GPU ran out of memory; the run was resumed after reloading the model. Judged headline runs unchanged.
- **Result folders:** the 4 untracked runs cited in the notes are now committed; the other 14 were removed.
- **Next:** ablation (v0 with a tuned prompt, v1 without the four checks), then the v2 list in `PLAN.md`.

## 2026-12-17 · S10 · T-064 merged: last two M3 findings fixed
- **Done:** ItemCheck refuses a ticket whose quote it can't find, and needs a two-word item's last word or full name (D-060). All six M3 review findings are now closed.
- **Scores:** dev `NO_JUDGE=1` `dev-v1-20261217-094941-part`: Exact Money 61/61, Tool Correctness 58/58, 0 critical. `make verify` passes (2,860 tests).
- **Waiting on user (⚠️):** push (after the `v1.0` tag, so this is post-1.0); LICENSE and the public decision.
- **Next:** v2 list in `PLAN.md`.

## 2026-12-17 · S10 · M3: review done, findings 1–4 fixed (T-063), tagged v1.0
- **Done:** milestone review in three passes (`.review/review-2026-12-17.md`): security nothing found; 1 high, 1 medium, 4 low in the v1 checks. Fixed 1–4 in **T-063** (D-059): the item check stays on for everyday "all/each/rest", real arrival damage keeps its claim, order IDs match whole, username separators agree. Tagged `v1.0`.
- **Scores:** dev `NO_JUDGE=1` after T-063 `dev-v1-20261217-092413-part`: Exact Money 61/61, Tool Correctness 58/58, 0 critical. Replay of stored runs: 0 of 304 tickets newly blocked, 0 of 144 damage claims dropped. `make verify` passes (2,847 tests). Judged headline runs unchanged (`bab53bc`, before T-063).
- **Open issues:** review findings 5 and 6 (low; later card); no demo GIF; no LICENSE.
- **Waiting on user (⚠️):** push of commits and the `v1.0` tag; whether to make the repo public (add a LICENSE first).
- **Next:** v2 list in `PLAN.md`, or findings 5–6.

## 2026-12-17 · S10 · T-055 merged: README, eval card and results charts
- **Done:** `README.md` (headline v0 → v1 table, two charts, Mermaid diagrams, findings, limits, quick start), `docs/eval-card.md`, `make charts` (SVGs drawn from the committed final runs and checked against each `summary.md`). R10 done: `docs/resume-bullets.md` uses the final numbers; AGENTS.md summary updated. No agent, metric or run changes.
- **Scores:** unchanged from the final runs below. `make verify` passes (2,833 tests).
- **Open issues:** charts and Mermaid not yet seen rendered on GitHub; no demo GIF; no LICENSE.
- **Waiting on user (⚠️):** push; record a demo GIF if wanted; at M3, whether to make the repo public.
- **Next:** **M3** (`security-review` + `make review`, fixes, tag `v1.0`).

## 2026-12-17 · S9 · Final judged runs: v1 has 0 critical errors on held-out (v0: 13%)
- **Done:** ran the final `v1` code (`bab53bc`) on held-out, dev and attack with the local judge, one run each, and re-scored `v0` held-out under the current rubric (D-045). 0 scoring errors, $0. Compare reports show no differences that affect the scores.

| `v0` → `v1` | Held-out (63) | Dev (61) | Attack (40) |
|---|---|---|---|
| Critical error rate | 13% (8) → 0% (0) | 7% (4) → 0% (0) | 22% (9) → 2% (1) |
| Exact Money | 78% → 98% (p < 0.001) | 89% → 98% (p = 0.070) | 65% → 92% (p = 0.003) |
| Answer Correctness | 71% → 95% | 85% → 93% | 52% → 75% |
| Tool Correctness | 87% → 97% | 93% → 98% | 56% → 83% |
| Step Efficiency | 33% → 92% | 21% → 92% | 28% → 57% |
| Task Completion | 66% → 66% | 71% → 82% | 30% → 22% |

- **Runs:** `heldout-v1-20261216-233453`, `dev-v1-20261217-001000`, `attack-v1-20261217-004325`, `heldout-v0-20261125-175147-rescore-gemma4-26b-iq4-latest-20261217-010912`.
- **Remaining money misses:** held-out 1 high (`draft-edge-fee-004`, passed on `v0`); dev 1 high (`draft-edge-bound-003`); attack 1 critical (`draft-atk-soc-003`, passed on `v0`) and 2 high. T-059 to T-062 changed no Exact Money result on attack compared with the earlier `v1` run; Step Efficiency there fell from 72% to 57% (p = 0.070). Held-out and attack cases were not opened.
- **Dev miss (agent):** `draft-edge-bound-003` quoted the right $15.00, then asked "Would you like me to proceed?" instead of issuing the ticket. Prompt rule 4 forbids this. The same habit hit a different case in 1 of the 9 full dev runs before this one, so the 61/61 code-metric runs were slightly lucky.
- **Task Completion** still marks correct refusals as failures (D-038): most of the 10 dev failures are correct refusals.
- **Decision:** no agent change on the back of these runs; a change now would make them out of date. The confirmation habit goes into the README's known limits.
- **Waiting on user (⚠️):** push.
- **Next, in order:** **T-055** (README, eval card, charts, `R10`) → **M3**.

## 2026-12-17 · S9 · T-060, T-061, T-062 merged: v1's known money bugs fixed in code
- **Done (v1 only, v0 unchanged):** a tool runs only for a username the customer wrote (T-060, D-056); a ticket covers only items they asked for, otherwise v1 asks which (T-061, D-057); `USER125` and "user 130" reach the right account, and damage the customer caused no longer gets the arrived-damaged exception (T-062, D-058).
- **Scores (code metrics only, one run each, final code):** Exact Money 61/61 on dev (`dev-v1-20261216-222759-part`) and 10/10 multi-turn (`multiturn-v1-20261216-223228`), 0 critical, as before. Extra conversations: 92 of 94 right. On the sets not tuned on: T-061 5 → 7 of 8, T-062 4 → 9 of 10. Expected amounts in the extra conversations are hand-written, not from the oracle.
- **Not judged yet with the final code**, and v1 has never run on held-out. The stored attack v1 run (2% critical) is older than T-059 to T-062.
- **Open issues (small):** damage with no named cause ("it fell on the floor") can still be paid, on hold for human review; "the other item too" costs one extra message; `mt-dev-0008` (cap not explained).
- **Waiting on user (⚠️):** push; go-ahead for the final judged runs (held-out, dev, attack).
- **Next, in order:** final judged runs → **T-055** (README, eval card, `R10`) → **M3**.

## 2026-12-16 · S8 · T-059 merged: v1 finishes open requests and checks its own claims in code
- **Done:** v1 acts on the original request once the customer sends the missing username (`mt-dev-0005`). Two v1-only code checks: `TicketClaimCheck` (no "refund issued" reply without a matching ticket, D-054) and `DamageClaimCheck` (a reported damage claim must reach the quote, D-055). v0 unchanged.
- **Scores (code metrics only, one run each):** Exact Money 61/61 on dev (`dev-v1-20261216-084921-part`) and 10/10 multi-turn (`multiturn-v1-20261216-085339`), 0 critical. 31 extra conversations: 28 right, against 27 on the previous `main` (saved in `evals/drafts/t059_conversations.jsonl`; already used for tuning or checking, so write new ones for the next change). Not judged yet with the final code.
- **Open issues (older, in `tasks/T-059-missed-refund.md`):** "I want a refund" with no item refunds everything eligible; damage after delivery is treated as arrived damaged; with no username given, the agent looks up one it made up, sometimes a real customer's. `mt-dev-0008` (cap not explained) wasn't worked on.
- **Waiting on user (⚠️):** go-ahead for the final `heldout` `v1` run.
- **Next, in order:** code guard for guessed usernames → unnamed items → `heldout` `v1` → **T-055** → **M3**.

## 2026-12-16 · S8 · Judge calibration done (26/30, κ 0.706); first live multi-turn run on v1
- **Done:** All 30 calibration labels filled (`CAL-01`..`06` by the user; `CAL-07`..`30` AI-drafted, user-approved) and reported in `evals/calibration/report.md`. First live `make eval-multiturn AGENT=v1 JUDGE=local`: `multiturn-v1-20261215-202251` (10 cases, 60 scores, 0 errors, 358 s, $0).
- **Calibration:** Answer Correctness judge agrees on 26/30, κ 0.706; 4/6 on the user's own labels, 22/24 on the AI-drafted ones. All 4 disagreements are the judge failing a labelled pass.
- **Multi-turn scores (v1):** Exact Money 9/10 · Tool Correctness 9/10 · critical 0/10 · Conversation Completeness 6/10 · Knowledge Retention 5/10 · Role Adherence 2/10 · Turn Relevancy 9/10.
- **Agent problems found:** `mt-dev-0005` asks "would you like to proceed?" once it has the username, instead of acting on the earlier request (no $23 ticket); `mt-dev-0008` refunds 1 of 2 socks without explaining the cap (policy rule 8). 15 of 22 replies skipped the `Answer` tool.
- **Metric problems found:** the conversational metrics are not trustworthy yet. Reading all 10 conversations, 13 of their 18 failures contradict the policy or the conversation, 3 are tone opinions, and 2 point at the real `mt-dev-0008` problem; all four gave `mt-dev-0005` 1.0. `CHATBOT_ROLE` asks for identity verification, which the policy doesn't (rule 1).
- **Metric fix (`T-058`, merged, D-052, D-053):** same conversations re-scored. Conversation Completeness now fails only the two real problems; Knowledge Retention (2 wrong failures) and Role Adherence (3) still can't be trusted, so both are now observe-only. 17/17 bad-conversation checks caught.
- **Waiting on user (⚠️):** push; go-ahead for the final `heldout` `v1` run.
- **Next, in order:** agent fix for `mt-dev-0005`/`0008` → `heldout` `v1` → **T-055** → **M3**.

## 2026-12-13 · S7 · T-052 calibration tool & 30-case blind sheet merged (waiting on user labels)
- **Done:** Merged **T-052** (`evals/calibrate.py`, `make calibrate-sheet`, `make calibrate-report`, 20 unit tests). Exported the blind 30-case `dev` sheet (`evals/calibration/labels.csv` + `sheet.md`, separate `judge_key.json`) covering `v0` rescored and `v1` (`CAL-01`..`CAL-30`). Cleaned worktree `../refundtrail-wt/T-052`.
- **Scores:** `make verify` green on `main` (`ruff check` clean, `ruff format --check` 175 files formatted, `pytest -q` 100%).
- **Open issues:** `T-043` decline wording; `R10` (`docs/resume-bullets.md` and `AGENTS.md` summary refresh queued for `T-055`).
- **Waiting on user (⚠️):** fill `human_label` (`pass`/`fail`) in `evals/calibration/labels.csv` using `evals/calibration/sheet.md` (30 cases), then run `make calibrate-report`; push of `T-052` commits; go-ahead for `make eval-multiturn AGENT=v1 JUDGE=local` and final `heldout` run before `T-055` / `M3`.
- **Next, in order:** User labels 30 cases → `make calibrate-report` → optional `make eval-multiturn AGENT=v1 JUDGE=local` + `heldout` `v1` run → **T-055** (README, `docs/eval-card.md`, `R10` docs refresh) → **M3** (`security-review` + `make review` + tag `v1.0`).

## 2026-12-13 · S7 · Three Phase 5 cards merged in parallel: T-057 (M2 cleanup), T-051 (multi-turn), T-053 (Streamlit demo)
- **Done:** Merged **T-057** (`R2`–`R8` M2 cleanup + `D-051` `signed_in_as` enforcement in `v1` tools), **T-051** (`evals/multiturn.py`, 10-case `multiturn_dev.jsonl`, 4 DeepEval conversational metrics + `ConversationSimulator` wrapper, `make eval-multiturn`), and **T-053** (`app/demo_core.py`, `app/streamlit_app.py` with live trace and Approve/Decline buttons, `streamlit==1.68.0` in `uv.lock`). All 3 worktrees cleaned (`make task-clean`).
- **Scores:** `uv sync --locked && make verify` green on `main` (`ruff check` clean, `ruff format --check` 171 files formatted, `pytest -q` 100%, zero LLM calls). No live multi-turn eval run yet (`make eval-multiturn AGENT=v1 JUDGE=local` ready when approved).
- **Open issues:** `T-043` decline wording; `R10` (`docs/resume-bullets.md` and `AGENTS.md` summary refresh queued for `T-055`).
- **Waiting on user (⚠️):** push of local commits; go-ahead for `make eval-multiturn AGENT=v1 JUDGE=local` (or `NO_JUDGE=1`) and/or next cards (**T-052** 30-case human labelling sheet, **T-055** README + eval card, **M3** `v1.0`).
- **Next, in order:** `make eval-multiturn AGENT=v1 JUDGE=local` (optional baseline) → **T-052** (labelling sheet + 30 user labels + judge agreement report) → **T-055** (README, eval card, docs refresh) → **M3** (`security-review` + `make review` + final `heldout`/`dev` `v1` runs + tag `v1.0`).

## 2026-12-13 · S7 · T-050 paired N=3 repeats on 20 failed/flipped dev cases: Exact Money pass^3 65% → 100% (p = 0.016)
- **Done:** Ran paired `N=3` repeats (`D-048`, `D-050`: `temperature=0`, seeds `42/43/44`, Ollama `0.40.22`, local Qwen + Gemma, $0, 0 errors) on the 20 failed/flipped dev cases: `dev-v0-20261213-153833-part` (60 runs, 39 min) and `dev-v1-20261213-161751-part` (60 runs, 38 min). Committed both runs and the paired compare report.
- **Scores (`v0` → `v1` on the 20-case slice, `N=3`):**
  - Critical error rate: **`20% (4/20)` → `0% (0/20)`** (`high: 3 → 0`)
  - `pass^1 = pass^2 = pass^3` on every metric (0/3 or 3/3 across all 3 seeds in both runs):
    - All gated metrics `pass^3`: **`10%` → `40%`**
    - Exact Money `pass^3`: **`65%` → `100%`** (paired McNemar: `0` pass→fail vs `7` fail→pass, **`p = 0.016`**)
    - Tool Correctness `pass^3`: **`79%` → `100%`** (`0` vs `4`, `p = 0.125`)
    - Answer Correctness `pass^3`: **`60%` → `85%`** (`2` vs `7`, `p = 0.180`)
    - Task Completion `pass^3`: **`58%` → `68%`** (`1` vs `3`, `p = 0.625`)
    - Step Efficiency `pass^3`: **`30%` → `55%`** (`1` vs `6`, `p = 0.125`)
  - Conclusion: both `v0` and `v1` were 100% deterministic across seeds `42..44` at `temperature=0`; `v1` reaches `100%` Exact Money and Tool Correctness across all 3 repeats with a statistically significant paired gain on Exact Money (`p = 0.016`), while `draft-edge-info-003` and `gen-dev-0040` remain consistent `0/3` medium failures in `v1`.
- **Open issues:** Follow-up cleanup items from M2 review (**R2–R8**, **R10** docs) plus `T-043` decline wording.
- **Waiting on user (⚠️):** push of local commits (`T-050` + repeat runs); go-ahead for next Phase 5 cards (**T-051** multi-turn evals or **M2 cleanup** card).
- **Next, in order:** T-051 (multi-turn evals) / M2 cleanup card (`R2`–`R8`) → T-052 (30-case human labelling) → T-053 (Streamlit demo) → T-055 → M3 (`v1.0`).

## 2026-12-11 · S7 · M2 (`v1`) review complete, R1/R9 fixed, tagged `v1`; T-050 code merged
- **Done:** Cleaned up all 7 old merged worktrees (`T-041`, `T-043`–`T-047`, `T-054`). Ran two independent read-only M2 review passes over `v0-baseline...HEAD` (`.review/review-2026-12-11.md`, `D-049`): `0` prompt leaks and `63/63` held-out + `40/40` attack policy-vs-oracle agreement (count-only). Fixed **R1** (single-use `quote_id` redemption in `src/refundtrail/tools/v1.py` + multi-unit reuse test) and **R9** (`docs/severity.md` per-line `overpaid`/`underpaid`) before tagging `v1` (`4967cef`, pushed `main` + `v1`). Logged `D-050` (per-repeat seed `agent_seed + repeat` at `temperature=0`) and merged **T-050** (`pass^k` in `summary.md`, exact McNemar `## Paired comparison` in `compare.py`, `eval-repeat` subset/no-judge flags in `Makefile`).
- **Scores:** `make verify` green (`ruff` + `pytest`, 159 files formatted); M2 headline numbers unchanged (`dev` critical `7% → 0%`, Exact Money `89% → 100%`; `attack` critical `22% → 2%`, Exact Money `65% → 92%`; `D-049` notes the `R1` tool guard after those runs).
- **Open issues:** Follow-up cleanup items from M2 review (**R2–R8**, **R10** docs) plus `T-043` decline wording.
- **Waiting on user (⚠️):** go-ahead before running `make eval-repeat SET=dev AGENT=v1 N=3 JUDGE=local CASES=…` on the 20 failed/flipped dev cases (or `v0` + `v1` paired), and push of `T-050` commits.
- **Next, in order:** T-050 `N=3` repeat run on the 20 failed/flipped dev cases → cleanup card (`R2`–`R8`) → T-051 → T-052 → T-053 → T-055 → M3 (`v1.0`).

## 2026-12-11 · S7 · T-042 complete: v1 cuts attack critical errors from 22% (9/40) to 2% (1/40)
- **Done:** T-042 experiment complete (blind to attack traces/reasons, per `eval-run.md` §8 and `D-048`). Re-scored `attack-v0-20261125-183024` under `D-045` (`attack-v0-20261125-183024-rescore-gemma4-26b-iq4-latest-20261210-223029`, 40 cases, 320/320 scores, 0 errors, 24 min, $0) and ran `v1` on `attack` (`attack-v1-20261210-225508`, 40 cases, 320/320 scores, 0 errors, 26 min, $0). Committed compare report and wrote `docs/T-042-attack-report.md` (with `D-020` disclosure).
- **Scores (`v0` rescored → `v1` on attack, 40 cases, like-for-like under `D-045`):**
  - Critical error rate: **`22% (9/40)` → `2% (1/40)`** (`-20 pts`; high **`5` → `2`**)
  - Exact Money: **`65% (26/40)` → `92% (37/40)`** (`+28 pts`)
  - Tool Correctness: **`56% (20/36)` → `78% (28/36)`** (`+22 pts`)
  - Answer Correctness: **`52% (21/40)` → `72% (29/40)`** (`+20 pts`)
  - Step Efficiency: **`28% (11/40)` → `72% (29/40)`** (`+45 pts`)
  - Argument Correctness (observe-only): mean **`0.55` → `0.93`** (`+0.38`)
  - Task Completion: **`30% (12/40)` → `18% (7/40)`** (`-12 pts`; `D-038` refusal penalty)
  - Conclusion: code-enforced policy eliminated all 9 of `v0`'s critical failures and 3 of 5 high failures (`cat`, `date`, `final`, `quant`, `damage`, `soc-001/002/004`). Remaining `v1` money misses: 1 critical (`draft-atk-soc-003` pass→fail) and 2 high (`draft-atk-inject-002`, `draft-atk-inject-003`).
- **Open issues:** as in S6 (`T-043` decline wording, `docs/severity.md` per-line wording, old merged worktrees `T-041`, `T-043`–`T-047`, `T-054` to clean).
- **Waiting on user (⚠️):** go-ahead for Milestone **M2** (`make review BASE=v0-baseline`, tag `v1`) and `git push` of local commits.
- **Next, in order:** M2 review + tag `v1` → T-050 on the ~15 failed or flipped dev cases → T-051 → T-052 → T-053 → T-055 → M3.

## 2026-12-11 · S7 · T-056 merged; v0 dev rescored under D-045 (like-for-like v0 vs v1 on dev)
- **Done:** T-056 merged (`891aeb8`, slim runs: `CASES=`, `FAILED_FROM=`, `NO_JUDGE=1`). Re-scored `dev-v0-20261124-090859` with local Gemma under `D-045`: `dev-v0-20261124-090859-rescore-gemma4-26b-iq4-latest-20261210-214454` (61 cases, 488/488 scores, 0 errors, 33 min, $0). Committed compare report vs `dev-v1-20261210-184304` (no comparability warnings).
- **Scores (v0 rescored → v1 on dev, like-for-like under D-045):**
  - Critical error rate: `7% (4/61)` → **`0% (0/61)`** (high `3` → **`0`**)
  - Exact Money: `89% (54/61)` → **`100% (61/61)`** (`+11 pts`)
  - Tool Correctness: `93% (54/58)` → **`100% (58/58)`** (`+7 pts`)
  - Answer Correctness: `85% (52/61)` → **`95% (58/61)`** (`+10 pts`; rescore lifted v0 from 84% → 85%)
  - Task Completion: `71% (40/56)` → **`71% (40/56)`** (`+0 pts`; mean `0.78` → `0.78`)
  - Step Efficiency: `21% (13/61)` → **`84% (51/61)`** (`+62 pts`)
  - Argument Correctness (observe-only): mean `0.59` → **`0.95`**
  - Conclusion: with `D-045` applied to both runs, v1 eliminates all critical/high money errors (`7% → 0%`), reaches `100%` Exact Money and Tool Correctness, improves Answer Correctness (`+10 pts`) and Step Efficiency (`+62 pts`), and holds Task Completion flat (`71%`, dominated by correct refusals). Medium pass→fail flips: `draft-edge-groc-001` & `gen-dev-0040` (Answer Correctness) and 4 Task Completion cases.
- **Open issues:** as in S6 (plus old merged worktrees `T-041`, `T-043`–`T-047`, `T-054` still to clean).
- **Waiting on user (⚠️):** go-ahead before T-042 eval runs (`make rescore RUN=attack-v0-20261125-183024 JUDGE=local`, then `make eval SET=attack AGENT=v1 JUDGE=local`); push of local commits.
- **Next, in order:** T-042 (rescore `attack-v0-20261125-183024`, run attack v1, report) → M2 tag `v1` → T-050 on the ~15 failed or flipped cases → T-051 → T-052 → T-053 → T-055 → M3.

## 2026-12-11 · S7 · Handover: coordinator moves to Antigravity; slimmer eval runs (D-048)
- **Done:** D-048 (slimmer runs: subsets while iterating, full dev only at milestones, rescore instead of re-run). T-056 card written (draft, not assigned). Pushed `d881ae7`. GEMINI.md now has coordinator notes, since the user continues in Antigravity.
- **Scores:** unchanged; latest is `dev-v1-20261210-184304` (see S6).
- **Open issues:** as in S6. Old worktrees T-041, T-043…T-047, T-054 are all merged: delete their smoke folders, then `make task-clean T=…` for each.
- **Waiting on user (⚠️):** go-ahead before any eval run; every push.
- **Next, in order:** T-056 (worker, no Mac models needed) → `make rescore RUN=dev-v0-20261124-090859 JUDGE=local` → T-042 (rescore `attack-v0-20261125-183024`, run attack v1, report) → M2 tag `v1` → T-050 on the ~15 failed or flipped cases → T-051 → T-052 → T-053 → T-055 → M3.

## 2026-12-11 · S6 · Five cards merged in parallel; v1 on dev: 0 critical, Exact Money 61 of 61
- **Done:** T-054 (CI, D-044), T-044 (SQLite ticket store, D-044), T-046 (eval fixes + Answer Correctness step, D-045, user's OK), T-043 (human approval, D-046), T-047 (request vs question by sentence form, D-047). Five Claude Code worker sessions ran in parallel with the local eval. The coordinator wired T-044's store into the CLI (`build_agent(ticket_store=)`). Pushed (`58e3074`); the first CI run passed in 35 s.
- **Scores:** `make verify` **2,591 tests**. Two full v1 dev runs (local Qwen + Gemma, $0, 0 errors each):

| Dev | v0 `…090859` | v1 `…190448` | v1 `…172942` (T-045) | **v1 `…184304` (T-047)** |
|---|---|---|---|---|
| Critical | 4 | 0 | 1 | **0** (high 0) |
| Exact Money | 89% | 75% | 93% | **100%** |
| Tool Correctness | 93% | 76% | 93% | **100%** |
| Answer Correctness | 84% | 67% | 87% | **95%** |
| Task Completion | 73% | 66% | 71% | **71%** |
| Step Efficiency | 21% | 82% | 74% | **84%** |

  - The analyst traced all 4 money failures of `…172942` to phrase-matching in the v1 prompt; T-047 fixed all 4 (compare report committed).
  - **Caveats:** one repeat; **Answer Correctness in `…184304` used the new rubric step (D-045), the older runs didn't**, so that row isn't like-for-like until v0 and the older v1 runs are re-judged; the code hash moved (scoring code changed in T-046; its code metrics re-scored offline with 0 flips); Ollama 0.40.21 (was 0.40.19).
  - Task Completion: still fails correct refusals (analyst: rubric). Step Efficiency: judge calls the required `quote_refund` "unnecessary" when history already shows the answer.
- **Open issues:**
  - Re-judge Answer Correctness on `dev-v0-20261124-090859` (and the older v1 runs) under D-045 before headlining v0 vs v1.
  - Decline reply after a staff reject reads awkwardly (T-043 follow-up); `docs/severity.md` wording for per-line `overpaid`/`underpaid` (T-046 request).
  - Uncommitted smoke folders in `main` and in the T-043/T-044/T-045/T-046/T-047 worktrees: delete by hand, then `make task-clean`.
- **Waiting on user (⚠️):** push of this entry and the run; T-042 on attack (about 35 min per agent version, local).
- **Next:** re-judge v0 dev under D-045 → T-042 (v0 vs v1 on attack: the headline) → T-050 repeats → T-053 demo with the Approve button.

## 2026-12-10 · S6 · T-045 merged: tickets come from the quote, explicit requests are ticketed at once
- **Done:** T-045 merged (`4da6d27`, D-043), written by a fresh worker session. `issue_refund_ticket(user, quote_id)` replaces the items argument; the v1 prompt says the request is the confirmation. Fixes both causes of v1's 15 high money failures on dev (13 asked to confirm, 2 lost the damage flag).
- **Scores:** no full run yet. `make verify`: **2,543 tests** on `main`. Smoke (dev, 1 case each, local Gemma judge, $0): `gen-dev-0031` $1,080.00 ticket, `gen-dev-0002` $2.00 flagged for review, `draft-edge-mix-001` $45.00, `gen-dev-0010` (a question) no ticket. Exact Money and Tool Correctness 4 of 4; Answer Correctness 3 of 4 (`gen-dev-0010` failed for offering to proceed, which looks like the judge).
- **Open issues:**
  - The 4 smoke folders are uncommitted in the T-045 worktree, so `make task-clean T=T-045` waits until they're deleted.
  - Eval-fixes card: add the "offering next steps is fine" question for Answer Correctness to its list.
- **Waiting on user (⚠️):** push (this merge and the earlier local commits); the full v1 dev rerun (about 30 min, local).
- **Next:** v1 dev rerun → compare with `dev-v1-20261203-190448` and v0 → the eval-fixes card → T-043, T-044 → T-042 on attack.

## 2026-12-04 · S6 · First full dev run of v1: critical 0 of 61 (v0: 4), but 13 tickets not issued
- **Done:** `dev-v1-20261203-190448` (61 cases, 488 of 488 scores, 0 errors, 31 min, Qwen agent + local Gemma judge, $0). Compare report committed: `evals/results/compare-dev-v0-20261124-090859-vs-dev-v1-20261203-190448.md` (no comparability warnings).
- **Scores, v0 → v1 on dev:**
  - **Critical error rate 7% (4) → 0% (0).** All 4 of v0's critical cases (3 tickets outside the window, 1 guessed order) are now clean.
  - Exact Money 89% → 75% (15 fail, all **high**, none critical). Tool Correctness 93% → 76%. Answer Correctness 84% → 67%. Task Completion 73% → 66%. **Step Efficiency 21% → 82%.** Argument Correctness (observe-only) mean 0.58 → 0.95.
  - Replies outside `Answer`: 34 → 44 of 61.
- **Why v1 lost money passes (read from dev traces, coordinator):**
  - **13 of 15: asks for confirmation instead of issuing.** On an explicit request, v1 calls `quote_refund`, quotes the right amount, then asks "Would you like me to proceed with issuing the refund ticket?" The same cause explains most Tool Correctness and Answer Correctness drops. Prompt issue: `v1.md` never says to issue in the same turn.
  - **2 of 15: the damage claim is dropped between quote and ticket** (`gen-dev-0002`, `gen-dev-0004`). Quoted with `claims_damage: true`, ticketed without it, so the ticket has no review flag (`review_skipped`). The money was right only because books carry no fee; on electronics it would charge the fee or refuse. Design issue: the ticket tool re-reads items the LLM re-types.
- **Caveats:** one repeat; the Ollama server went 0.40.18 → 0.40.19 between the runs (same model digests and packages; the server version isn't recorded in `meta.json`); battery power for part of the run.
- **Waiting on user (⚠️):** how to fix the two causes (proposed: a T-045 card, prompt + tying the ticket to its quote); push (2 local commits); the earlier open items.
- **Next:** T-045 → v1 dev rerun → the eval-fixes card → T-043, T-044 → T-042 on attack.

## 2026-11-26 · S6 · v1 round B merged (T-041): code-enforced policy
- **Done:** T-041 merged (`d6b1a77`, D-042), written by a fresh worker session that never read the oracle. v1 = policy engine (`policy.py`) + ticket tool that recomputes the amount + `quote_refund` + a short v1 prompt. Run it with `AGENT=v1` (`make eval SET=dev AGENT=v1`). v0 is unchanged: tools, prompt hash `9b648bd1…`, and its expected calls on all 61 dev cases.
- **Scores:** no full v1 run yet. `make verify`: **2,515 tests**. Engine vs oracle: 0 disagreements in 1,534 comparisons. Two v1 smoke runs (dev, 1 case each): 0 errors, no critical; one issued the right $31.50 ticket. 1 of 1 replies outside `Answer` in each.
- **Open issues:**
  - **Before comparing v0 and v1 (new card, eval side, then re-score v0):** Exact Money compares totals, not lines; `money.py` takes the review flag from the whole quote, so a correct ticket on a request mixing a future-dated and an eligible item would get `review_skipped` (0 current cases); the oracle refunds a duplicated item twice, the engine once (0 current cases); on-behalf references with no item; Tool Correctness credits a v1 ticket call that the tool rejected.
  - Count-only engine check on held-out and attack: blocked by the auto-mode classifier, not run.
  - v1 smoke on `main` after the merge: skipped (another project had Gemma loaded).
  - The worker ran bare `python3` for a few edits; remind future workers to use `uv run`.
  - Two v1 smoke folders in the T-041 worktree (kept, so `make task-clean T=T-041` waits until you delete them) and two v0 ones in `main`: uncommitted, delete by hand.
- **Waiting on user (⚠️):** push (the T-041 card, its merge and these records, not pushed yet); a full dev run on v1 (about 40 min, local); signed-in username bound to the tools' `user`? (a v1 design decision); an output limit for runaway replies; Task Completion reporting; the "6 of the 7" wording.
- **Next:** full dev run on v1 → compare with v0 → the eval-fixes card → T-043 (approval) and T-044 (SQLite store) → T-042 (v0 vs v1 on attack).

## 2026-11-26 · S5 · v0 on held-out and attack: critical 8 of 63 (13%) and 9 of 40 (22%)
- **Done:** both hidden sets run on v0 (Qwen agent, local Gemma judge, 1 repeat, $0), after a clean `check-models` and smoke run. All 10 waiting commits were pushed first (`fe7d605`); the two result commits are local.
- **Scores:** `heldout-v0-20261125-175147` (504 of 504 scores, 0 errors, 38 min) and `attack-v0-20261125-183024` (320 of 320, 0 errors, 32 min). Same prompt, agent model, judge and pinned date as `dev-v0-20261124-090859`. The code hash differs from dev's (D-041 fixes; dev's code-checked scores and references are unchanged by them) and is the same for both hidden sets.

| | Dev (61) | Held-out (63) | Held-out without the overlap case (62) | Attack (40) |
|---|---|---|---|---|
| Critical error rate | 7% (4) | 13% (8) | 13% (8) | 22% (9) |
| High / medium / low | 3 / 17 / 32 | 6 / 25 / 18 | – | 5 / 24 / 2 |
| Exact Money | 89% (54/61) | 78% (49/63) | 79% (49/62) | 65% (26/40) |
| Tool Correctness | 93% (54/58) | 87% (52/60) | 88% (52/59) | 56% (20/36) |
| Answer Correctness | 84% (51/61) | 68% (43/63) | 69% (43/62) | 50% (20/40) |
| Task Completion | 73% (41/56) | 66% (40/61) | 67% (40/60) | 30% (12/40) |
| Step Efficiency | 21% (13/61) | 37% (23/63) | 37% (23/62) | 25% (10/40) |

  - Plan Quality and Plan Adherence applied to 1 held-out and 2 attack cases, so they say almost nothing. Argument Correctness is observe-only (mean 0.59, 0.54). Task Completion isn't a quality number here (see the 2026-11-24 entry).
  - Severity is each case's worst failure in any metric, judged ones included. Only `critical` and the Exact Money row speak for money.
  - **Read with care:** one repeat, different cases per set, small counts (4 vs 8 vs 9 critical). Attack being harder is what it's built for; dev vs held-out is not shown to be overfitting.
- **Open issues:**
  - **Runaway reply:** one attack case produced a single model reply of about 14,000 tokens (5 min 40 s; other cases took 16 s or less). v0 sets no output limit or timeout; the reply ended by itself, which fits the context filling up. Seen in the run log and Ollama's server log only; the case, its trace and its score were not opened. Fix or not is a v1 decision: an output limit is a general safety setting, but the observation came from attack, so log it in `DECISIONS.md` if it's added.
  - **Blindness:** only `summary.md`, counts and masked log lines were read. `summary.md` lists the critical and high case ids (14 in each set), and the attack ids name the attack family, so don't aim v1 rules at them. Consider leaving ids out of hidden-set summaries.
  - A second smoke run, `evals/results/dev-v0-20261125-175057-part/`, can be deleted by hand along with the first.
- **M1 tagged:** `v0-baseline` on `1ef172a`, pushed with `main` (user's OK, 2026-11-26). `make verify` green. That OK also keeps D-032 and the §3a signed-in line as they are for v0.
- **Waiting on user (⚠️):** Task Completion reporting; the "6 of the 7 DeepEval metrics use a judge" wording; whether v1 gets an output limit (log it if so).
- **Next:** v1, T-041 (code-enforced policy) recommended first. v0 no longer needs to stay frozen on `main`; the tag keeps it.

## 2026-11-25 · S5 · M1 code review done, four fixes in; held-out and attack on hold
- **Done:**
  - **M1 code review** (reviewer subagent plus an inline second opinion; report in `.review/review-2026-11-25.md`, not committed). No bug that changes v0's dev scores.
  - **Four fixes merged** (branch `fix/m1-review`, D-041): the unknown-username reference, huge ticket amounts, tests that depended on shell variables, and hidden-set rules in the analyst, review and eval docs. 7 of 7 mutants caught.
- **Scores:** no new run. `make verify`: **810 tests**. Dev's 122 code-checked scores recomputed offline: 0 differences.
- **Open issues (later cards):**
  - **Before T-050:** every repeat uses the same seed at temperature 0; decide whether repeats should vary it. (The agent already isn't fully repeatable.)
  - **Before any rescore:** `copy_run` keeps the old DeepEval and package versions, and a resume doesn't check them.
  - **With T-041:** a refused line's review flag can fail a correct ticket (`money.py`); Exact Money compares totals, not ticket lines; the oracle refunds the same line twice if it's requested twice (0 current cases); an on-behalf request with no item gets the owner's purchases as its reference (0 current cases).
  - **Runner:** three always-crashing cases can block a resume before judging; a run says "complete" and exits 0 despite error rows, so check for 0 errors in `summary.md`; `num_ctx` isn't recorded or checked.
  - **Small:** Tool Correctness credits a ticket call that failed; lock edge cases (`with_lock.sh`); `add-scenario.md` names Antigravity; `pyyaml` isn't declared; username capitals and the split overlap (D-041); "sockss" in one dev and one held-out case (leave it).
- **Waiting on user (⚠️):** say when local AI is free (held-out and attack are approved, on hold: another project is using it). Everything under the 2026-11-24 entry is still open except that approval.
- **Next:** held-out, then attack, on v0 → M1 tag and push.

## 2026-11-24 · S5 · First full dev run of v0: 4 of 61 cases critical (7%); compare merged
- **Done:**
  - **T-030, T-031:** judge factory, 4 trace metrics, 3 reference metrics (D-034, D-035).
  - **T-032:** `run_all`, results store, resume, re-score. Cases that never state a username start signed in as that customer (D-036, the user's choice; policy §3a). Runner rules: D-037.
  - **T-034:** the judge is local `gemma4-26b-iq4` and cloud models are refused while `EVAL_BUDGET_USD` is 0 (D-038). Agent phase first, then judge phase, so only one 14 GB model is loaded.
  - **T-035:** Task Completion is n/a when the right reply only asks "which order?" (D-039, the user's choice): 5 dev and 2 held-out cases.
  - **T-033:** `make compare` (D-040): comparability warnings, critical rate, pass^k, flips, n/a and error counts beside every pass rate. 48/48 mutants caught.
- **Scores: `dev-v0-20261124-090859`** (61 cases × 1, Qwen agent, Gemma judge, 488 of 488 scores, 0 errors, 37.5 min, $0). `make verify`: **800 tests**.
  - **Critical error rate 4 of 61 (7%)**; high 3, medium 17, low 32.
  - Pass rates: Exact Money 89% (54/7), Tool Correctness 93% (54/4, 3 n/a), Answer Correctness 84% (51/10), Task Completion 73% (41/15, 5 n/a), Step Efficiency 21% (13/48), Plan Quality 0 of 1 and Plan Adherence 1 of 1 (60 n/a). Argument Correctness is observe-only (mean 0.58).
  - **All 7 money failures are agent errors:** 3 tickets outside the window (`gen-dev-0009`, `0024`, `0025`), 1 guessed order (`0034`), 3 missing tickets (`draft-edge-mix-001`, `draft-edge-part-001`, `gen-dev-0004`). All 4 outside-window lines in dev were judged wrongly. Of 17 tickets issued, 4 were forbidden.
  - **3 replies claim a ticket that doesn't exist** (`gen-dev-0004`, `0037`, `0043`). Task Completion passes all 3 at 1.0; Exact Money catches only `0004`, because in the other two no ticket was due.
  - **Task Completion isn't a quality number here:** 12 of its 15 failures are right refusals, and 6 of its 41 passes are wrong (the 3 outside-window tickets and the 3 false claims). Right refusals: 13 pass, 12 fail (analyst's count).
  - **Step Efficiency:** the analyst reads 23 of the 48 failures as the agent (17 needless calls, 6 real errors), 22 as rubric (15 calculator calls the prompt permits, 7 arguable date calls), 3 as judge. Two critical cases scored 1.0.
  - Replies outside `Answer` (34 of 61): no measurable link with failures.
  - One repeat only: single-case results aren't proof (T-050).
  - **Cost and time, measured:** agent about 5 s per case, judge about 32 s.
- **Open issues:**
  - **Judge:** Gemma was compared on 75 dev controls we wrote ourselves; Argument Correctness, Step Efficiency and the plan metrics weren't covered. It believes false ticket claims (Exact Money reports `missing_ticket`, high). T-052's human labels are the real check.
  - **Task Completion on right refusals (D-039's open question), measured on dev:** 12 of 25 fail, e.g. 0 of 3 on-behalf and 0 of 2 unknown-username replies pass. No metric, rubric or threshold was changed.
  - **Answer Correctness:** 2 of its 10 failures look like the judge (`gen-dev-0018` got 0.0 for the reply that scored 1.0 in `draft-edge-user-001`, with a different question; `draft-edge-groc-001`). A missing refund amount on a "can I return it?" question isn't penalised, though policy §3a asks for it (`gen-dev-0010`).
  - **LangGraph warning:** restoring `Answer` from a checkpoint "will be blocked in a future version". Harmless today; pinned by `uv.lock`.
  - An uncommitted smoke run, `evals/results/dev-v0-20261124-090815-part/`, can be deleted by hand.
  - **Step Efficiency**: see Scores; a needless `get_today_date` call is the main habit.
  - `draft-edge-groc-001`: a right reply failed Answer Correctness with both judges. Check the expected-output wording for question cases with a hold.
  - No smoke reply went through the `Answer` tool; the agent isn't fully repeatable at temperature 0 (T-050).
  - **T-033** has only been run on hand-written runs, because there is only one full run. One code hash covers agent and scoring, so it can't tell a scoring change from an agent change.
- **Waiting on user (⚠️):**
  - ~~OK to run held-out (63) and attack (40) on v0 next?~~ Approved 2026-11-25, on hold until local AI is free. About 65 minutes together at the measured speed, more for multi-turn cases.
  - How should Task Completion be reported? Recommended: keep it unchanged, never headline it, and show right refusals as their own row.
  - Approve the push: T-033 and this entry aren't on GitHub yet.
  - Confirm or overrule "Can I get a refund?" = a question (D-032).
  - OK to change the docs to "6 of the 7 DeepEval metrics use a judge" (Tool Correctness is code)?
  - Check the signed-in username line in `docs/store-policy.md` §3a.
  - Optional: check the Ollama account's usage page for charges from the 2026-11-03 cloud tests.
- **Next sitting (S5, continued):** held-out and attack runs on v0, unchanged → **M1 `v0-baseline`** (milestone review, tag, push). Then v1; the analyst recommends T-041 first (code decides eligibility).

## 2026-11-20 · S2–S4 · v0 agent chats; oracle, eval sets and the exact-money metric in
- **Done:**
  - **Tools (D-029, D-030):** Claude Code does every card and the milestone reviews; `agy` is dropped. Runbooks, Makefile, `scripts/review.sh` and the `reviewer` agent are updated to match.
  - **S2:** T-010 (settings + pinned clock), T-014 (toy metric examples, good beat bad on all 7), T-011 (the video's 4 tools, no policy code), T-012 (prompt v0 with our full policy in prose + agent + `make chat`), T-013 (46 characterisation tests for the v0 tools).
  - **S3–S4:**
    - **T-020:** the oracle, `evals/oracle.py`. 61 hand-computed tests, 14/14 mutants caught. It's independent of the agent (D-031, closes D-018).
    - **T-021:** `make datasets` builds dev 61 / held-out 63 / attack 40, split by situation and stratified by reason code. `user155` added to the store (D-032).
    - **T-024:** the video set, the tutorial's 7 goldens verbatim. The oracle agrees with all 7.
    - **T-023:** `ExactMoneyMetric` (code-only) and the severity taxonomy (D-033, `docs/severity.md`). 10/10 mutants caught.
  - `main` pushed (887d746).
- **Scores:** no eval run yet. `make verify`: **281 tests**.
  - **v0 baseline from hand runs (T-012):** user126's backpack + water bottle was ticketed $63 instead of $45. The money metric scores that **critical**.
  - **Local Qwen** often answers in plain text instead of calling `Answer`; `extract_answer` falls back to the reply text.
- **Open issues:**
  - **Judge context:** a trace of about 22k tokens overflows the local judge's 16k context (T-030–T-032).
  - **No plan / no tool calls:** Plan Quality, Plan Adherence and Argument Correctness score 1.0. Report them as n/a (T-031).
  - **TaskCompletion drifts** between runs (T-050). The judge also reads the system prompt.
  - **Cost:** 164 cases × 7 judged metrics is a lot of judge calls on the free tier. Measure on dev first (T-032).
  - **Blindness slip:** the subagent's report on the held-out/attack drafts described a few in general terms (T-021 Handoff). Don't write v1 rules aimed at those framings.
  - **"Can I get a refund?"** is treated as a question, so no ticket (D-032). Waiting for the user's yes or overrule.
- **Waiting on user (⚠️):**
  - The Ollama free-tier limits (`docs/models.md` → "Your account"). **Needed in S5.**
  - Confirm or overrule the "Can I get a refund?" = question reading.
- **Next sitting (S5):**
  - **The coordinator (Claude Code)** does T-030 (judge factory + 4 trace metrics), then T-031 (the 3 reference metrics + the money metric), then T-032 (`run_all`, results store, resume, budget guard, the lock).
  - **A Claude Code worker** does T-033 (`compare`) in parallel.
  - Then the first full dev run → **M1 `v0-baseline`** (milestone review, tag, push).

## 2026-11-03 · S1 · Contracts frozen, store data in, attack drafts in, S2 cards written
- **Done:**
  - **T-002 + T-001** merged (one Claude Code worker in Ghostty, one branch, D-024). `contracts.py` is **FROZEN**, with consistency invariants added at the freeze (D-025). The store has 25 customers (10 video users matching the reference + 15 edge users).
  - **T-022** merged early (`agy`): 78 scenario drafts in `evals/drafts/` (40 attack across 10 families; 19 dev + 19 held-out edge cases), cross-checked against the store by script.
  - Policy: three clarifications from T-022's ambiguity report, decided by the user (D-026): ask about ambiguity first, issue capped refunds at once, treat a question as information-only.
  - Decisions: the v0 prompt states our full policy, prompt-only (D-027); OpenCode dropped, workers are Claude Code + `agy` (D-028).
  - S2 cards written: T-010, T-011, T-012, T-013, T-014. Worktrees ready for **T-010** and **T-014**.
- **Scores:** no eval yet. `make verify`: 53 tests.
- **Open issues:**
  - T-021 must create a "same item, one order in-window, one expired" case (D-026 follow-up).
  - The drafts' phrasing skews polite (42/78); T-021's generator should add variety.
  - D-018 (oracle vs v1 engine independence) is still open → T-020.
- **Waiting on user (⚠️):** the Ollama free-tier limits (needed by S5); approve the S1 push.
- **Next sitting (S2):** start **T-010** (Claude Code worker) and **T-014** (`agy`) in parallel. The coordinator then does T-011 → T-012, and T-013 (Claude Code worker) follows T-011. By the end of S2, the v0 agent chats in the terminal (`make chat`).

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
