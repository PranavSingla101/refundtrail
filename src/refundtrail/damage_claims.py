"""v1's quote check: a damage claim the customer made must not be lost on the way (T-059).

Damage reported in one message and the username given in the next: the model quoted the item
without `claims_damage`, so the customer was refused money they were owed. When a quote leaves
out a claim, this sends it back to the model once. The model still decides which item the claim
belongs to and fills in the quote; code only points at the customer's own sentence. Damage that
isn't said to have *arrived* that way (policy rule 9) is left to the model.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

logger = logging.getLogger(__name__)

QUOTE_TOOL_NAME = "quote_refund"
# Sent without the rejected call: shown its own call, the model copied it field for field (5 of 5).
CORRECTION = (
    "Automatic check, not the customer: your quote_refund call was not run, because it left out "
    'what the customer said earlier: "{said}" That reports an item that arrived damaged or '
    "defective. Call quote_refund again and pass that item as "
    '{{"name": "<item>", "claims_damage": true}}. Set claims_damage only for the item the '
    "customer meant; if your call did not include that item, repeat it unchanged."
)

# Says by itself that the item was bad from the start.
_DEFECT = r"defect(?:s|ive)?|faulty|dead\s+on\s+arrival"
# Damage that counts only if the customer says the item came that way: "I dropped it and now it's
# broken" is not covered by the policy.
_DAMAGE = (
    r"damaged?|broken|cracked|torn|ripped|shattered|smashed|crushed|spoiled|spoilt|bent|dented"
    r"|leaking|scratched|unreadable"
)
_REPORT = re.compile(rf"\b(?:{_DEFECT}|{_DAMAGE})\b", re.IGNORECASE)
_DEFECT_ONLY = re.compile(rf"(?:{_DEFECT})", re.IGNORECASE)
_ARRIVED = re.compile(
    r"\b(?:arriv(?:ed|es|al)|came|received|deliver(?:ed|y)|opened|sent\s+me|got\s+(?:it|them|here))\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_NOT = re.compile(
    r"(?:\b(?:no|not|never|without|nothing)|n['’]t)(?:\s+(?:at\s+all|any|even|is|was|been))*\s*$",
    re.IGNORECASE,
)


def damage_report(text: str) -> str | None:
    """The first sentence saying an item arrived damaged or defective, or None."""
    for sentence in _SENTENCE_END.split(text):
        for match in _REPORT.finditer(sentence):
            if _NOT.search(sentence[: match.start()]):  # "not damaged"
                continue
            if _DEFECT_ONLY.fullmatch(match.group()) or _ARRIVED.search(sentence):
                return sentence.strip()
    return None


def _quotes(message: BaseMessage) -> list[Mapping[str, Any]]:
    if not isinstance(message, AIMessage):
        return []
    return [c for c in message.tool_calls if c["name"] == QUOTE_TOOL_NAME]


def _claims_damage(call: Mapping[str, Any]) -> bool:
    items = (call.get("args") or {}).get("items")
    if not isinstance(items, Sequence) or isinstance(items, str):
        return False
    return any(isinstance(i, Mapping) and i.get("claims_damage") for i in items)


def open_damage_report(messages: Sequence[BaseMessage]) -> str | None:
    """Damage the customer reported that no later quote has carried yet, or None."""
    said: str | None = None
    for m in messages:
        if isinstance(m, HumanMessage):
            said = damage_report(str(m.text)) or said
        elif any(_claims_damage(c) for c in _quotes(m)):
            said = None
    return said


class DamageClaimCheck(AgentMiddleware):
    """Send a quote back once when it leaves out the damage the customer reported.

    It wraps the model call, so the incomplete quote never runs or enters the conversation.
    """

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        response = handler(request)
        quotes = [c for m in response.result for c in _quotes(m)]
        if not quotes or any(_claims_damage(c) for c in quotes):
            return response
        said = open_damage_report(request.messages)
        if said is None:
            return response
        logger.warning("sent back a quote without the customer's damage claim: %s", said)
        note = HumanMessage(CORRECTION.format(said=said))
        # Once only: if the model quotes it the same way again, that is its answer.
        return handler(request.override(messages=[*request.messages, note]))
