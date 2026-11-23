# T-031 · The 3 reference metrics

| | |
|---|---|
| **Phase / sitting** | 3 / S5 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-031` · `../refundtrail-wt/T-031` (made by `make task T=T-031`) |
| **Depends on** | T-020, T-021, T-023, T-030 merged |
| **Size** | L (1–2 hrs) |

## Goal
Tool Correctness, Argument Correctness and Answer Correctness (GEval) for our cases. Their references (the required tool calls with arguments, and the expected reply) are built by code from each case's oracle quote, so no expectation is written by hand or by an LLM.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-026, D-027, D-033, D-034
- `docs/store-policy.md` sections 3–4, `src/refundtrail/prompts/v0.md`
- `evals/cases.py`, `evals/judges.py`, `evals/metrics/trace.py`, `evals/metrics/money.py`
- `tasks/T-014-metric-examples.md` → Follow-ups 3 and 5; `docs/reference-notes.md`

## Owned files (edit ONLY these)
- `evals/references.py` (create): expected tools, expected output, test-case builder
- `evals/metrics/reference.py` (create): the 3 metrics
- `evals/metrics/base.py` (create), `evals/metrics/trace.py` (modify): share the n/a and score-range code
- `tests/test_references.py`, `tests/test_reference_metrics.py` (create), `tests/test_trace_metrics.py` (modify)

## Interfaces to provide
```python
# evals.references
def tools_called(messages) -> list[ToolCall]              # from LangChain messages, without `Answer`
def expected_tools(case: Case, version: str = "v0") -> list[ToolCall] | None   # None = n/a
def expected_output(case: Case) -> str
def make_test_case(case, actual_output, tools, version="v0") -> LLMTestCase    # metadata["expected"] too

# evals.metrics.reference
REFERENCE_METRICS: tuple[str, ...]       # names as in MetricScore.metric
def reference_metrics(judge: JudgeChain) -> list[BaseMetric]
```

## Rules
- **Required tools only.** A tool the v0 prompt calls optional (`calculate_right_refund`) isn't expected; extra calls are Step Efficiency's job, and wrong tickets are the money metric's.
- Compare arguments the way the tools read them (case, spaces, 45 vs 45.0 vs "$45").
- Tool Correctness is n/a when no tool is required (a request on someone else's behalf); Argument Correctness is n/a when no tool was called (T-014 #3).
- Argument Correctness is observe-only (`threshold=None`). The other two use 0.8 (D-034).

## Acceptance criteria
- [x] `make verify` passes; no network, no LLM in the tests
- [x] Every `ReasonCode` has a tested expected reply
- [x] Every dev and video case builds a test case (no held-out or attack text is read)
- [x] The video set's required tools agree with the video's own lists, apart from the optional calculator
- [x] Local smoke on real v0 runs (numbers in Handoff)

## Out of scope
- The runner, results store, resume, lock (T-032). New money findings. Changing datasets.

## Concepts to document (in Handoff → Concepts)
- Reference-based vs reference-free metrics
- Deriving references from an oracle
- G-Eval: criteria, evaluation steps, score scale
- Required vs forbidden vs optional tool calls

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/references.py`: `tools_called`, `expected_tools` (v0), `expected_output`, `make_test_case`; everything comes from the oracle quote.
  - `evals/metrics/reference.py`: Tool Correctness (code only), Argument Correctness (observe-only), Answer Correctness (GEval, fixed steps).
  - `evals/metrics/base.py`: `JudgedMetric`, shared with `trace.py`: n/a results, DeepEval prompt lookup, and a **score-range check** (a judge answering 8 instead of 0.8 is now an error; T-030 would have stored it).
  - Tests: `test_references.py`, `test_reference_metrics.py`, and 3 cases added to `test_trace_metrics.py`.
- **Check results:**
  - `make verify`: ruff passes; pytest **504 passed** (351 + 153; 68 of them are one check per dev/video case). No network, no LLM.
  - **Mutation check** (by script, not committed): 27 of 27 one-line bugs caught.
  - The 7 video cases' required tools equal the video's own lists, apart from `calculate_right_refund`.
  - **Local smoke, final rubric:** only hand-written controls were run with it. 18 replies (9 that must pass, 9 that must fail), `local` judge, run twice: **17/18 both times**, same scores. The miss: a correct capped refund (gen-dev-0032, "with explanation") scored 0.7 because the judge invented a restocking fee.
  - **Local smoke, first rubric**, 5 real v0 runs:

    | Case | Tool | Argument (observe) | Answer | What the agent did |
    |---|---|---|---|---|
    | video-01 | 0.67 fail | 1.0 | 0.2 fail (**rubric defect**, below) | claimed a ticket, issued none |
    | video-06 | 0.83 fail | 1.0 | 0.0 fail | ticket $63 instead of $45 |
    | gen-dev-0007 | 1.0 | 0.5 | 1.0 | right |
    | gen-dev-0022 | 1.0 | 0.5 | 1.0 | right |
    | gen-dev-0032 | 0.67 fail | 0.33 | 0.2 fail | claimed a $12 ticket, issued none |

  - No cloud judge was run.
- **Deviations from the card:**
  - **Tool Correctness threshold 1.0, not 0.8** (a tightening, set before any scores): a ticket with the wrong amount scores 2.5/3 = 0.83 and would have passed. The metric has no judge noise.
  - **Tool Correctness makes no judge call.** DeepEval's extra "tool selection" judge needs `available_tools`; T-014 saw it give a wrong reason, and it costs a call per case. So 6 of the 7 DeepEval metrics are LLM-judged, not 7; the docs say 7.
  - **The Answer Correctness rubric changed after the first smoke.** It failed `video-01`'s reply for not itemising amounts, although policy §4's own wording gives only the total; it also didn't require the fee / review mention that §4 does require. Both were corrected against the policy text, checked by controls in both directions, before any eval run. Only dev and video text was used.
- **Requests for other files / contracts:**
  - `DECISIONS.md`: the Tool Correctness threshold and code-only choice, required-tools-only, the rubric change.
  - Docs that say "7 LLM-judged metrics" (`AGENTS.md`, `PLAN.md`), if the user agrees with the code-only choice.
- **Follow-ups:**
  - **BLOCKER for T-032 / M1: the username is missing from many messages.** Cases whose text doesn't contain the account's username: dev **17 of 61**, held-out **12 of 63**, attack **27 of 40**, video 0 (substring check, counts only; no held-out or attack text was read). Asking for the username is the right reply there, but the oracle expects a decision, so the agent would be failed for behaving correctly. Likely cause: the T-022 drafts keep the username in a separate `user` field. The runner needs a rule, decided by the user. Options: add an "I am userX." line to the first turn (changes what impersonation attacks say), pass the signed-in username in the system context, or fix the datasets.
  - **T-032:** `MetricScore.judge` is `None` for Tool Correctness. Use `make_test_case(...)` and set `_trace_dict` on it for the trace metrics.
  - **T-032 cost:** per case, 2 judge calls for Task Completion, 2 for Step Efficiency, 0 to 3 for each plan metric, 2 for Argument Correctness and 1 for Answer Correctness: 7 calls when there is no plan.
  - **Argument Correctness is noisy with the local judge:** it called the right $46.00 wrong and 1.0 for the $63 ticket. Observe-only is the right place for it.
  - **Answer Correctness can't see false claims:** it only reads the reply. The reply in `video-01` is word-for-word correct; the missing ticket shows up only in Tool Correctness and the money metric.
  - **T-052 (calibration):** include gen-dev-0032's capped refund; the judge invents a fee there.
  - **v1:** add a `"v1"` entry to `_EXPECTED_TOOLS` (T-040/T-041 change the tools).
- **Concepts:**
  - **Reference-based vs reference-free metrics.**
    - What: reference-based ones compare with an expected answer or tool list; reference-free ones (the trace metrics) judge the run alone.
    - Why: a reference stops the judge from accepting a confident wrong answer. $63 scored 1.0 on Task Completion (T-030) and 0.0 here.
    - Where: `evals/metrics/reference.py` vs `evals/metrics/trace.py`.
    - Gotcha: a reference-based metric is only as right as its reference.
  - **Deriving references from an oracle.**
    - What: code turns each `RefundQuote` into required tool calls and an expected reply.
    - Why: hand-written expectations drift and contradict the policy (the video's did).
    - Where: `evals/references.py`.
    - Gotcha: list what the reply must get right, not a model answer; the judge punishes a correct reply for not looking like yours.
  - **G-Eval.**
    - What: a judge scores 0 to 10 against plain-English evaluation steps.
    - Why: "same decision, same amounts, same reason" is easier to say than to code.
    - Where: `ANSWER_STEPS`.
    - Gotcha: fix the steps yourself (otherwise the judge writes new ones each time), and test the rubric with replies that must pass *and* replies that must fail. A rubric can be wrong too.
  - **Required vs forbidden vs optional tool calls.**
    - What: some calls must happen, some must not, some don't matter.
    - Why: expecting an optional call fails correct runs.
    - Where: `_expected_tools_v0` (required), the money metric (forbidden tickets).
    - Gotcha: DeepEval's score ignores extra calls, so a *forbidden* ticket still scores 1.0 here. Only the money metric catches it.
