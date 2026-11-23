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
- [ ] `make verify` passes; no network, no LLM in the tests
- [ ] Every `ReasonCode` has a tested expected reply
- [ ] Every dev and video case builds a test case (no held-out or attack text is read)
- [ ] The video set's required tools agree with the video's own lists, apart from the optional calculator
- [ ] Local smoke on real v0 runs (numbers in Handoff)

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
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
