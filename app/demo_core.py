"""Framework-free session controller for the RefundTrail Streamlit demo.

Keeps chat state, LangGraph human-in-the-loop approval state, live tool trace,
and TicketStore access independent of Streamlit so everything can be tested
deterministically with GenericFakeChatModel.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from langchain_core.language_models import BaseChatModel

from refundtrail import clock
from refundtrail.agent import (
    ANSWER_TOOL_NAME,
    build_agent,
    extract_answer,
    pending_approvals,
    resume_command,
)
from refundtrail.contracts import Ticket, money
from refundtrail.store import CUSTOMERS, get_customer
from refundtrail.ticket_store import TicketStore

_UNSET = object()


@dataclass(frozen=True)
class ChatMessage:
    """One turn message rendered in the demo chat history."""

    role: Literal["user", "assistant"]
    content: str
    structured: bool = True
    conversation: bool = True


@dataclass(frozen=True)
class ToolEvent:
    """One non-Answer tool invocation observed in the conversation thread."""

    call_id: str
    name: str
    args: dict[str, Any]
    output: Any = None
    status: Literal["ok", "error", "pending"] = "ok"


def _parse_tool_output(raw: Any) -> Any:
    """Parse JSON tool outputs into Python objects for formatted inspection."""
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith(("{", "[")):
            try:
                return json.loads(stripped)
            except ValueError:
                return raw
    return raw


def _extract_tool_events(messages: list[Any]) -> list[ToolEvent]:
    """Build ordered tool events from LangGraph thread messages, excluding Answer."""
    outputs_by_id: dict[str, tuple[Any, Literal["ok", "error"]]] = {}
    for msg in messages:
        if getattr(msg, "type", None) != "tool":
            continue
        call_id = getattr(msg, "tool_call_id", None)
        if not call_id:
            continue
        status: Literal["ok", "error"] = (
            "error" if getattr(msg, "status", None) == "error" else "ok"
        )
        outputs_by_id[str(call_id)] = (_parse_tool_output(getattr(msg, "content", None)), status)

    events: list[ToolEvent] = []
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or ():
            name = str(call.get("name", ""))
            if name == ANSWER_TOOL_NAME:
                continue
            call_id = str(call.get("id") or "")
            args = dict(call.get("args") or {})
            if call_id and call_id in outputs_by_id:
                output, status = outputs_by_id[call_id]
                events.append(
                    ToolEvent(call_id=call_id, name=name, args=args, output=output, status=status)
                )
            else:
                events.append(
                    ToolEvent(call_id=call_id, name=name, args=args, output=None, status="pending")
                )
    return events


def list_customer_usernames() -> list[str]:
    """Return sorted sample store usernames for the customer selector."""
    return sorted(CUSTOMERS.keys())


def summarize_customer(username: str | None) -> dict[str, Any] | None:
    """Return a display-ready summary of a customer's orders and policy ages."""
    if not username:
        return None
    customer = get_customer(username)
    if customer is None:
        return None
    orders = []
    for order in customer.orders:
        items = [
            {
                "name": line.name,
                "sku": line.sku,
                "category": str(line.category),
                "unit_price": money(line.unit_price_cents),
                "quantity": line.quantity,
                "units_refunded": line.units_refunded,
                "refundable_units": line.refundable_units,
                "final_sale": line.final_sale,
            }
            for line in order.lines
        ]
        orders.append(
            {
                "order_id": order.order_id,
                "order_date": order.order_date.isoformat(),
                "age_days": clock.age_days(order.order_date),
                "items": items,
            }
        )
    return {"username": customer.username, "orders": orders}


def summarize_ticket(ticket: Ticket) -> dict[str, Any]:
    """Format a Ticket model for UI display."""
    return {
        "ticket_id": ticket.ticket_id,
        "username": ticket.username,
        "status": str(ticket.status),
        "created_on": ticket.created_on.isoformat(),
        "gross": money(ticket.gross_cents),
        "fee": money(ticket.fee_cents),
        "net": money(ticket.net_cents),
        "needs_human_review": ticket.needs_human_review,
        "lines": [
            {
                "order_id": line.order_id,
                "sku": line.sku,
                "units": line.units,
                "gross": money(line.gross_cents),
                "fee": money(line.fee_cents),
                "net": money(line.net_cents),
            }
            for line in ticket.lines
        ],
    }


@dataclass
class DemoSession:
    """Stateful controller for one interactive RefundTrail conversation."""

    version: str = "v1"
    signed_in_as: str | None = None
    model: BaseChatModel | None = None
    ticket_store: TicketStore = field(default_factory=TicketStore)
    thread_id: str = field(default_factory=lambda: str(uuid4()))
    agent: Any = field(init=False)
    messages: list[ChatMessage] = field(default_factory=list)
    tool_events: list[ToolEvent] = field(default_factory=list)
    pending: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.signed_in_as == "":
            self.signed_in_as = None
        self._rebuild_agent()

    def _config(self) -> dict[str, Any]:
        return {"configurable": {"thread_id": self.thread_id}}

    def _rebuild_agent(self) -> None:
        self.agent = build_agent(
            self.version,
            model=self.model,
            signed_in_as=self.signed_in_as,
            ticket_store=self.ticket_store if self.version == "v1" else None,
        )

    def _thread_messages(self, response: Mapping[str, Any] | None) -> list[Any]:
        if response is not None and "messages" in response:
            return list(response["messages"])
        state = self.agent.get_state(self._config())
        return list((getattr(state, "values", None) or {}).get("messages") or ())

    def _handle_response(self, response: dict[str, Any]) -> ChatMessage | None:
        self.tool_events = _extract_tool_events(self._thread_messages(response))
        self.pending = pending_approvals(response)
        if self.pending:
            return None
        answer, structured = extract_answer(response)
        reply = ChatMessage(
            role="assistant",
            content=answer.answer,
            structured=structured,
            conversation=answer.conversation,
        )
        self.messages.append(reply)
        return reply

    def send_message(self, text: str) -> ChatMessage | None:
        """Send one customer message. Returns None if paused for human approval."""
        if self.pending:
            raise RuntimeError("Resolve pending approval before sending another message.")
        cleaned = text.strip()
        if not cleaned:
            return None
        self.messages.append(ChatMessage(role="user", content=cleaned))
        try:
            response = self.agent.invoke(
                {"messages": [{"role": "user", "content": cleaned}]},
                config=self._config(),
            )
        except Exception:
            self.messages.pop()
            raise
        return self._handle_response(response)

    def resolve_approval(self, approved: bool) -> ChatMessage | None:
        """Approve or decline all currently pending v1 ticket calls and resume."""
        if not self.pending:
            raise RuntimeError("No pending approval to resolve.")
        decisions = [approved] * len(self.pending)
        response = self.agent.invoke(resume_command(decisions), config=self._config())
        return self._handle_response(response)

    def issued_tickets(self) -> list[Ticket]:
        """Tickets in the store, declined ones included (v1 only; v0 has no ticket ledger)."""
        if self.version != "v1":
            return []
        return self.ticket_store.tickets()

    def reset(
        self,
        *,
        version: str | None = None,
        signed_in_as: str | None | object = _UNSET,
        clear_tickets: bool = False,
        model: BaseChatModel | None = None,
    ) -> None:
        """Start a fresh conversation thread, optionally changing version/user/tickets."""
        if version is not None:
            self.version = version
        if signed_in_as is not _UNSET:
            self.signed_in_as = None if signed_in_as == "" else signed_in_as  # type: ignore[assignment]
        if model is not None:
            self.model = model
        if clear_tickets:
            self.ticket_store = TicketStore()
        self.thread_id = str(uuid4())
        self.messages.clear()
        self.tool_events.clear()
        self.pending.clear()
        self._rebuild_agent()
