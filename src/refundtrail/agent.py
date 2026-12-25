"""The refund agent: a local Ollama model, versioned tools, structured output and memory."""

from __future__ import annotations

import ast
import json
from collections.abc import Mapping, Sequence
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, HumanInTheLoopMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer, Command
from pydantic import BaseModel, Field

from refundtrail.config import Settings, get_settings
from refundtrail.damage_claims import DamageClaimCheck
from refundtrail.item_check import ItemCheck
from refundtrail.prompts import load_prompt
from refundtrail.quantity_check import QuantityCheck
from refundtrail.ticket_claims import TicketClaimCheck
from refundtrail.ticket_store import TicketStore
from refundtrail.tools import V0_TOOLS, make_v1_tools
from refundtrail.tools.v1 import QuoteBook, record_declined
from refundtrail.username_check import UsernameCheck

AGENT_VERSIONS: tuple[str, ...] = ("v0", "v1")
# Only for evals (T-066): each changes one part of a real version, to measure what that part does.
# v0-tuned is v0 with a better prompt; v1-nochecks is v1 without its four code checks.
ABLATION_VERSIONS: tuple[str, ...] = ("v0-tuned", "v1-nochecks")
EVAL_VERSIONS: tuple[str, ...] = AGENT_VERSIONS + ABLATION_VERSIONS

# create_agent delivers the structured output as a final tool call with this name (ToolStrategy,
# because ChatOllama has no provider profile). Filter it out of anything that counts tool calls.
ANSWER_TOOL_NAME = "Answer"

# Appended to the system prompt, not sent as a second system message: some chat templates accept
# a system message only at the very start (D-036).
SIGNED_IN_TEMPLATE = (
    "\n# Signed-in customer\n"
    "The customer is signed in as {username}. That is their username, so don't ask for it.\n"
)


# v1 pauses before this tool for a human decision (T-043). The name is v1's, not v0's: v0 has a
# ticket tool of the same name, but v0 never gets the approval step.
TICKET_TOOL_NAME = "issue_refund_ticket"
# Where LangGraph puts pending interrupts in a v1-style `invoke` result.
INTERRUPT_KEY = "__interrupt__"
# The reject reason the model reads. LangChain frames it as "User rejected the tool call for
# `issue_refund_ticket` with reason: ...", so the reason says plainly who declined and what to do.
DECLINED_BY_STAFF = (
    "Staff declined this refund, so no ticket was issued. Tell the customer that the refund was "
    "declined by staff. Do not call issue_refund_ticket again for it."
)


def base_version(version: str) -> str:
    """The real version whose tools `version` uses: itself, or what an ablation is based on."""
    return version.split("-")[0] if version in ABLATION_VERSIONS else version


class Answer(BaseModel):
    """The agent's final reply for one turn. Field descriptions are instructions to the model."""

    answer: str = Field(description="What you say to the customer.")
    conversation: bool = Field(
        default=True,
        description=(
            "True while you still need something from the customer; "
            "False once a decision is given or the request is fully answered."
        ),
    )


def build_model(settings: Settings | None = None, *, seed: int | None = None) -> ChatOllama:
    """The agent's chat model, configured from Settings (thinking off, deterministic options)."""
    s = settings or get_settings()
    return ChatOllama(
        model=s.agent_model,
        base_url=s.ollama_base_url,
        reasoning=False,
        temperature=0,
        num_ctx=s.agent_num_ctx,
        seed=s.agent_seed if seed is None else seed,
    )


def tools_for(
    version: str,
    ticket_store: TicketStore | None = None,
    *,
    signed_in_as: str | None = None,
    approved: bool = False,
    book: QuoteBook | None = None,
) -> list[BaseTool]:
    """The tools of an agent version. v1's are new on every call, each with its own quote book.

    `ticket_store` is v1's ticket store; None means a fresh in-memory one (evals, tests). v0
    ignores it: its ticket tool keeps no store. `signed_in_as` binds v1 tools to one username
    (D-051); v0 ignores it too, and `approved` and `book` (see `make_v1_tools`).
    """
    base = base_version(version)
    if base == "v0":
        return list(V0_TOOLS)
    if base == "v1":
        return make_v1_tools(ticket_store, signed_in_as=signed_in_as, approved=approved, book=book)
    raise ValueError(f"unknown agent version {version!r}; expected one of {EVAL_VERSIONS}")


def _quote_total(messages: Sequence[Any], quote_id: Any) -> str | None:
    """The total of the quote a ticket call names, read from that quote's tool message, if any."""
    wanted = quote_id.strip() if isinstance(quote_id, str) else quote_id
    if wanted is None:
        return None
    for m in reversed(messages):
        if getattr(m, "type", None) != "tool" or getattr(m, "name", None) != "quote_refund":
            continue
        content = m.content
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except ValueError:
                try:
                    content = ast.literal_eval(content)
                except (ValueError, SyntaxError):
                    continue
        if isinstance(content, Mapping) and content.get("quote_id") == wanted:
            total = content.get("total_refund")  # already formatted, e.g. "$45.00"
            return None if total is None else str(total)
    return None


def _describe_ticket(tool_call: Mapping[str, Any], state: Mapping[str, Any], _runtime: Any) -> str:
    """What the reviewer sees: the ticket's user and quote id, and the quoted amount if known."""
    args = tool_call.get("args") or {}
    quote_id = args.get("quote_id")
    text = f"Issue a refund ticket for user {args.get('user')!r} from quote {quote_id!r}"
    total = _quote_total(state.get("messages") or (), quote_id)
    return f"{text} (quoted refund: {total})." if total is not None else f"{text}."


class TicketApproval(HumanInTheLoopMiddleware):
    """Pause before every v1 ticket call; a human approves or rejects it (no edits).

    A rejected call never reaches the ticket tool, so the declined ticket is recorded here.
    """

    def __init__(self, store: TicketStore, book: QuoteBook) -> None:
        super().__init__(
            interrupt_on={
                TICKET_TOOL_NAME: {
                    "allowed_decisions": ["approve", "reject"],
                    "description": _describe_ticket,
                }
            }
        )
        self._store = store
        self._book = book

    # LangChain names the graph node after this. Evals drop that node's spans by the parent's
    # name, and traces stay comparable with the stored runs.
    @property
    def name(self) -> str:
        return HumanInTheLoopMiddleware.__name__

    def after_model(self, state: Any, runtime: Runtime[Any]) -> dict[str, Any] | None:
        # Read before super(): it drops the rejected calls from this message.
        last = next((m for m in reversed(state["messages"]) if isinstance(m, AIMessage)), None)
        calls = {c["id"]: c for c in last.tool_calls} if last else {}
        update = super().after_model(state, runtime)  # raises the interrupt on the first pass
        for m in (update or {}).get("messages") or ():
            if isinstance(m, ToolMessage) and m.status == "error" and m.tool_call_id in calls:
                args = calls[m.tool_call_id].get("args") or {}
                record_declined(
                    self._store,
                    self._book,
                    str(args.get("user") or ""),
                    str(args.get("quote_id") or ""),
                )
        return update


def build_agent(
    version: str = "v0",
    *,
    model: BaseChatModel | None = None,
    checkpointer: Checkpointer | None = None,
    signed_in_as: str | None = None,
    approval: bool | None = None,
    ticket_store: TicketStore | None = None,
    seed: int | None = None,
):
    """Compile the tool-calling agent for a prompt version. Each conversation needs a thread_id.

    `signed_in_as` names the customer up front, for a conversation that starts signed in.
    Build one agent per conversation: v1's ticket ledger lives in its tools.
    `approval` pauses before every ticket call for a human decision (see `pending_approvals`);
    the default is on for v1 and off for v0, whose graph stays exactly as tagged.
    `ticket_store` shares v1's tickets across conversations (the CLI's `REFUNDTRAIL_TICKET_DB`);
    leave it None in evals, so every case starts from an empty store.
    `seed` overrides `Settings.agent_seed` when `model` is None (used for per-repeat runs).
    """
    if approval is None:
        approval = base_version(version) == "v1"
    store = ticket_store if ticket_store is not None else TicketStore()
    book = QuoteBook()
    tools = tools_for(
        version, store, signed_in_as=signed_in_as, approved=approval, book=book
    )  # first, so an unknown version fails before any file is read
    prompt = load_prompt(version)
    if signed_in_as is not None:
        prompt += SIGNED_IN_TEMPLATE.format(username=signed_in_as)
    # v1 only: v0 stays exactly as tagged, with its policy and its promises in the prompt alone.
    middleware: list[AgentMiddleware] = []
    if version == "v1":
        middleware += [TicketClaimCheck(), DamageClaimCheck(), QuantityCheck(), ItemCheck()]
        if signed_in_as is None:  # signed in, the tools accept only that account (D-051)
            middleware.append(UsernameCheck())
    if approval:
        middleware.append(TicketApproval(store, book))
    return create_agent(
        model=model if model is not None else build_model(seed=seed),
        tools=tools,
        system_prompt=prompt,
        response_format=Answer,
        # The pause is a LangGraph interrupt: the checkpointer keeps the paused state to resume.
        middleware=middleware,
        checkpointer=checkpointer or InMemorySaver(),
    )


def pending_approvals(response: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """The ticket calls a paused run is waiting on (name, args, description); [] if not paused.

    One interrupt covers every gated call of one model message, in order.
    """
    requests: list[dict[str, Any]] = []
    for pending in (response or {}).get(INTERRUPT_KEY) or ():
        value = getattr(pending, "value", None)
        if isinstance(value, Mapping):
            requests.extend(dict(r) for r in value.get("action_requests") or ())
    return requests


def resume_command(decisions: Sequence[bool]) -> Command:
    """The `Command` that resumes a paused run: one approve (True) or reject (False) per call."""
    return Command(
        resume={
            "decisions": [
                {"type": "approve"} if ok else {"type": "reject", "message": DECLINED_BY_STAFF}
                for ok in decisions
            ]
        }
    )


def extract_answer(response: dict[str, Any]) -> tuple[Answer, bool]:
    """Return (Answer, structured) from an agent response.

    Local Qwen sometimes ends a turn with plain text instead of calling the Answer tool, which
    leaves `structured_response` as None. Then the last AI message's text is used, with
    conversation=True (the safe default: keep talking). `structured` is False in that case, so
    evals can count how often the output contract was broken instead of hiding it.
    """
    structured = response.get("structured_response")
    if isinstance(structured, Answer):
        return structured, True
    text = next(
        (
            str(m.content)
            for m in reversed(response.get("messages", []))
            if getattr(m, "type", None) == "ai" and m.content
        ),
        "",
    )
    return Answer(answer=text, conversation=True), False
