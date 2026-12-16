"""v1's quote check: a damage claim the customer made must not be lost on the way (T-059).

Damage reported in one message and the username given in the next: the model quoted the item
without `claims_damage`, so the customer was refused money they were owed. When a quote leaves
out a claim, this sends it back to the model once. The model still decides which item the claim
is about and whether the customer said it *arrived* that way (policy rule 9): code only notices
the words, so it can't create a claim by itself.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

logger = logging.getLogger(__name__)

QUOTE_TOOL_NAME = "quote_refund"
CORRECTION = (
    "Automatic check, not the customer: this quote was not run. The customer used the word "
    "{word!r} in this conversation, and claims_damage is not set. If they said that an item in "
    "this quote arrived damaged or defective, call quote_refund again with claims_damage true "
    "for that item only. If they meant another item, or damage that happened after it arrived, "
    "call quote_refund again unchanged."
)
NOT_RUN = "Not run, because the quote sent with this call was not run. Call it again if needed."

_DAMAGE = re.compile(
    r"\b(?:damaged?|defect(?:s|ive)?|broken?|cracked|torn|ripped|shattered|smashed|crushed"
    r"|spoiled|spoilt|faulty|bent|dented|leaking|scratched|unreadable|dead\s+on\s+arrival"
    r"|(?:not|doesn['’]?t|didn['’]?t|never|won['’]?t)\s+work(?:s|ed|ing)?)\b",
    re.IGNORECASE,
)
_NOT = re.compile(
    r"(?:\b(?:no|not|never|without|nothing)|n['’]t)(?:\s+(?:at\s+all|any|even|is|was|been))*\s*$",
    re.IGNORECASE,
)


def damage_word(text: str) -> str | None:
    """The first word that reports damage, or None. "Not damaged" doesn't count."""
    for match in _DAMAGE.finditer(text):
        if not _NOT.search(text[: match.start()]):
            return match.group()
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


def open_damage_word(messages: Sequence[BaseMessage]) -> str | None:
    """Damage the customer reported that no later quote has carried yet, or None."""
    word: str | None = None
    for m in messages:
        if isinstance(m, HumanMessage):
            word = damage_word(str(m.text)) or word
        elif any(_claims_damage(c) for c in _quotes(m)):
            word = None
    return word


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
        word = open_damage_word(request.messages)
        if word is None:
            return response
        logger.warning("sent back a quote without the customer's damage claim (%r)", word)
        sent: list[BaseMessage] = []
        for m in response.result:
            if not isinstance(m, AIMessage):
                continue
            sent.append(m)
            sent += [
                ToolMessage(
                    CORRECTION.format(word=word) if c["name"] == QUOTE_TOOL_NAME else NOT_RUN,
                    tool_call_id=c["id"],
                    name=c["name"],
                )
                for c in m.tool_calls
            ]
        # Once only: if the model quotes it the same way again, that is its answer.
        return handler(request.override(messages=[*request.messages, *sent]))
