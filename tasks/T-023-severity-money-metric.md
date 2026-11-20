# T-023 · Severity taxonomy + the exact-money metric

| | |
|---|---|
| **Phase / sitting** | 2 / S4 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-023` · `../refundtrail-wt/T-023` (made by `make task T=T-023`) |
| **Depends on** | T-020 (oracle), T-021 (`Case`) merged |
| **Size** | M (about 1 hr) |

## Goal
A code-only DeepEval metric, `ExactMoneyMetric`, that reads the tickets an agent run issued (from `LLMTestCase.tools_called`) and compares them with the oracle's `RefundQuote`: right account, right total in cents, a ticket exactly when one is required. Each mismatch gets a severity (critical / high / medium / low), and a written taxonomy says how every other metric's failure maps to a severity, so T-033 can report a critical error rate.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-009, D-025, D-031
- `src/refundtrail/contracts.py` (`Severity`, `MetricScore`, `RefundQuote`, `Ticket`)
- `src/refundtrail/tools/v0.py` (`issue_refund_ticket` trusts the LLM's amount)
- `evals/oracle.py`, `evals/cases.py`

## Owned files (edit ONLY these)
- `evals/severity.py` (create): `METRIC_SEVERITY`, `worst()`
- `evals/metrics/__init__.py`, `evals/metrics/money.py` (create)
- `docs/severity.md` (create): the taxonomy
- `tests/test_money_metric.py`, `tests/test_severity.py` (create)

## Interfaces to provide
```python
# evals.metrics.money
class IssuedTicket(BaseModel):     # what one ticket call did, whatever the tool version
    username: str
    net_cents: int | None          # None = an amount that isn't a number
    needs_human_review: bool | None  # None = the tool doesn't say (v0)
class Finding(BaseModel):          # code: "overpaid", "missing_ticket", …; severity; message
def tickets_from_tools(tools_called: Sequence[ToolCall]) -> list[IssuedTicket]
def check_money(expected: RefundQuote, tickets: Sequence[IssuedTicket]) -> list[Finding]
class ExactMoneyMetric(BaseMetric):  # expected quote from test_case.metadata["expected"]
    severity: Severity | None        # the worst finding, None when clean
```

## Acceptance criteria
- [x] `make verify` passes; no network, no LLM in the tests
- [x] Every finding code has a test, using real cases from the video set where they fit
- [x] v0 tickets are read from `issue_refund_ticket`'s `refund_amount` argument; a v1 `Ticket` JSON output is read too
- [x] `ExactMoneyMetric.measure` works on an `LLMTestCase` and sets score, success, reason, severity
- [x] `docs/severity.md` maps all 7 DeepEval metrics plus this one to a severity

## Out of scope
- Running the agent; judged metrics (T-030/T-031); the compare report (T-033).

## Concepts to document (in Handoff → Concepts)
- Code-checked vs judge-checked metrics
- Severity-weighted errors (why one overpayment outweighs ten slow answers)
- Custom DeepEval metrics (`BaseMetric`)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/metrics/money.py`: `IssuedTicket`, `Finding`, `tickets_from_tools` (reads v0's `refund_amount` argument and a v1 `Ticket` returned as JSON, a dict or a model), `check_money`, and `ExactMoneyMetric` (a DeepEval `BaseMetric`, no judge, reads the oracle quote from `test_case.metadata["expected"]`).
  - `evals/severity.py`: `METRIC_SEVERITY` for the 7 judged metrics, `severity_of(MetricScore)`, `worst()`.
  - `docs/severity.md`: the four levels, the 8 money findings, the per-metric table and the reasons.
  - `tests/test_money_metric.py` (31 tests), `tests/test_severity.py` (13 tests).
- **Check results:**
  - `make verify`: ruff passes; pytest **281 passed** (237 + 44).
  - **Mutation check** (by hand, not committed): 10 one-line bugs in `money.py` (`>` vs `>=` on both sides, the review flag, the split count, half-even rounding, low findings failing the metric, negative amounts, the wrong-account check, v0's success text, username normalisation). The tests caught all 10.
  - The v0 baseline's real failure (user126 ticketed $63 instead of $45) scores 0.0 with severity **critical**.
- **Deviations from the card:**
  - A ticket with an unusable amount (`"abc"`, NaN, negative) gives `invalid_amount` (critical) plus `underpaid`, not `missing_ticket`: a ticket exists, and its amount counts as $0.
  - `review_skipped` can only fire on v1: v0 tickets don't carry a review flag (`needs_human_review=None`).
  - A v0 call counts as a ticket only when its output has v0's success text, so a call that failed argument validation isn't counted.
- **Requests for other files / contracts:** none. The coordinator records D-033 (the taxonomy).
- **Follow-ups:**
  - **T-032:** put `expected.model_dump(mode="json")` in `LLMTestCase.metadata["expected"]`, and copy `metric.severity` into `MetricScore.severity` (judge `None`).
  - **T-041/T-044:** the v1 ticket tool must keep the name `issue_refund_ticket` and return the `Ticket` (JSON or dict) when it issues one, and something without `ticket_id` when it refuses.
  - **T-033:** critical error rate = share of cases whose `worst(severity_of(row) for row in case rows)` is critical.
- **Concepts:**
  - **Code-checked vs judge-checked metrics.**
    - What: some properties can be checked exactly by code (the ticket total in cents); others need a judge (is the explanation clear?).
    - Why: a judge can misread $45 vs $63, and it drifts between runs (T-014). Money is too important for that, so code checks it against the oracle.
    - Where: `evals/metrics/money.py`; `judge=None` in its `MetricScore` rows.
    - Gotcha: a code check is only as good as its reading of the trace. A v0 call that failed validation must not count as a ticket, hence the success-text check.
  - **Severity-weighted errors.**
    - What: failures ranked critical / high / medium / low, reported as a critical error rate next to pass rates.
    - Why: a pass rate treats one overpayment like one slow answer. A version that's faster but overpays once in 50 cases is worse, and only severity shows it.
    - Where: `evals/severity.py`, `docs/severity.md`.
    - Gotcha: severities are a judgement call, so they're written down (D-033) before any results exist; picking them after seeing the numbers would bias the comparison.
  - **Custom DeepEval metrics.**
    - What: subclass `BaseMetric`, implement `measure` / `a_measure` / `is_successful` and a `__name__` property; set `score`, `reason`, `success`.
    - Why: it plugs into the same `evaluate()` runs and reports as the 7 built-in metrics.
    - Where: `ExactMoneyMetric`.
    - Gotcha: the metric needs the expected answer per case, but a metric object is shared across cases; reading it from `test_case.metadata` keeps one metric instance for the whole run.
