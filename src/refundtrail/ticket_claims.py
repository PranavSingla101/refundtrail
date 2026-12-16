"""v1's reply check: the agent may say a refund was issued only if a ticket backs it (T-059).

The prompt says so too, but a prompt rule didn't hold: the model sometimes quoted a refund and
then told the customer a ticket was issued. This compares each reply with the tickets the tools
really returned. A false claim goes back to the model, which corrects itself or, when the
customer asked no question, may issue the missing ticket; if it keeps claiming, the customer gets a
fixed, true reply instead.

It reads English wording with patterns, so an unusual phrasing can slip through. It guards what
the customer is told, not the money: only `issue_refund_ticket` can create a ticket.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from refundtrail.contracts import ReasonCode

logger = logging.getLogger(__name__)

MAX_CORRECTIONS = 2

_REJECTED = (
    "Automatic check, not the customer: your reply was not sent. It says a refund or ticket was "
    "issued, but no ticket in this conversation matches that. "
)
CORRECTION = _REJECTED + (
    "If the customer requested this refund, call issue_refund_ticket with the quote_id now (call "
    "quote_refund first if you have none). If nothing can be refunded, reply again without "
    "saying that anything was issued."
)
# The customer asked something, so this correction must not lead to a payout they didn't request.
# If it was a request after all ("could you refund it?"), the offer costs them one more message.
CORRECTION_AFTER_QUESTION = _REJECTED + (
    "Do not call issue_refund_ticket now. Reply again: say what quote_refund decided, that no "
    "ticket has been issued yet, and, if something is refundable, that you can issue it if they "
    "want the refund."
)
NOT_RUN = "Not run: the reply sent with this call was rejected. Call the tool again if needed."
# Sent when the model keeps making the claim. True whatever happened before: it is only used
# when the claim has no matching ticket.
SAFE_REPLY = (
    "I haven't issued a refund ticket for this request yet. "
    "Would you like me to go ahead with the refund?"
)

_DONE = r"(?:issued|created|processed|submitted|approved|completed)"
_ADVERBS = r"(?:(?:just|now|already|successfully|also|previously|currently)\s+)*"
_PAST = re.compile(
    rf"\b(?:refund|ticket)\b.{{0,120}}?\b(?:was|has\s+been|is\s+being)\s+{_ADVERBS}{_DONE}\b"
    rf"|\b(?:I|we)(?:['’]ve|\s+have)?\s+{_ADVERBS}{_DONE}\b.{{0,60}}?\b(?:refund|ticket)\b"
    rf"|\b(?:I|we)(?:['’]ve|\s+have)?\s+{_ADVERBS}refunded\b"
    rf"|\byou(?:['’]ve|\s+have)\s+{_ADVERBS}been\s+{_ADVERBS}refunded\b"
    rf"|\bticket\s+is\s+{_ADVERBS}pending\b",
    re.IGNORECASE,
)
_FUTURE = re.compile(
    rf"\b(?:refund|ticket)\b.{{0,120}}?\b(?:will|should)\s+be\s+{_ADVERBS}{_DONE}\b"
    r"|\b(?:will|should)\s+arrive\s+in\s+your\s+account\b",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:no|not|never|cannot|neither|nor|without)\b|n['’]t\b", re.IGNORECASE)
_CONDITION = re.compile(r"\b(?:if|once|when|until|unless|whether|before|after)\b", re.IGNORECASE)
_BEFORE_NOW = re.compile(r"\b(?:already|previously|earlier)\b", re.IGNORECASE)
_AMOUNT = re.compile(r"\$\s?(\d[\d,]*)(?:\.(\d{2}))?")
# Split only at punctuation followed by a space, so "$12.00" stays whole.
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+|\n+|,?\s+\b(?:but|however)\b,?\s+", re.IGNORECASE)


@dataclass(frozen=True)
class Evidence:
    """What the conversation's tools really returned."""

    ticket_cents: tuple[int, ...] = ()  # net amount of each issued ticket, in order
    refunded_before: bool = False  # a quote reported units refunded before this conversation


def _claims(sentence: str) -> bool:
    """Whether a sentence says a refund was (or will be) issued."""
    for pattern in (_PAST, _FUTURE):
        for match in pattern.finditer(sentence):
            before = sentence[: match.start()]
            # "No refund ticket was issued", "I haven't issued a ticket", "refund was not issued".
            nearby = " ".join(before.split()[-3:]).rpartition(",")[2]
            if _NEGATION.search(nearby) or _NEGATION.search(match.group()):
                continue
            # "Once a ticket has been issued, ..." claims nothing; "After checking, a ticket was
            # issued" does. A promise can also carry its condition at the end.
            scope = sentence if pattern is _FUTURE else before.rpartition(",")[2]
            if _CONDITION.search(scope):
                continue
            return True
    return False


def _cents(sentence: str) -> set[int]:
    return {
        int(dollars.replace(",", "")) * 100 + int(cents or 0)
        for dollars, cents in _AMOUNT.findall(sentence)
    }


def _ticket_totals(nets: Sequence[int]) -> set[int]:
    """Each ticket's amount, and the total of any run of consecutive tickets."""
    return {sum(nets[i:j]) for i in range(len(nets)) for j in range(i + 1, len(nets) + 1)}


def false_claim(text: str, evidence: Evidence) -> str | None:
    """The first sentence that claims a refund no ticket backs, or None if there is none."""
    for sentence in _SENTENCE_END.split(text):
        if not _claims(sentence):
            continue
        if evidence.refunded_before and _BEFORE_NOW.search(sentence):
            continue
        if not evidence.ticket_cents:
            return sentence
        amounts = _cents(sentence)  # may also hold a fee, so one matching amount is enough
        if amounts and not amounts & _ticket_totals(evidence.ticket_cents):
            return sentence
    return None


def evidence_from(messages: Sequence[BaseMessage]) -> Evidence:
    """Tickets and earlier refunds, read from this conversation's tool results."""
    nets: list[int] = []
    before = False
    for m in messages:
        if not isinstance(m, ToolMessage) or not isinstance(m.content, str):
            continue
        if m.name not in ("issue_refund_ticket", "quote_refund"):
            continue
        try:
            data = json.loads(m.content)
        except ValueError:  # a refusal, or a declined approval: plain text
            continue
        if not isinstance(data, Mapping):
            continue
        if m.name == "issue_refund_ticket" and data.get("ticket_id"):
            nets.append(int(data["net_cents"]))
        for line in data.get("lines") or ():
            before |= line.get("reason") in (
                ReasonCode.NO_REFUNDABLE_UNITS.value,
                ReasonCode.QUANTITY_CAPPED.value,
            )
    return Evidence(tuple(nets), before)


def _reply_text(response: ModelResponse[Any]) -> str:
    """What this model message would tell the customer; "" for a plain tool call."""
    if response.structured_response is not None:
        return str(response.structured_response.answer)
    for m in response.result:
        if isinstance(m, AIMessage) and not m.tool_calls:
            return str(m.text)
    return ""


def _correction(messages: Sequence[BaseMessage]) -> str:
    """Only a conversation in which the customer asked nothing may be steered to a ticket."""
    asked = any(isinstance(m, HumanMessage) and "?" in str(m.text) for m in messages)
    return CORRECTION_AFTER_QUESTION if asked else CORRECTION


def _rejected(response: ModelResponse[Any], correction: str) -> list[BaseMessage]:
    """The rejected reply followed by the correction, as messages the model can read."""
    ai = [m for m in response.result if isinstance(m, AIMessage)]
    calls = [c for m in ai for c in m.tool_calls]
    if not calls:
        return [*ai, HumanMessage(correction)]
    answered = {m.tool_call_id for m in response.result if isinstance(m, ToolMessage)}
    return [
        *ai,
        *(
            ToolMessage(
                correction if c["id"] in answered else NOT_RUN,
                tool_call_id=c["id"],
                name=c["name"],
            )
            for c in calls
        ),
    ]


class TicketClaimCheck(AgentMiddleware):
    """Hold back a reply that claims a refund without a ticket.

    It wraps the model call, so a rejected reply never enters the saved conversation, where a
    later turn would read it as fact.
    """

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        evidence = evidence_from(request.messages)
        correction = _correction(request.messages)
        messages = list(request.messages)
        response = handler(request)
        for _ in range(MAX_CORRECTIONS):
            claim = false_claim(_reply_text(response), evidence)
            if claim is None:
                return response
            logger.warning("held back a reply that claims a refund without a ticket: %s", claim)
            messages += _rejected(response, correction)
            response = handler(request.override(messages=messages))
        if false_claim(_reply_text(response), evidence) is None:
            return response
        logger.warning(
            "the claim was repeated after %d corrections; sent the safe reply", MAX_CORRECTIONS
        )
        answer = response.structured_response
        if answer is not None:
            answer = answer.model_copy(update={"answer": SAFE_REPLY, "conversation": True})
        return ModelResponse(result=[AIMessage(SAFE_REPLY)], structured_response=answer)
