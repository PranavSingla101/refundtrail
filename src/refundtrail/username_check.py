"""v1's username check: the tools run only for a username the customer wrote (T-060).

Asked for a refund with no username, the model sometimes made one up ("customer123", "jane_doe")
and looked it up. Usually that told the customer their username wasn't valid when they had given
none; a guess can also be a real customer's account. This compares the `user` of each tool call
with the customer's own messages and refuses the call if it isn't there.

It checks where the username came from, not who is typing: identity stays self-claimed (policy
rule 1). A signed-in conversation doesn't need it, because its tools accept only that account.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Sequence
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ToolCallRequest
from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage
from langgraph.types import Command

logger = logging.getLogger(__name__)

NOT_GIVEN = (
    "Not run: the customer has not written the username {user!r}. Never guess a username. "
    "If they have not given one, ask them for their username; do not say that it isn't valid."
)

_PARTS = re.compile(r"[^\W\d_]+|\d+")
# "user 126", "user_126" and "user-126" all give user126, but "user, 126 Main St" doesn't.
_GAP = r"[\s_.@-]?"


def wrote_username(user: str, text: str) -> bool:
    """Whether the text contains the username as a whole word, ignoring capitals."""
    parts = _PARTS.findall(user)
    if not parts:
        return False
    pattern = _GAP.join(re.escape(p) for p in parts)
    return re.search(rf"(?<![^\W_]){pattern}(?![^\W_])", text, re.IGNORECASE) is not None


def customer_wrote(user: str, messages: Sequence[BaseMessage]) -> bool:
    """Whether any customer message contains the username. The agent's own words don't count."""
    return any(isinstance(m, HumanMessage) and wrote_username(user, str(m.text)) for m in messages)


def numbered_username(user: str, messages: Sequence[BaseMessage]) -> str | None:
    """ "user130" when the model passed only "130" of the customer's "user 130", else None.

    A number on its own stays a number: it could come from an order ID or a price.
    """
    full = f"user{user}"
    return full if user.isdecimal() and customer_wrote(full, messages) else None


class UsernameCheck(AgentMiddleware):
    """Refuse a tool call for a username the customer never wrote.

    It wraps the tool call, not the model call, so no account is ever read on a guess, however
    often the model tries.
    """

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        call = request.tool_call
        user = (call.get("args") or {}).get("user")
        if not isinstance(user, str):  # the tool's own argument check answers that
            return handler(request)
        messages = request.state["messages"]
        if full := numbered_username(user.strip(), messages):
            args = {**call["args"], "user": full}
            return handler(request.override(tool_call={**call, "args": args}))
        if customer_wrote(user, messages):
            return handler(request)
        logger.warning("refused %s for a username the customer never wrote: %s", call["name"], user)
        return ToolMessage(
            json.dumps({"error": NOT_GIVEN.format(user=user)}),
            tool_call_id=call["id"],
            name=call["name"],
        )
