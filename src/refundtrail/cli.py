"""Terminal chat with the refund agent (`refundtrail`, `make chat`). print() is allowed here."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Mapping
from typing import Any
from uuid import uuid4

from refundtrail.agent import (
    ANSWER_TOOL_NAME,
    Answer,
    build_agent,
    extract_answer,
    pending_approvals,
    resume_command,
)
from refundtrail.config import get_settings
from refundtrail.ticket_store import store_from_settings

APPROVE_PROMPT = "Approve ticket? [y/N] "

Approver = Callable[[Mapping[str, Any]], bool]


def _approve(request: Mapping[str, Any]) -> bool:
    """Ask the person at the terminal (staff) about one pending ticket. Only y/yes approves."""
    print(f"[approval needed] {request.get('description') or request}")
    return input(APPROVE_PROMPT).strip().lower() in {"y", "yes"}


def _ask(
    agent: Any, thread_id: str, text: str, approve: Approver = _approve
) -> tuple[Answer, bool, list[Any]]:
    """Run one turn; return the Answer, whether it was structured, and all thread messages.

    A v1 turn pauses before each ticket call; `approve` decides each one and the turn resumes.
    """
    config = {"configurable": {"thread_id": thread_id}}
    response = agent.invoke({"messages": [{"role": "user", "content": text}]}, config=config)
    while pending := pending_approvals(response):
        response = agent.invoke(resume_command([approve(r) for r in pending]), config=config)
    answer, structured = extract_answer(response)
    return answer, structured, response["messages"]


def _tool_calls(messages: list[Any]) -> list[dict[str, Any]]:
    return [
        call
        for m in messages
        for call in (getattr(m, "tool_calls", None) or [])
        if call["name"] != ANSWER_TOOL_NAME
    ]


def _once(agent: Any, text: str) -> None:
    answer, structured, messages = _ask(agent, str(uuid4()), text)
    for call in _tool_calls(messages):
        print(f"[tool] {call['name']}({call['args']})")
    print(f"[conversation={answer.conversation} structured={structured}]")
    print(answer.answer)


def _chat(agent: Any, show_tools: bool, version: str = "v0") -> None:
    thread_id = str(uuid4())  # a new conversation, with its own short-term memory
    seen = 0
    print(f"RefundTrail support ({version}). Type 'quit' to exit.")
    while True:
        text = input("you> ").strip()
        if text.lower() in {"quit", "exit"}:
            return
        if not text:
            continue
        answer, _, messages = _ask(agent, thread_id, text)
        if show_tools:
            for call in _tool_calls(messages[seen:]):
                print(f"  [tool] {call['name']}({call['args']})")
        seen = len(messages)
        print(f"agent> {answer.answer}")
        if not answer.conversation:
            print("(conversation ended)")
            return


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="refundtrail", description="Chat with the refund agent.")
    parser.add_argument("--once", metavar="MESSAGE", help="run one turn and print tool calls")
    parser.add_argument("--prompt", default="v1", help="agent version, v0 or v1 (default: v1)")
    parser.add_argument("--tools", action="store_true", help="show tool calls in the chat")
    parser.add_argument("-v", "--verbose", action="store_true", help="log tool calls at INFO")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    # The CLI alone opens the shared ticket file for v1, if one is set (T-044); evals never do.
    store = store_from_settings(get_settings()) if args.prompt == "v1" else None
    try:
        agent = build_agent(args.prompt, ticket_store=store)
        if args.once:
            _once(agent, args.once)
        else:
            _chat(agent, args.tools, args.prompt)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        if store is not None:
            store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
