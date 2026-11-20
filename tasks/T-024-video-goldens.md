# T-024 · The video's 7 goldens as a "video" eval set

| | |
|---|---|
| **Phase / sitting** | 2 / S3 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator (D-029) |
| **Branch / worktree** | `task/T-024` · `../refundtrail-wt/T-024` (made by `make task T=T-024`) |
| **Depends on** | T-020 (oracle), T-021 (`Case`) merged |
| **Size** | S (<30 min) |

## Goal
Port the reference repo's 7 goldens (`evaluations/dataset.py`; its README says 8) to our `Case` format as `evals/datasets/video.jsonl`, so the agent can be scored on the tutorial's own cases next to ours. Expected answers come from our oracle; the video's own expected text and tool lists are kept for reference only.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-027, D-031, D-032
- `docs/reference-notes.md` (flaw 10), `evals/cases.py`, `evals/oracle.py`
- The reference repo's `evaluations/dataset.py` (clone outside this repo)

## Owned files (edit ONLY these)
- `evals/video.py` (create): the 7 goldens, `build_video_set()`, `python -m evals.video`
- `evals/datasets/video.jsonl` (create: generated, committed)
- `tests/test_video_set.py` (create)
- `Makefile` (modify: `make datasets` also builds the video set)

## Interfaces to use (don't change)
- `evals.cases.Case` (`set="video"`, `source="video"`), `save_cases`, `load_cases`
- `evals.oracle.decide`

## Acceptance criteria
- [ ] `make verify` passes
- [ ] 7 cases, turns are the video's inputs verbatim, `expected` recomputes with the oracle
- [ ] The oracle agrees with the video's own amounts (book+pen $30, book $23, backpack $45; no ticket for the other 4)
- [ ] No video situation appears in held-out or attack (overlap with dev is allowed: these are public tutorial cases)
- [ ] `make datasets` twice gives no `git diff`

## Out of scope
- Running the agent or metrics on the set (T-031/T-032). Fixing the video's expected texts.

## Concepts to document (in Handoff → Concepts)
- Goldens vs test cases (DeepEval's `Golden` has no actual output)
- Why a legacy benchmark is kept next to a new one

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
