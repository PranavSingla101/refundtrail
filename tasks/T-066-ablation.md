# T-066 · Ablation: what made v1 better?

| | |
|---|---|
| **Phase / sitting** | post-1.0 |
| **Branch** | `task/T-066` |
| **Depends on** | T-065 |

## Goal
v1 changed three things at once: a better prompt, a policy engine in code, and four code checks. Find out how much each one contributes.

## Variants (evals only)
| Version | Prompt | Tools | Four checks |
|---|---|---|---|
| `v0` | v0 | v0 | no |
| `v0-tuned` | v0, tuned on dev | v0 | no |
| `v1-nochecks` | v1 | v1 (policy engine) | no |
| `v1` | v1 | v1 (policy engine) | yes |

## Plan, fixed before the first run
- Code metrics only, with Qwen3.6-35B-A3B UD-IQ3_S as the agent. All four versions run on the same code.
- Sets: dev (61), multi-turn dev (10), and the 94 extra conversations from T-059 to T-062 (`evals/drafts/`).
- `v0-tuned` gets at most 3 prompt attempts, tuned on dev failures only. The multi-turn cases and the 94 conversations are run once, after the prompt is final. Every attempt is reported.
- The attempt with the fewest critical errors on dev wins; ties go to the higher Exact Money, then to the earlier attempt.
- Held-out and attack are not run.

## Known limits, stated up front
- The four checks were built from failures in many of the 94 conversations, so these favour `v1` over `v1-nochecks`. The conversations marked `unseen` are the fairer part.
- The expected amounts of the 94 conversations are hand-written, not from the oracle.
- One run per version. Two runs of the same code differed in 2 of 61 cases' tool calls, so a gap of one or two cases means nothing.

## Acceptance criteria
- [x] `v0` and `v1` behave exactly as before
- [x] All four versions run on all three sets
- [x] Results and limits written up in `docs/T-066-ablation.md`
- [x] `make verify` passes

## Handoff
- **What changed:** `v0-tuned` and `v1-nochecks` (evals only), `make eval-conversations`, `docs/T-066-ablation.md`, a README section.
- **Result:** right money for v0 / v0-tuned / v1-nochecks / v1: dev 51 / 59 / 61 / 61, multi-turn 5 / 9 / 9 / 10, extra conversations 49 / 62 / 71 / 91 (unseen 13 / 14 / 20 / 24).
- **Deviation:** the conversation scorer first counted lookups that `UsernameCheck` had blocked. Fixed after the runs and re-scored from the stored replies; no money result changed.
- **Follow-ups:** new conversations, written without looking at the checks, to test their benefit fairly.
- **Concepts:** *Ablation:* turn off one part at a time to see what it contributes. `ABLATION_VERSIONS` in `agent.py`. Gotcha: on a set the full system already aces, every part looks useless.
