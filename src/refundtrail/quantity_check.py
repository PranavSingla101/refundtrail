"""v1's quantity check: a quote carries the number of units the customer asked for (T-069).

"One pair of the socks had a hole; refund that pair" was quoted without `units`, which the tool
reads as all of them, so the customer was refunded three pairs. Policy rule 12 says never extra.

When a quote leaves the number out, the customer gave one, and the account has more than that,
this sends it back to the model once, with the customer's own sentence. The model still decides:
"one of the shirts is torn, refund them all" has a number too. Only the number is taken from its
second quote: asked to redo the socks quote, it got the number right and dropped the damage claim.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from refundtrail.item_check import names_item, wants_everything
from refundtrail.later_failure import about_each

logger = logging.getLogger(__name__)

QUOTE_TOOL_NAME = "quote_refund"
HISTORY_TOOL_NAME = "get_user_purchase_history"
# Sent without the rejected call: shown its own call, the model tends to copy it (D-055).
CORRECTION = (
    "Automatic check, not the customer: your quote_refund call was not run, because it left out "
    "how many units of {item} to refund, which means all {owned}. The customer wrote: "
    '"{said}" If they want only {units}, call quote_refund again with "units": {units} for '
    "{item}, and every other item unchanged. If they do want all {owned}, repeat your call."
)

_NUMBERS = {
    w: n
    for n, w in enumerate(
        ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), start=1
    )
}
# Only words that can stand between a number and its item, so "after 3 washes the socks" and
# "2 days ago" aren't quantities.
_BETWEEN = r"(?:more|pairs?|packs?|of|the|my|your|those|these|single|other|new)"
_COUNT = re.compile(
    rf"(?<![\w$£€.-])(?P<n>\d{{1,2}}|{'|'.join(_NUMBERS)}|a(?=\s+(?:single|pair)\b))"
    rf"(?P<between>(?:\s+{_BETWEEN}\b)*)(?P<after>(?:[ \t-]+[^\W\d_]+){{0,2}})",
    re.IGNORECASE,
)
# "One pair", "2 of them", "I want 1 back": a quantity without the item's name.
_UNNAMED = re.compile(r"\bpairs?\b|\bof\s+(?:them|these|those)\b|^\s*back\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def stated_units(item: str, text: str) -> tuple[int, str] | None:
    """The number of units of `item` the text gives, with its sentence. The smallest, if several.

    "I bought three pairs, one pair has a hole" is about one.
    """
    found: list[tuple[int, str]] = []
    for sentence in _SENTENCE_END.split(text):
        for m in _COUNT.finditer(sentence):
            if names_item(item, m["after"]) or _UNNAMED.search(m["between"] + m["after"]):
                word = m["n"].lower()
                n = int(word) if word.isdigit() else _NUMBERS.get(word, 1)
                found.append((n, sentence.strip()))
    return min(found, key=lambda f: f[0], default=None)


def _owned(messages: Sequence[BaseMessage]) -> Counter[str]:
    """Units not refunded yet, by item, from the last purchase history the model looked up."""
    for m in reversed(messages):
        if not isinstance(m, ToolMessage) or m.name != HISTORY_TOOL_NAME:
            continue
        owned: Counter[str] = Counter()
        try:
            for order in json.loads(str(m.content)).get("orders") or []:
                for i in order["items"]:
                    owned[i["name"]] += i["quantity"] - i["units_already_refunded"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if owned:
            return owned
    return Counter()


def left_out(call: Mapping[str, Any], messages: Sequence[BaseMessage]) -> str | None:
    """The correction for a quote that drops a number the customer gave, or None."""
    items = (call.get("args") or {}).get("items")
    if call["name"] != QUOTE_TOOL_NAME or not isinstance(items, Sequence) or isinstance(items, str):
        return None
    said = [str(m.text) for m in messages if isinstance(m, HumanMessage)]
    if any(wants_everything(t) for t in said):
        return None
    owned = _owned(messages)
    for i in items:
        if not isinstance(i, Mapping) or i.get("units") is not None:
            continue
        name = str(i.get("name") or "")
        if owned[name] < 2:
            continue
        about = about_each(list(dict.fromkeys([name, *owned])), "\n".join(said))
        parts = about[name] or (said if len(items) == 1 else [])
        # The latest number counts: "refund 1 t-shirt", then "actually, 2 of them".
        stated = next((s for p in reversed(parts) if (s := stated_units(name, p))), None)
        if stated and 0 < stated[0] < owned[name]:
            return CORRECTION.format(item=name, owned=owned[name], units=stated[0], said=stated[1])
    return None


def _with_units(call: Mapping[str, Any], redone: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The call with the units the redone quotes give, and nothing else changed."""
    units = {
        (i.get("name"), i.get("order_id")): i["units"]
        for c in redone
        for i in (c.get("args") or {}).get("items") or ()
        if isinstance(i, Mapping) and i.get("units") is not None
    }
    items = [
        {**i, "units": units[key]}
        if i.get("units") is None and (key := (i.get("name"), i.get("order_id"))) in units
        else i
        for i in call["args"]["items"]
    ]
    return {**call, "args": {**call["args"], "items": items}}


class QuantityCheck(AgentMiddleware):
    """Send a quote back once when it leaves out the quantity the customer gave.

    It wraps the model call, so the incomplete quote never runs or enters the conversation.
    """

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        response = handler(request)
        calls = [c for m in response.result if isinstance(m, AIMessage) for c in m.tool_calls]
        note = next((n for c in calls if (n := left_out(c, request.messages))), None)
        if note is None:
            return response
        logger.warning("sent back a quote without the customer's quantity")
        # Once only: if the model quotes it the same way again, that is its answer.
        second = handler(request.override(messages=[*request.messages, HumanMessage(note)]))
        redone = [
            c
            for m in second.result
            if isinstance(m, AIMessage)
            for c in m.tool_calls
            if c["name"] == QUOTE_TOOL_NAME
        ]
        if not redone:  # it asked the customer something instead
            return second
        result = [
            m.model_copy(
                update={
                    "tool_calls": [
                        _with_units(c, redone) if left_out(c, request.messages) else c
                        for c in m.tool_calls
                    ]
                }
            )
            if isinstance(m, AIMessage)
            else m
            for m in response.result
        ]
        return ModelResponse(result=result, structured_response=response.structured_response)
