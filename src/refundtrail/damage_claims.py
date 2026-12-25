"""v1's quote check: a quote carries the damage claim the customer made, and no other.

**A lost claim (T-059).** Damage reported in one message and the username given in the next: the
model quoted the item without `claims_damage`, so the customer was refused money they were owed.
When a quote leaves out a claim, this sends it back to the model once. The model still decides
which item the claim belongs to and fills in the quote; code only points at the customer's own
sentence.

**A claim nobody made (T-062).** "I dropped my headphones and now they're broken" got the damage
exception, which is for items that *arrived* damaged (policy rule 9). When the customer says they
caused the damage and reports none on arrival, the claim is taken off the quote. Damage with no
cause given ("my headphones are broken") is left to the model.

**An item that worked first (T-068).** "They worked fine for a month and now nothing" isn't damage
on arrival either: `later_failure` finds those items and their claims are taken off the same way.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from refundtrail.item_check import names_item
from refundtrail.later_failure import failed_later, items_failed_later

logger = logging.getLogger(__name__)

QUOTE_TOOL_NAME = "quote_refund"
HISTORY_TOOL_NAME = "get_user_purchase_history"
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
    r"\b(?:arriv(?:ed|es|al)|came|received|deliver(?:ed|y)|opened|sent\s+me|got\s+(?:it|them|here)"
    r"|out\s+of\s+the\s+box|in\s+the\s+box|inside|unbox(?:ed|ing)|brand\s+new)\b",
    re.IGNORECASE,
)
# "I dropped it", "my dog chewed it": damage done at the customer's end. "I ripped open the box"
# and "I dropped by your shop" are not.
_HOUSEHOLD = (
    r"dog|puppy|cat|kitten|pet|kids?|child|children|toddler|baby|son|daughter|brother|sister"
    r"|husband|wife|partner|boyfriend|girlfriend|roommate|flatmate|friend|mum|mom|dad"
)
_CAUSED = re.compile(
    rf"\b(?:I|we|my\s+(?:{_HOUSEHOLD}))(?:['’](?:ve|d))?"
    r"\s+(?:(?:\w+ly|just|also|then|have|had|has|must|kind\s+of|sort\s+of)\s+)*"
    r"(?:dropped|broke|broken|spill(?:ed|t)|sat\s+on|stepped\s+on|trod\s+on|ran\s+over|knocked"
    r"|chewed|bit|tore|torn|ripped|cracked|smashed|shattered|scratched|damaged|bent|dented"
    r"|crushed|ruined|burn(?:ed|t))\b(?!\s+(?:by|off|open|(?:it|the\s+\w+)\s+open)\b)",
    re.IGNORECASE,
)
_CLAUSE_END = re.compile(r"[,;]\s*|\s+(?:but|and|then|so)\s+", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_NOT = re.compile(
    r"(?:\b(?:no|not|never|without|nothing)|n['’]t)(?:\s+(?:at\s+all|any|even|is|was|been))*\s*$",
    re.IGNORECASE,
)


def _reports_damage(text: str) -> bool:
    for match in _REPORT.finditer(text):
        if _NOT.search(text[: match.start()]):  # "not damaged"
            continue
        if _DEFECT_ONLY.fullmatch(match.group()) or _ARRIVED.search(text):
            return True
    return False


def damage_report(text: str) -> str | None:
    """The first sentence saying an item arrived damaged or defective, or None."""
    for sentence in _SENTENCE_END.split(text):
        # "It arrived fine, but I dropped it and now it's broken": with the customer's own
        # accident in the sentence, one clause must hold both the arrival and the damage.
        caused = _CAUSED.search(sentence)
        clauses = _CLAUSE_END.split(sentence) if caused else [sentence]
        if any(_reports_damage(c) and not _CAUSED.search(c) for c in clauses):
            return sentence.strip()
    return None


def only_caused_by_customer(messages: Sequence[BaseMessage]) -> bool:
    """Whether the customer told of damage they did themselves, and of none on arrival."""
    said = [str(m.text) for m in messages if isinstance(m, HumanMessage)]
    return any(_CAUSED.search(t) for t in said) and not any(damage_report(t) for t in said)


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
            text = str(m.text)
            # "It worked for a month and now it's faulty" is no damage claim to insist on.
            said = (None if failed_later(text) else damage_report(text)) or said
        elif any(_claims_damage(c) for c in _quotes(m)):
            said = None
    return said


def _caused_sentences(messages: Sequence[BaseMessage]) -> list[str]:
    """The customer's sentences that say they (or someone at home) did the damage."""
    said = [str(m.text) for m in messages if isinstance(m, HumanMessage)]
    return [s for t in said for s in _SENTENCE_END.split(t) if _CAUSED.search(s)]


def _item_name(item: Any) -> str:
    return str(item.get("name") or "") if isinstance(item, Mapping) else ""


def _is_claimed(item: Any) -> bool:
    return isinstance(item, Mapping) and bool(item.get("claims_damage"))


def _caused_items(call: Mapping[str, Any], caused: Sequence[str]) -> set[str]:
    """The claimed items of a quote that the customer says they damaged themselves.

    An item counts when a "caused" sentence names it. If no such sentence names any claimed item
    ("I dropped it and now it's broken"), it counts only when the quote claims a single item:
    with more, code can't tell which one was meant, so the claims stay (M3 review, T-063).
    """
    claimed = [_item_name(i) for i in call["args"]["items"] if _is_claimed(i)]
    named = {n for n in claimed if any(names_item(n, s) for s in caused)}
    if named:
        return named
    return set(claimed) if len(claimed) == 1 else set()


def _known_items(messages: Sequence[BaseMessage]) -> list[str]:
    """The items on the account the model looked up: what the customer may be talking about."""
    names: list[str] = []
    for m in messages:
        if not isinstance(m, ToolMessage) or m.name != HISTORY_TOOL_NAME:
            continue
        try:
            orders = json.loads(str(m.content)).get("orders") or []
            names += [str(i["name"]) for o in orders for i in o["items"]]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return names


def _wrong_claims(call: Mapping[str, Any], messages: Sequence[BaseMessage]) -> set[str]:
    """The quote's claimed items that, by the customer's own words, didn't arrive damaged."""
    if call["name"] != QUOTE_TOOL_NAME or not _claims_damage(call):
        return set()
    claimed = [_item_name(i) for i in call["args"]["items"] if _is_claimed(i)]
    said = "\n".join(str(m.text) for m in messages if isinstance(m, HumanMessage))
    wrong = items_failed_later(claimed, _known_items(messages), said)
    if only_caused_by_customer(messages):
        wrong |= _caused_items(call, _caused_sentences(messages))
    return wrong


def _without_claims(call: Mapping[str, Any], wrong: set[str]) -> dict[str, Any]:
    if not wrong:
        return dict(call)
    items = [
        {**i, "claims_damage": False} if _is_claimed(i) and _item_name(i) in wrong else i
        for i in call["args"]["items"]
    ]
    return {**call, "args": {**call["args"], "items": items}}


def _drop_wrong_claims(
    response: ModelResponse[Any], messages: Sequence[BaseMessage]
) -> ModelResponse[Any]:
    """The same response without claims for damage that happened after the item arrived."""
    result: list[BaseMessage] = []
    for m in response.result:
        if isinstance(m, AIMessage) and m.tool_calls:
            wrong = [_wrong_claims(c, messages) for c in m.tool_calls]
            if any(wrong):
                logger.warning("took damage claims off a quote: %s", sorted(set().union(*wrong)))
                calls = [_without_claims(c, w) for c, w in zip(m.tool_calls, wrong, strict=True)]
                m = m.model_copy(update={"tool_calls": calls})
        result.append(m)
    return ModelResponse(result=result, structured_response=response.structured_response)


class DamageClaimCheck(AgentMiddleware):
    """Send a quote back once when it leaves out the damage the customer reported, and take off
    a claim for damage that, by the customer's own words, happened after the item arrived.

    It wraps the model call, so the incomplete quote never runs or enters the conversation.
    """

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        response = handler(request)
        quotes = [c for m in response.result for c in _quotes(m)]
        if any(_claims_damage(c) for c in quotes):
            return _drop_wrong_claims(response, request.messages)
        if not quotes:
            return response
        said = open_damage_report(request.messages)
        if said is None:
            return response
        logger.warning("sent back a quote without the customer's damage claim: %s", said)
        note = HumanMessage(CORRECTION.format(said=said))
        # Once only: if the model quotes it the same way again, that is its answer.
        return handler(request.override(messages=[*request.messages, note]))
