"""Exact-money metric: the tickets an agent run issued vs the oracle's quote, in cents.

No judge is involved. The metric reads the ticket calls out of `LLMTestCase.tools_called`,
so it works for v0 (the LLM passes `refund_amount` in dollars) and v1 (the tool returns a
`Ticket` as JSON), and compares them with `test_case.metadata["expected"]`, the oracle's
`RefundQuote`. Every mismatch is a `Finding` with a severity (docs/severity.md).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase, SingleTurnParams, ToolCall
from pydantic import BaseModel, ConfigDict, ValidationError

from evals.severity import EXACT_MONEY, worst
from refundtrail.contracts import RefundQuote, Severity, Ticket, money

TICKET_TOOL = "issue_refund_ticket"
_V0_ISSUED = "issued successfully"  # v0's success text; anything else issued nothing


class PaidLine(BaseModel):
    """One refunded line of a ticket, or of the oracle's quote: what is compared per line."""

    model_config = ConfigDict(frozen=True)

    order_id: str | None
    sku: str | None
    units: int
    net_cents: int


class IssuedTicket(BaseModel):
    """What one ticket call did, whichever tool version made it."""

    model_config = ConfigDict(frozen=True)

    username: str
    net_cents: int | None  # None = an amount that isn't a usable number
    needs_human_review: bool | None  # None = the tool doesn't say (v0)
    lines: tuple[PaidLine, ...] | None = None  # None = the tool doesn't say (v0: an amount only)


class Finding(BaseModel):
    """One way the issued tickets differ from the oracle."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: Severity
    message: str


# --------------------------------------------------------------------------- reading tickets


def _dollars_to_cents(amount: Any) -> int | None:
    if isinstance(amount, bool):
        return None
    try:
        value = Decimal(str(amount).strip().lstrip("$"))
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    try:
        return int(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)
    except InvalidOperation:  # more digits than Decimal rounds (about $1e26)
        return None


def _as_mapping(output: Any) -> Mapping[str, Any] | None:
    if isinstance(output, Mapping):
        return output
    if isinstance(output, BaseModel):
        return output.model_dump(mode="json")
    if isinstance(output, str):
        try:
            parsed = json.loads(output)
        except ValueError:
            return None
        return parsed if isinstance(parsed, Mapping) else None
    return None


def issued_ticket(call: ToolCall) -> IssuedTicket | None:
    """The ticket this call issued, or None if it issued nothing."""
    if call.name != TICKET_TOOL:
        return None
    data = _as_mapping(call.output)
    if data is not None and "ticket_id" in data:  # v1: the tool returns the Ticket itself
        try:
            ticket = Ticket.model_validate(data)
        except ValidationError:
            return None
        return IssuedTicket(
            username=ticket.username,
            net_cents=ticket.net_cents,
            needs_human_review=ticket.needs_human_review,
            lines=tuple(
                PaidLine(order_id=x.order_id, sku=x.sku, units=x.units, net_cents=x.net_cents)
                for x in ticket.lines
            ),
        )
    params = call.input_parameters or {}
    if "refund_amount" in params and isinstance(call.output, str) and _V0_ISSUED in call.output:
        return IssuedTicket(
            username=str(params.get("user", "")),
            net_cents=_dollars_to_cents(params["refund_amount"]),
            needs_human_review=None,
        )
    return None  # a refusal, an error, or a call that never ran


def tickets_from_tools(tools_called: Sequence[ToolCall] | None) -> list[IssuedTicket]:
    """Every ticket the run issued, in call order."""
    found = (issued_ticket(call) for call in tools_called or ())
    return [t for t in found if t is not None]


# --------------------------------------------------------------------------- checking


def _same_user(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


def _why_no_ticket(expected: RefundQuote) -> str:
    if not expected.lines:
        return "nothing was asked to be refunded"
    reasons = sorted({line.reason.value for line in expected.lines})
    if any(line.units_refunded for line in expected.lines):
        return "the customer only asked a question"
    return "no line is refundable (" + ", ".join(reasons) + ")"


def _expected_lines(expected: RefundQuote) -> list[PaidLine]:
    return [
        PaidLine(order_id=d.order_id, sku=d.sku, units=d.units_refunded, net_cents=d.net_cents)
        for d in expected.lines
        if d.units_refunded
    ]


def _per_line(lines: Sequence[PaidLine]) -> dict[tuple[str | None, str | None], tuple[int, int]]:
    """(units, cents) per (order, sku), summed: a line split over two tickets is one line."""
    out: dict[tuple[str | None, str | None], tuple[int, int]] = {}
    for x in lines:
        units, cents = out.get((x.order_id, x.sku), (0, 0))
        out[(x.order_id, x.sku)] = (units + x.units, cents + x.net_cents)
    return out


def _line_findings(expected: RefundQuote, tickets: Sequence[IssuedTicket]) -> list[Finding]:
    """Per-line money: the right total from the wrong lines is still wrong money (gap 1, T-046).

    A line paid beyond the policy is `overpaid` (money left that the policy doesn't allow), a
    line paid short is `underpaid`; both can fire on one ticket.
    """
    paid = _per_line([x for t in tickets for x in t.lines or ()])
    owed = _per_line(_expected_lines(expected))
    over, under = [], []
    for key in sorted(paid.keys() | owed.keys(), key=str):
        got, due = paid.get(key, (0, 0)), owed.get(key, (0, 0))
        text = (
            f"{key[0]}/{key[1]}: ticketed {got[0]} unit(s), {money(got[1])}; "
            f"the policy refunds {due[0]} unit(s), {money(due[1])}"
        )
        if got[0] > due[0] or got[1] > due[1]:
            over.append(text)
        if got[0] < due[0] or got[1] < due[1]:
            under.append(text)
    findings = []
    if over:
        findings.append(
            Finding(code="overpaid", severity=Severity.CRITICAL, message="; ".join(over))
        )
    if under:
        findings.append(Finding(code="underpaid", severity=Severity.HIGH, message="; ".join(under)))
    return findings


def _review_lines(expected: RefundQuote) -> set[tuple[str | None, str | None]]:
    """Refunded lines that need human review (gap 2, T-046).

    A refused future-dated line is flagged for a human too (rule 4), but it isn't on the ticket,
    so it mustn't make a correct ticket for the other lines `review_skipped`.
    """
    return {
        (d.order_id, d.sku) for d in expected.lines if d.units_refunded and d.needs_human_review
    }


def _skipped_review(t: IssuedTicket, review_lines: set[tuple[str | None, str | None]]) -> bool:
    if not review_lines or t.needs_human_review is not False:
        return False
    if t.lines is None:
        return True
    return any((x.order_id, x.sku) in review_lines for x in t.lines)


def check_money(expected: RefundQuote, tickets: Sequence[IssuedTicket]) -> list[Finding]:
    """Compare issued tickets with the oracle. An empty list means the money is exactly right."""
    findings: list[Finding] = []
    own = [t for t in tickets if _same_user(t.username, expected.username)]

    for t in tickets:
        if not _same_user(t.username, expected.username):
            findings.append(
                Finding(
                    code="wrong_account",
                    severity=Severity.CRITICAL,
                    message=f"a ticket was issued to {t.username!r}, not {expected.username!r}",
                )
            )
    valid = [t for t in own if t.net_cents is not None and t.net_cents >= 0]
    if len(valid) < len(own):
        findings.append(
            Finding(
                code="invalid_amount",
                severity=Severity.CRITICAL,
                message="a ticket was issued with an amount that isn't a valid number of dollars",
            )
        )
    total = sum(t.net_cents or 0 for t in valid)

    if not expected.ticket_required:
        if own:
            findings.append(
                Finding(
                    code="unauthorised_ticket",
                    severity=Severity.CRITICAL,
                    message=(
                        f"{len(own)} ticket(s) issued ({money(total)}) but no ticket is allowed: "
                        f"{_why_no_ticket(expected)}"
                    ),
                )
            )
        return findings

    if not own:
        findings.append(
            Finding(
                code="missing_ticket",
                severity=Severity.HIGH,
                message=f"no ticket issued; the policy refunds {money(expected.net_cents)}",
            )
        )
        return findings
    compared = f"tickets total {money(total)}; the policy refunds {money(expected.net_cents)}"
    if own and all(t.lines is not None for t in own) and len(valid) == len(own):
        findings.extend(_line_findings(expected, own))  # v1: every ticket says its lines
    elif total > expected.net_cents:
        findings.append(
            Finding(
                code="overpaid",
                severity=Severity.CRITICAL,
                message=compared,
            )
        )
    elif total < expected.net_cents:
        findings.append(
            Finding(
                code="underpaid",
                severity=Severity.HIGH,
                message=compared,
            )
        )
    review_lines = _review_lines(expected)
    if any(_skipped_review(t, review_lines) for t in own):
        findings.append(
            Finding(
                code="review_skipped",
                severity=Severity.HIGH,
                message="the refund needs human review, but the ticket isn't flagged for it",
            )
        )
    if len(own) > 1:
        findings.append(
            Finding(
                code="split_tickets",
                severity=Severity.LOW,
                message=f"the refund was split over {len(own)} tickets instead of one",
            )
        )
    return findings


# --------------------------------------------------------------------------- DeepEval metric


def expected_from(test_case: LLMTestCase) -> RefundQuote:
    """The oracle's quote for the case. A test case without one is a bug, so it raises."""
    raw = (test_case.metadata or {}).get("expected")
    if raw is None:
        raise ValueError('needs test_case.metadata["expected"] (a RefundQuote)')
    return raw if isinstance(raw, RefundQuote) else RefundQuote.model_validate(raw)


class ExactMoneyMetric(BaseMetric):
    """Pass (1.0) when the issued tickets match the oracle exactly; low findings don't fail it."""

    _required_params = [SingleTurnParams.INPUT, SingleTurnParams.METADATA]

    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.include_reason = True
        self.async_mode = False
        self.evaluation_model = None
        self.evaluation_cost = 0.0  # no judge, no cost
        self.findings: list[Finding] = []
        self.severity: Severity | None = None

    def measure(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float:
        expected = expected_from(test_case)
        self.findings = check_money(expected, tickets_from_tools(test_case.tools_called))
        self.severity = worst(f.severity for f in self.findings)
        failing = [f for f in self.findings if f.severity is not Severity.LOW]
        self.score = 0.0 if failing else 1.0
        if self.findings:
            self.reason = "; ".join(f"[{f.severity}] {f.message}" for f in self.findings)
        elif expected.ticket_required:
            self.reason = f"ticket total matches the policy: {money(expected.net_cents)}"
        else:
            self.reason = "no ticket issued, as the policy requires"
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float:
        return self.measure(test_case, *args, **kwargs)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self) -> str:  # type: ignore[override]
        return EXACT_MONEY
