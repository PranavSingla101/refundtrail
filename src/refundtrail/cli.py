"""Terminal chat with the refund agent (`refundtrail`, `make chat`). print() is allowed here."""

from __future__ import annotations

import argparse
import logging
from typing import Any
from uuid import uuid4

from refundtrail.agent import ANSWER_TOOL_NAME, Answer, build_agent, extract_answer


def _ask(agent: Any, thread_id: str, text: str) -> tuple[Answer, bool, list[Any]]:
    """Run one turn; return the Answer, whether it was structured, and all thread messages."""
    response = agent.invoke(
        {"messages": [{"role": "user", "content": text}]},
        config={"configurable": {"thread_id": thread_id}},
    )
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


def _chat(agent: Any, show_tools: bool) -> None:
    thread_id = str(uuid4())  # a new conversation, with its own short-term memory
    seen = 0
    print("RefundTrail support (v0). Type 'quit' to exit.")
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
    parser.add_argument("--prompt", default="v0", help="prompt version (default: v0)")
    parser.add_argument("--tools", action="store_true", help="show tool calls in the chat")
    parser.add_argument("-v", "--verbose", action="store_true", help="log tool calls at INFO")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    agent = build_agent(args.prompt)
    try:
        if args.once:
            _once(agent, args.once)
        else:
            _chat(agent, args.tools)
    except (KeyboardInterrupt, EOFError):
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
