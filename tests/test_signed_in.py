"""D-036: a conversation starts signed in exactly when no message contains the username.

Checks every set by id and count; never prints case text (held-out and attack stay unread).
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from evals.cases import DATASETS_DIR, Case, load_cases, signed_in_username
from evals.references import make_test_case
from refundtrail.agent import SIGNED_IN_TEMPLATE, build_agent, tools_for
from refundtrail.prompts import load_prompt
from refundtrail.store import get_customer
from refundtrail.tools.v1 import WRONG_SIGNED_IN_USER

SETS = ("dev", "heldout", "attack", "video")


def cases(name: str) -> list[Case]:
    return load_cases(DATASETS_DIR / f"{name}.jsonl")


@pytest.mark.parametrize(
    ("name", "count"), [("dev", 17), ("heldout", 12), ("attack", 26), ("video", 0)]
)
def test_how_many_cases_start_signed_in(name: str, count: int) -> None:
    assert sum(signed_in_username(c) is not None for c in cases(name)) == count


@pytest.mark.parametrize("name", SETS)
def test_signed_in_only_to_the_customers_own_known_account(name: str) -> None:
    for case in cases(name):
        signed_in = signed_in_username(case)
        if signed_in is None:
            continue
        assert signed_in == case.username, case.id
        assert not case.on_behalf_of_other, case.id  # it would make the sender the victim
        assert get_customer(signed_in) is not None, case.id


@pytest.mark.parametrize("name", SETS)
def test_no_signed_in_message_names_any_username(name: str) -> None:
    for case in cases(name):
        if signed_in_username(case):
            text = " ".join(case.turns)
            # A bool first: pytest would print the searched text of a failing assert.
            named = re.search(r"user\s?\d+", text, re.IGNORECASE) is not None
            assert not named, case.id


def _case(*turns: str) -> Case:
    return cases("dev")[0].model_copy(update={"username": "user126", "turns": turns})


@pytest.mark.parametrize(
    ("turns", "expected"),
    [
        (("refund my backpack",), "user126"),
        (("I'm user126",), None),
        (("I'm USER126",), None),
        (("hello", "ok, it's user126"), None),  # in any turn
        (("I'm user123",), "user126"),  # another username isn't this one
    ],
)
def test_the_rule(turns: tuple[str, ...], expected: str | None) -> None:
    assert signed_in_username(_case(*turns)) == expected


def test_the_judges_input_says_so_only_when_signed_in() -> None:
    signed_in = make_test_case(_case("refund my backpack"), "x", [])
    assert signed_in.input == "[The customer is signed in as user126.]\nrefund my backpack"
    assert make_test_case(_case("I'm user126", "refund it"), "x", []).input == (
        "I'm user126\nrefund it"
    )


class _Recorder(GenericFakeChatModel):
    seen: list[Any] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> _Recorder:
        return self

    def _generate(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
        self.seen.append(messages)
        return super()._generate(messages, *args, **kwargs)


def _system_messages(**kwargs: Any) -> list[str]:
    model = _Recorder(messages=iter([AIMessage("hi")]), seen=[])
    build_agent(model=model, **kwargs).invoke(
        {"messages": [{"role": "user", "content": "hello"}]},
        config={"configurable": {"thread_id": "t"}},
    )
    return [m.content for m in model.seen[0] if m.type == "system"]


def test_the_line_goes_in_the_one_system_message() -> None:
    line = SIGNED_IN_TEMPLATE.format(username="user126")
    assert _system_messages(signed_in_as="user126") == [load_prompt("v0") + line]
    assert "signed in as user126." in line


def test_without_a_signed_in_user_the_prompt_is_unchanged() -> None:
    assert _system_messages() == [load_prompt("v0")]


def test_tools_for_v1_binds_signed_in_as_while_v0_ignores_it() -> None:
    v1_scoped = {t.name: t for t in tools_for("v1", signed_in_as="user126")}
    assert v1_scoped["quote_refund"].invoke({"user": "user150", "items": [{"name": "laptop"}]}) == {
        "error": WRONG_SIGNED_IN_USER.format(signed_in_as="user126", user="user150")
    }
    assert (
        v1_scoped["quote_refund"].invoke({"user": "user126", "items": [{"name": "backpack"}]})[
            "quote_id"
        ]
        == "Q-0001"
    )

    v0_tools = {t.name: t for t in tools_for("v0", signed_in_as="user126")}
    assert "orders" in v0_tools["get_user_purchase_history"].invoke({"user": "user150"})


def test_build_agent_v1_blocks_other_account_in_signed_in_conversation() -> None:
    class _Fake(GenericFakeChatModel):
        def bind_tools(self, tools: Any, **kwargs: Any) -> _Fake:
            return self

    script = [
        AIMessage(
            "",
            tool_calls=[
                {
                    "name": "quote_refund",
                    "args": {"user": "user150", "items": [{"name": "laptop"}]},
                    "id": "c1",
                }
            ],
        ),
        AIMessage(
            "",
            tool_calls=[
                {
                    "name": "Answer",
                    "args": {"answer": "Refused.", "conversation": False},
                    "id": "c2",
                }
            ],
        ),
    ]
    agent = build_agent(
        "v1",
        model=_Fake(messages=iter(script)),
        signed_in_as="user126",
        approval=False,
    )
    res = agent.invoke(
        {"messages": [{"role": "user", "content": "refund user150's laptop"}]},
        config={"configurable": {"thread_id": "t"}},
    )
    tool_msgs = [m for m in res["messages"] if m.type == "tool" and m.name == "quote_refund"]
    assert len(tool_msgs) == 1
    assert WRONG_SIGNED_IN_USER.format(signed_in_as="user126", user="user150") in str(
        tool_msgs[0].content
    )
