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
- [ ] `make verify` passes; no network, no LLM in the tests
- [ ] Every finding code has a test, using real cases from the video set where they fit
- [ ] v0 tickets are read from `issue_refund_ticket`'s `refund_amount` argument; a v1 `Ticket` JSON output is read too
- [ ] `ExactMoneyMetric.measure` works on an `LLMTestCase` and sets score, success, reason, severity
- [ ] `docs/severity.md` maps all 7 DeepEval metrics plus this one to a severity

## Out of scope
- Running the agent; judged metrics (T-030/T-031); the compare report (T-033).

## Concepts to document (in Handoff → Concepts)
- Code-checked vs judge-checked metrics
- Severity-weighted errors (why one overpayment outweighs ten slow answers)
- Custom DeepEval metrics (`BaseMetric`)

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
