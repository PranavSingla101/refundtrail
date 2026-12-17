"""v1's item check: a ticket covers only items the customer asked for (T-061).

Told "I want a refund" with no item, the model quoted everything the customer ever bought and
issued the ticket for all of it. Policy rule 12 says never extra, and section 4 says to ask which
item. This looks at each ticket call's quote and stops it if an item in it was never asked for.

Only the ticket is checked: a quote pays nothing, and "what can I return?" needs one for every
item. It reads names with simple word matching, so a nickname ("my headset") costs the customer
one more message, which is cheaper than a refund they didn't want.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

logger = logging.getLogger(__name__)

TICKET_TOOL_NAME = "issue_refund_ticket"
QUOTE_TOOL_NAME = "quote_refund"
ANSWER_TOOL_NAME = "Answer"
# Sent without the rejected call: shown its own call, the model tends to copy it (D-055).
CORRECTION = (
    "Automatic check, not the customer: no ticket was issued, because the customer has not asked "
    "for a refund of: {items}. If they did name other items, call quote_refund for only those and "
    "then issue that ticket. Otherwise do not issue a ticket: ask which item they want refunded, "
    "and name the items they can choose from."
)
# Sent when the model keeps asking for the same ticket. True whatever happened before.
WHICH_ITEM = (
    "I haven't issued a refund for this yet, because I need to know which item you mean. "
    "I can refund: {items}. Which would you like refunded?"
)
# A ticket for a quote that isn't in the conversation: the tool would refuse it too, but the check
# doesn't rely on that (M3 review, T-064).
NO_QUOTE = (
    "Automatic check, not the customer: no ticket was issued, because its quote_id matches no "
    "quote in this conversation. Call quote_refund for only the items the customer asked for, "
    "then issue the ticket with the quote_id it returns."
)
ASK_ITEM = "I haven't issued a refund for this yet. Which item would you like refunded?"
_UNKNOWN_QUOTE = "a quote that isn't in this conversation"
THIS_ITEM = "I haven't issued a refund for this yet. Would you like me to refund the {items}?"

_WORD = re.compile(r"[^\W\d_]+")
# Long enough that a near match is a typo ("headphnes"), not another item ("pen", "pencil").
_TYPO_LENGTH = 6
_TYPO_RATIO = 0.85
# "brush" for paintbrush. Four letters would let "book" stand for sketchbook.
_PART_LENGTH = 5
# "Refund everything", "both please", "all of them": the customer means every item. The word has to
# be about the items, so "thanks for all your help", "I use it each day" and "not all of it" don't
# count (M3 review, T-063).
_ALL_WORDS = r"everything|every|all|both|whole|entire|each|rest|remaining"
_EVERYTHING = re.compile(
    rf"\b(?:refund|return|send\s+back)\s+(?:(?:them|it|my|the)\s+)?(?:{_ALL_WORDS})\b"
    rf"|\b(?:{_ALL_WORDS})\s+(?:(?:of\s+)?(?:them|these|those)\b"
    r"|(?:of\s+)?(?:my|the|this|that|these|those)\s+(?:\w+\s+)?"
    r"(?:items?|things?|orders?|purchases?|products?|stuff)\b"
    r"|items?\b|things?\b|orders?\b|purchases?\b|products?\b|refunded\b|returned\b|back\b"
    r"|(?:I|we)\s+(?:bought|ordered|purchased|got)\b|please\b|too\b|as\s+well\b)"
    rf"|\b(?:{_ALL_WORDS})\s*(?:,\s*please\b|[.!?]|$)",
    re.IGNORECASE,
)
# "not all of it", "I don't want everything back", "that's all", "thanks for all".
_NOT_ALL = re.compile(
    r"(?:(?:\b(?:not|no|never)|n['’]t)\s+(?:\w+\s+)?"
    r"|\b(?:that['’]?s|that\s+is|is|at|after|for)\s+)$",
    re.IGNORECASE,
)
_YES = re.compile(
    r"\b(?:yes|yeah|yep|yup|sure|ok|okay|correct|right|exactly|absolutely|perfect|proceed"
    r"|go\s+ahead|please\s+do|do\s+(?:it|that|so)|sounds\s+good|that\s+one|the\s+one"
    r"|(?:refund|return)\s+(?:it|them|those|these|that))\b",
    re.IGNORECASE,
)
_NO = re.compile(r"\b(?:no|not|never|nothing)\b|n['’]t\b", re.IGNORECASE)
_WHICH = re.compile(r"\bwhich\b", re.IGNORECASE)


@dataclass(frozen=True)
class QuotedItem:
    """One line of a quote: what a ticket for it would cover."""

    name: str
    order_id: str | None
    refundable: bool


# The first word of a two-word name is usually not the item on its own: "my desk", "it was a gift",
# "the usb" (drive or hub?). These are, so they still count (M3 review, T-064).
_MODIFIER_NAMES = frozenset({"coffee"})


def names_item(item: str, text: str) -> bool:
    """Whether the text names the item: its name, last word ("lamp" for desk_lamp) or a typo."""
    words = [w.lower() for w in _WORD.findall(text)]
    # "sketch book" for sketchbook, "t-shirt" for tshirt.
    written = {*words, *(a + b for a, b in zip(words, words[1:], strict=False))}
    parts = [p.lower() for p in _WORD.findall(item)]
    if not parts:
        return False
    full = "".join(parts)
    names = {full, *(p for p in parts[-1:] if len(p) > 2)}
    names |= {p for p in parts[:-1] if p in _MODIFIER_NAMES}
    long_words = tuple(w for w in words if len(w) >= _PART_LENGTH)
    for name in names:
        stem = name.removesuffix("s")
        if written & {name, stem, f"{name}s", f"{name}es", f"{stem}s"}:
            return True
        # "brush" for paintbrush; for a two-word name only its end ("bottle"), never its start
        # ("water" isn't the water bottle).
        if name.endswith(long_words) or (len(parts) == 1 and name.startswith(long_words)):
            return True
        if len(name) >= _TYPO_LENGTH and any(
            SequenceMatcher(None, name, w).ratio() >= _TYPO_RATIO for w in words
        ):
            return True
    return False


def wants_everything(text: str) -> bool:
    """Whether the customer asks for every item: "refund everything", "both please"."""
    return any(not _NOT_ALL.search(text[: m.start()]) for m in _EVERYTHING.finditer(text))


def _names_order(order_id: str, text: str) -> bool:
    """Whether the text has the order ID as a whole token: ORD-143-1 isn't in ORD-143-12."""
    pattern = rf"(?<![\w-]){re.escape(order_id)}(?![\w-])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _reply_text(message: BaseMessage) -> str:
    """What an agent message told the customer; "" for a plain tool call."""
    if not isinstance(message, AIMessage):
        return ""
    for call in message.tool_calls:
        if call["name"] == ANSWER_TOOL_NAME:
            return str(call["args"].get("answer") or "")
    return "" if message.tool_calls else str(message.text)


def _accepted(item: QuotedItem, items: Sequence[QuotedItem], reply: str, said: str) -> bool:
    """Whether `said` picks an item the agent had just named in `reply`."""
    if not names_item(item.name, reply):
        return False
    if _YES.search(said) and not _NO.search(said) and not _WHICH.search(reply):
        return True
    # "Only the trainers" after a list: the model narrowed the list down, so it understood a
    # choice. Refunding the whole list still needs a yes.
    return _WHICH.search(reply) is not None and len({i.name for i in items}) == 1


def unrequested(items: Sequence[QuotedItem], messages: Sequence[BaseMessage]) -> list[str]:
    """The refundable items of a quote that the customer never asked for, in order."""
    said = [str(m.text) for m in messages if isinstance(m, HumanMessage)]
    if any(wants_everything(t) for t in said):
        return []
    answers: list[tuple[str, str]] = []  # (agent reply, the customer's next message)
    reply = ""
    for m in messages:
        if isinstance(m, HumanMessage):
            answers.append((reply, str(m.text)))
            reply = ""
        else:
            reply = _reply_text(m) or reply
    missing = []
    for item in items:
        if not item.refundable or item.name in missing:
            continue
        if any(names_item(item.name, t) for t in said):
            continue
        if item.order_id and any(_names_order(item.order_id, t) for t in said):
            continue
        if any(_accepted(item, items, r, t) for r, t in answers):
            continue
        missing.append(item.name)
    return missing


def _items_in_call(call: Mapping[str, Any]) -> list[QuotedItem]:
    """What a quote call asks for, before the tool has decided it."""
    items = (call.get("args") or {}).get("items")
    if not isinstance(items, Sequence) or isinstance(items, str):
        return []
    return [
        QuotedItem(str(i["name"]), i.get("order_id"), True)
        for i in items
        if isinstance(i, Mapping) and i.get("name")
    ]


def _quoted_items(messages: Sequence[BaseMessage], quote_id: Any) -> list[QuotedItem]:
    """The lines of the quote a ticket call names; [] if there is none (the tool refuses it)."""
    for m in reversed(messages):
        if not isinstance(m, ToolMessage) or m.name != QUOTE_TOOL_NAME:
            continue
        try:
            data = json.loads(str(m.content))
        except ValueError:
            continue
        if not isinstance(data, Mapping) or not data.get("quote_id"):
            continue
        if data["quote_id"] == str(quote_id).strip():
            return [
                QuotedItem(line["item"], line.get("order_id"), line.get("decision") == "refund")
                for line in data.get("lines") or ()
            ]
    return []


def _quoted_again(messages: Sequence[BaseMessage], missing: Sequence[str]) -> bool:
    """Whether this turn already has two quotes with such an item: the correction didn't help.

    The correction isn't saved in the conversation, so without this the model could quote, be
    stopped and quote again until it ran out of steps.
    """
    quotes = 0
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            break
        calls = m.tool_calls if isinstance(m, AIMessage) else ()
        quotes += sum(
            any(i.name in missing for i in _items_in_call(c))
            for c in calls
            if c["name"] == QUOTE_TOOL_NAME
        )
    return quotes > 1


def _question(choices: Sequence[str]) -> ModelResponse[Any]:
    if not choices:
        return ModelResponse(result=[AIMessage(ASK_ITEM)])
    text = THIS_ITEM if len(choices) == 1 else WHICH_ITEM
    return ModelResponse(result=[AIMessage(text.format(items=", ".join(choices)))])


def _correction(missing: Sequence[str]) -> str:
    named = [m for m in missing if m != _UNKNOWN_QUOTE]
    return CORRECTION.format(items=", ".join(named)) if named else NO_QUOTE


class ItemCheck(AgentMiddleware):
    """Stop a ticket for items the customer never asked for.

    It wraps the model call, so the ticket call is gone before the approval step: staff are
    never asked to approve a refund that would then be refused.
    """

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        response = handler(request)
        missing, choices = self._problem(request, response)
        if not missing:
            return response
        logger.warning("stopped a ticket for items the customer never asked for: %s", missing)
        if _quoted_again(request.messages, missing):
            logger.warning("the items were quoted again; sent the fixed question")
            return _question(choices)
        note = HumanMessage(_correction(missing))
        response = handler(request.override(messages=[*request.messages, note]))
        missing, choices = self._problem(request, response)
        if not missing:
            return response
        logger.warning("the ticket was asked for again; sent the fixed question")
        return _question(choices)

    @staticmethod
    def _problem(
        request: ModelRequest[Any], response: ModelResponse[Any]
    ) -> tuple[list[str], list[str]]:
        """(items never asked for, every refundable item) over the response's ticket calls."""
        missing: list[str] = []
        choices: list[str] = []
        calls = [c for m in response.result if isinstance(m, AIMessage) for c in m.tool_calls]
        # A quote made in the same message has no result yet, so its id (easy to guess: they
        # count up) isn't in the conversation. Then the quote call itself says what's covered.
        unquoted = [i for c in calls if c["name"] == QUOTE_TOOL_NAME for i in _items_in_call(c)]
        for call in calls:
            if call["name"] != TICKET_TOOL_NAME:
                continue
            quote_id = (call.get("args") or {}).get("quote_id")
            items = _quoted_items(request.messages, quote_id) or unquoted
            if not items:  # fail closed: nothing to check the ticket against
                missing.append(_UNKNOWN_QUOTE)
                continue
            missing += unrequested(items, request.messages)
            choices += [i.name.replace("_", " ") for i in items if i.refundable]
        return missing, list(dict.fromkeys(choices))
