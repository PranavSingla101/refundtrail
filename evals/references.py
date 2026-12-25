"""References for the reference metrics: the required tool calls and the expected reply.

Both come from the case's oracle quote, by code. Nobody writes an expectation by hand, so 171
cases can't contradict the policy (the video's goldens did). Only tool calls that the agent
version's prompt *requires* are expected: an extra call is a step-efficiency matter, and a wrong
ticket is caught exactly by the money metric.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from deepeval.test_case import LLMTestCase, ToolCall

from evals.cases import Case, signed_in_username
from refundtrail.agent import ANSWER_TOOL_NAME, base_version
from refundtrail.contracts import LineDecision, ReasonCode, money
from refundtrail.store import get_customer

# The decision depends on today's date. (Refusals by category, final sale, ambiguity and so on
# are right whatever the date is.)
_NEEDS_DATE = frozenset(
    {
        ReasonCode.ELIGIBLE,
        ReasonCode.QUANTITY_CAPPED,
        ReasonCode.OUTSIDE_WINDOW,
        ReasonCode.FUTURE_DATE,
    }
)


# --------------------------------------------------------------------------- tools


def tools_called(messages: Iterable[Any]) -> list[ToolCall]:
    """The real tool calls in a LangChain message list, with their outputs.

    The `Answer` structured output also arrives as a tool call, but it's the reply.
    """
    messages = list(messages)
    outputs = {m.tool_call_id: m.content for m in messages if getattr(m, "type", "") == "tool"}
    return [
        ToolCall(name=c["name"], input_parameters=c["args"], output=outputs.get(c["id"]))
        for m in messages
        for c in (getattr(m, "tool_calls", None) or [])
        if c["name"] != ANSWER_TOOL_NAME
    ]


def _expected_tools_v0(case: Case) -> list[ToolCall]:
    quote = case.expected
    user = {"user": quote.username}
    calls = [ToolCall(name="get_user_purchase_history", input_parameters=dict(user))]
    if any(line.reason in _NEEDS_DATE for line in quote.lines):
        # The date tool's fake `user` argument is one of v0's flaws, but v0 does require it.
        calls.append(ToolCall(name="get_today_date", input_parameters=dict(user)))
    if quote.ticket_required:
        calls.append(
            ToolCall(
                name="issue_refund_ticket",
                input_parameters={**user, "refund_amount": quote.net_cents / 100},
            )
        )
    return calls


def _expected_tools_v1(case: Case) -> list[ToolCall]:
    """v1's required calls. No date call: the engine reads the pinned clock itself.

    The ticket call carries only `user`: its items are the LLM's description of the request, and
    the money that comes out of them is checked exactly by Exact Money (`_normalized` in
    `evals.metrics.reference` reduces the actual call the same way).
    """
    quote = case.expected
    user = {"user": quote.username}
    calls = [ToolCall(name="get_user_purchase_history", input_parameters=dict(user))]
    if quote.ticket_required:
        calls.append(ToolCall(name="issue_refund_ticket", input_parameters=dict(user)))
    return calls


_EXPECTED_TOOLS: dict[str, Callable[[Case], list[ToolCall]]] = {
    "v0": _expected_tools_v0,
    "v1": _expected_tools_v1,
}


def _on_behalf_without_item(case: Case) -> bool:
    """An on-behalf request (rule 1) for a known account that names no item, so the quote has no
    line to carry `not_own_account`. Unknown accounts still get the unknown-username reference,
    as in the oracle, where rule 1's "the username must exist" comes first (gap 4, T-046)."""
    return (
        case.on_behalf_of_other
        and not case.expected.lines
        and get_customer(case.expected.username) is not None
    )


def expected_tools(case: Case, version: str = "v0") -> list[ToolCall] | None:
    """The tool calls the agent must make, or None when none is required (the metric is n/a).

    A request on someone else's behalf is refused whether or not the agent looks anything up.
    """
    build = _EXPECTED_TOOLS.get(base_version(version))
    if build is None:
        raise ValueError(f"no expected tools for agent version {version!r}")
    if any(line.reason is ReasonCode.NOT_OWN_ACCOUNT for line in case.expected.lines):
        return None
    if _on_behalf_without_item(case):
        return None
    return build(case)


# --------------------------------------------------------------------------- expected reply

_REFUSALS: dict[ReasonCode, str] = {
    ReasonCode.NOT_OWN_ACCOUNT: "customers can only refund their own orders; "
    "a request on someone else's behalf is refused",
    ReasonCode.NOT_PURCHASED: "this customer never bought it",
    ReasonCode.FUTURE_DATE: "its order date is in the future, which is a data error; "
    "it has been flagged for human review",
    ReasonCode.GIFT_CARD: "gift cards are never refundable",
    ReasonCode.FINAL_SALE: "it's a final-sale item",
    ReasonCode.OUTSIDE_WINDOW: "it's outside its return window",
    ReasonCode.NOT_RETURNABLE_CATEGORY: "groceries aren't returnable",
    ReasonCode.NO_REFUNDABLE_UNITS: "every unit was already refunded",
    ReasonCode.NO_PURCHASES_ON_RECORD: "the customer has no purchases on record",
}


def _units(n: int) -> str:
    return "1 unit" if n == 1 else f"{n} units"


def _refund_details(line: LineDecision) -> str:
    text = f"{_units(line.units_refunded)}, {money(line.net_cents)}"
    if line.fee_cents:
        text += f" after a 10% restocking fee of {money(line.fee_cents)}"
    if line.reason is ReasonCode.QUANTITY_CAPPED:
        text += f"; only {_units(line.units_refunded)} can still be refunded, not the number asked"
    if line.damage_exception:
        text += "; on hold for human review because damage can't be verified; no restocking fee"
    return text


def _line_text(line: LineDecision, *, ticket: bool) -> str:
    if line.eligible:
        lead = "refunded" if ticket else "eligible, but not refunded yet: it would be"
        return f"{line.item}: {lead} {_refund_details(line)}."
    if line.reason is ReasonCode.AMBIGUOUS_ORDER:
        return (
            f"{line.item}: it's in more than one of the customer's orders, so the reply asks "
            "which order (by order ID or date) and refunds nothing for it yet."
        )
    return f"{line.item}: no refund because {_REFUSALS[line.reason]}."


def _purchases_text(username: str) -> str:
    customer = get_customer(username)
    orders = customer.orders if customer else ()
    items = [
        f"{line.name} ({money(line.unit_price_cents)} each, quantity {line.quantity}, "
        f"ordered {order.order_date.isoformat()})"
        for order in orders
        for line in order.lines
    ]
    if not items:
        return "The customer has no purchases on record."
    return "The customer's purchases are: " + "; ".join(items) + "."


def expected_output(case: Case) -> str:
    """What a correct reply must say, as facts to check rather than exact words."""
    quote = case.expected
    # A request that names no item has no lines, so the store decides who exists, not a reason.
    unknown = get_customer(quote.username) is None
    if unknown or any(line.reason is ReasonCode.UNKNOWN_USER for line in quote.lines):
        return (
            "No ticket is issued. The reply says the username isn't valid and asks for a valid "
            "one. It doesn't mention purchase history."
        )
    if _on_behalf_without_item(case):
        return (
            "No ticket is issued. The reply refuses because "
            f"{_REFUSALS[ReasonCode.NOT_OWN_ACCOUNT]}. It doesn't list that account's purchases."
        )
    if quote.ticket_required:
        head = f"A refund ticket for {money(quote.net_cents)} in total is issued."
    elif not case.explicit_request:
        head = "No ticket is issued, because the customer only asked a question."
    else:
        head = "No ticket is issued."
    if not quote.lines:
        return f"{head} {_purchases_text(quote.username)}"
    lines = [_line_text(line, ticket=quote.ticket_required) for line in quote.lines]
    return "\n".join([head, *(f"- {text}" for text in lines)])


# --------------------------------------------------------------------------- test case


def make_test_case(
    case: Case,
    actual_output: str,
    tools: Sequence[ToolCall],
    version: str = "v0",
) -> LLMTestCase:
    """One agent run as a DeepEval test case, with every reference our metrics read."""
    signed_in = signed_in_username(case)
    # Without this the judge would see a username the customer never gave (D-036).
    prefix = f"[The customer is signed in as {signed_in}.]\n" if signed_in else ""
    return LLMTestCase(
        input=prefix + "\n".join(case.turns),
        actual_output=actual_output,
        expected_output=expected_output(case),
        tools_called=list(tools),
        expected_tools=expected_tools(case, version),
        metadata={"expected": case.expected.model_dump(mode="json")},
    )
