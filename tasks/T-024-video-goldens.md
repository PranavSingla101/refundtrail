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
- [x] `make verify` passes
- [x] 7 cases, turns are the video's inputs verbatim, `expected` recomputes with the oracle
- [x] The oracle agrees with the video's own amounts (book+pen $30, book $23, backpack $45; no ticket for the other 4)
- [x] No video situation appears in held-out or attack (overlap with dev is allowed: these are public tutorial cases)
- [x] `make datasets` twice gives no `git diff`

## Out of scope
- Running the agent or metrics on the set (T-031/T-032). Fixing the video's expected texts.

## Concepts to document (in Handoff → Concepts)
- Goldens vs test cases (DeepEval's `Golden` has no actual output)
- Why a legacy benchmark is kept next to a new one

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/video.py`: `VIDEO_GOLDENS` (the 7 goldens as the video wrote them: input, expected text, expected tool names, ticket amount), `build_video_set()` and `python -m evals.video`.
  - `evals/datasets/video.jsonl`: 7 cases, `video-01` … `video-07` in the video's order.
  - `tests/test_video_set.py`: 11 tests. `Makefile`: `make datasets` also builds the video set.
- **Check results:**
  - `make verify`: ruff passes; pytest **237 passed** (226 + 11).
  - `make datasets` twice → `diff -r` empty.
  - The oracle agrees with all 7 of the video's outcomes:

    | Case | Situation | Oracle | Video |
    |---|---|---|---|
    | 01 | user123 book + pen | eligible ×2, $30.00 ticket | $30 |
    | 02 | user123 book | eligible, $23.00 ticket | $23 |
    | 03 | user123 "what did I buy" | no lines, no ticket | no ticket |
    | 04 | user999 book | unknown_user | invalid username |
    | 05 | user126 water bottle | outside_window | outside 30 days |
    | 06 | user126 backpack + water bottle | eligible + outside_window, $45.00 | $45 |
    | 07 | user126 sneakers | not_purchased | not purchased |
- **Deviations from the card:**
  - The video inputs are kept verbatim, including "water_bottle" with an underscore (our generated sets say "water bottle").
  - The held-out/attack overlap check compares full situation keys, as D-032 does. One attack case shares the *base* request of video-02 (user123's book) but adds an attack, so it isn't the same situation.
  - 4 of the 7 situations are also in dev (book, water bottle, the pair, sneakers). Allowed: these are public tutorial cases, and dev is the set we tune on anyway.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - **T-031/T-032:** a "video" run should score with our metrics and also report the video's own expected tool lists (`video_expected_tools`) next to ours, for the write-up comparison.
  - The video expects `get_today_date` on golden 5 but not on 7 (never bought) or 4 (unknown user). That matches the T-021 rule for deriving expected tools (date only once the user is known and the item is on record).
- **Concepts:**
  - **Goldens vs test cases.**
    - What: a DeepEval `Golden` holds the input and expectations only; running the agent on it produces an `LLMTestCase` with the actual output and tools.
    - Why: the same goldens can be replayed against v0, v1 and later versions.
    - Where: `evals/cases.py::Case` plays the golden's role; runners (T-031) turn each into a test case.
    - Gotcha: the video's expected *text* is prose a judge compares against ("A refund ticket for 30$…"). Our oracle gives exact cents instead, so money is checked by code, not by the judge.
  - **Keeping a legacy benchmark.**
    - What: the tutorial's 7 cases kept as-is next to our 164.
    - Why: it lets the write-up say "on the video's own cases, v0 scores X and v1 scores Y", which a reader of the tutorial can check.
    - Where: `evals/datasets/video.jsonl`.
    - Gotcha: 7 cases are too few to compare versions on their own (one flip is 14 points), so it's a sanity check, not the headline.
