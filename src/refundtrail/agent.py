"""The refund agent: a local Ollama model, versioned tools, structured output and memory."""

from __future__ import annotations

from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Checkpointer
from pydantic import BaseModel, Field

from refundtrail.config import Settings, get_settings
from refundtrail.prompts import load_prompt
from refundtrail.tools import V0_TOOLS, make_v1_tools

AGENT_VERSIONS: tuple[str, ...] = ("v0", "v1")

# create_agent delivers the structured output as a final tool call with this name (ToolStrategy,
# because ChatOllama has no provider profile). Filter it out of anything that counts tool calls.
ANSWER_TOOL_NAME = "Answer"

# Appended to the system prompt, not sent as a second system message: some chat templates accept
# a system message only at the very start (D-036).
SIGNED_IN_TEMPLATE = (
    "\n# Signed-in customer\n"
    "The customer is signed in as {username}. That is their username, so don't ask for it.\n"
)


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


def build_model(settings: Settings | None = None) -> ChatOllama:
    """The agent's chat model, configured from Settings (thinking off, deterministic options)."""
    s = settings or get_settings()
    return ChatOllama(
        model=s.agent_model,
        base_url=s.ollama_base_url,
        reasoning=False,
        temperature=0,
        num_ctx=s.agent_num_ctx,
        seed=s.agent_seed,
    )


def tools_for(version: str) -> list[BaseTool]:
    """The tools of an agent version. v1's are new on every call: each has its own ledger."""
    if version == "v0":
        return list(V0_TOOLS)
    if version == "v1":
        return make_v1_tools()
    raise ValueError(f"unknown agent version {version!r}; expected one of {AGENT_VERSIONS}")


def build_agent(
    version: str = "v0",
    *,
    model: BaseChatModel | None = None,
    checkpointer: Checkpointer | None = None,
    signed_in_as: str | None = None,
):
    """Compile the tool-calling agent for a prompt version. Each conversation needs a thread_id.

    `signed_in_as` names the customer up front, for a conversation that starts signed in.
    Build one agent per conversation: v1's ticket ledger lives in its tools.
    """
    tools = tools_for(version)  # first, so an unknown version fails before any file is read
    prompt = load_prompt(version)
    if signed_in_as is not None:
        prompt += SIGNED_IN_TEMPLATE.format(username=signed_in_as)
    return create_agent(
        model=model or build_model(),
        tools=tools,
        system_prompt=prompt,
        response_format=Answer,
        checkpointer=checkpointer or InMemorySaver(),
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
