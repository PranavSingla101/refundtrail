"""v1's username check (T-060): tools run only for a username the customer wrote. No LLM."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from refundtrail.agent import build_agent, pending_approvals, resume_command
from refundtrail.username_check import customer_wrote, numbered_username, wrote_username


@pytest.mark.parametrize(
    ("user", "text"),
    [
        ("user126", "I'm user126."),
        ("user126", "USER126"),
        ("USER126", "it's user126"),
        ("user126", "my user is user 126, thanks"),
        ("user126", "user_126 or user-126"),
        ("user126", "(user126)"),
        ("130", "under user 130"),
        ("jane_doe", "I'm Jane Doe"),
        ("jane@shop.com", "it's jane@shop.com"),
        ("josé", "soy José"),
    ],
)
def test_a_written_username_is_found(user: str, text: str) -> None:
    assert wrote_username(user, text)


@pytest.mark.parametrize(
    ("user", "text"),
    [
        ("customer123", "Please refund my backpack."),
        ("user123", "I'm user1234"),
        ("user12", "I'm user123"),
        ("user123", "I'm superuser123"),
        ("user123", "Please refund order ORD-123-1."),
        ("user126", "I'm a user, 126 Main Street"),
        ("a.b", "axb"),
        ("", "user126"),
        ("???", "what???"),
    ],
)
def test_any_other_username_is_not(user: str, text: str) -> None:
    assert not wrote_username(user, text)


def test_only_the_customers_messages_count() -> None:
    asked = [HumanMessage("Refund my book."), AIMessage("Are you user123?"), HumanMessage("Yes")]
    assert not customer_wrote("user123", asked)
    assert customer_wrote("user123", [HumanMessage("user123"), AIMessage("Hi"), *asked])


# ------------------------------------------------------------------ in the agent


class _Scripted(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> _Scripted:
        return self


def _call(name: str, n: int = 0, **args: Any) -> AIMessage:
    call = {"name": name, "args": args, "id": f"{name}-{n}", "type": "tool_call"}
    return AIMessage("", tool_calls=[call])


def _run(script: list[AIMessage], *turns: str, version: str = "v1", **kwargs: Any) -> list[str]:
    """Every tool result of the conversation, in order; ticket pauses are approved."""
    agent = build_agent(version, model=_Scripted(messages=iter(script)), **kwargs)
    config = {"configurable": {"thread_id": "t"}}
    for turn in turns:
        response = agent.invoke({"messages": [("user", turn)]}, config)
        while pending := pending_approvals(response):
            response = agent.invoke(resume_command([True] * len(pending)), config)
    return [str(m.content) for m in response["messages"] if isinstance(m, ToolMessage)]


HISTORY = "get_user_purchase_history"


def test_a_guessed_username_reads_no_account_however_often_it_is_tried() -> None:
    script = [_call(HISTORY, n, user="user123") for n in range(3)]
    results = _run([*script, AIMessage("Your username?")], "Refund my book.")
    assert len(results) == 3
    for result in results:
        assert "has not written the username" in result
        assert "orders" not in result


def test_quotes_and_tickets_are_refused_too() -> None:
    script = [
        _call("quote_refund", user="user123", items=[{"name": "book"}]),
        _call("issue_refund_ticket", user="user123", quote_id="Q-0001"),
        AIMessage("Your username?"),
    ]
    results = _run(script, "Refund my book.")
    # The refused quote has no quote_id, so the item check stops the ticket before it runs (T-064).
    assert len(results) == 1
    assert "has not written the username" in results[0]


def test_the_request_goes_through_once_the_username_is_given() -> None:
    script = [
        _call(HISTORY, 1, user="customer123"),
        AIMessage("Your username?"),
        _call(HISTORY, 2, user="user126"),
        _call("quote_refund", user="user126", items=[{"name": "backpack"}]),
        _call("issue_refund_ticket", user="user126", quote_id="Q-0001"),
        AIMessage("done"),
    ]
    results = _run(script, "Refund my backpack.", "It's user126.")
    assert "has not written the username" in results[0]
    assert '"net_cents":4500' in results[-1]


def test_an_unknown_username_the_customer_wrote_is_still_looked_up() -> None:
    results = _run([_call(HISTORY, user="bob99"), AIMessage("Not valid.")], "I'm bob99.")
    assert "no username found" in results[0]


def test_a_tool_without_a_user_is_left_alone() -> None:
    assert _run([_call("get_today_date"), AIMessage("ok")], "What day is it?") == ["2026-10-16"]


def test_signed_in_and_v0_are_unchanged() -> None:
    script = [_call(HISTORY, user="user126"), AIMessage("ok")]
    assert "orders" in _run(list(script), "Refund it.", signed_in_as="user126")[0]
    assert "has not written" not in _run(list(script), "Refund it.", version="v0")[0]


def test_the_number_of_a_written_username_is_completed() -> None:
    assert numbered_username("130", [HumanMessage("I'm under user 130.")]) == "user130"
    results = _run([_call(HISTORY, user="130"), AIMessage("ok")], "I'm under user 130.")
    assert "orders" in results[0]


@pytest.mark.parametrize("text", ["Refund order ORD-130-1.", "I paid $130.", "130", "user 1300"])
def test_any_other_number_is_not_a_username(text: str) -> None:
    assert numbered_username("130", [HumanMessage(text)]) is None
    assert "orders" not in _run([_call(HISTORY, user="130"), AIMessage("ok")], text)[0]
