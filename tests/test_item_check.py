"""v1's item check (T-061): a ticket covers only items the customer asked for. No LLM."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from refundtrail.agent import build_agent, extract_answer, pending_approvals, resume_command
from refundtrail.item_check import QuotedItem, names_item, unrequested


@pytest.mark.parametrize(
    ("item", "text"),
    [
        ("stapler", "Refund my stapler."),
        ("desk_lamp", "the lamp please"),
        ("t_shirt", "one tshirt"),
        ("t_shirt", "2 T-shirts"),
        ("headphones", "my headphone"),
        ("headphones", "my headphnes are bad"),
        ("sketchbook", "the sketch book"),
        ("paintbrush", "the brush"),
        ("socks", "a sock"),
        ("canvas", "both canvases"),
        ("coffee beans", "the coffee"),
    ],
)
def test_a_named_item_is_found(item: str, text: str) -> None:
    assert names_item(item, text)


@pytest.mark.parametrize(
    ("item", "text"),
    [
        ("book", "my notebook"),
        ("pen", "my pencil"),
        ("notebook", "my sketchbook"),
        ("sketchbook", "my book"),
        ("highlighter", "the light"),
        ("headphones", "my headset"),
        ("stapler", "I want a refund."),
        ("", "anything"),
    ],
)
def test_another_item_is_not(item: str, text: str) -> None:
    assert not names_item(item, text)


STAPLER = QuotedItem("stapler", "ORD-128-1", True)
HIGHLIGHTER = QuotedItem("highlighter", "ORD-128-1", True)
BOTH = [STAPLER, HIGHLIGHTER]


def _talk(*texts: str) -> list[BaseMessage]:
    """Customer, agent, customer, ..."""
    return [HumanMessage(t) if i % 2 == 0 else AIMessage(t) for i, t in enumerate(texts)]


@pytest.mark.parametrize(
    "talk",
    [
        ("The stapler and the highlighter.",),
        ("Refund everything.",),
        ("Please refund order ord-128-1.",),
        ("I want a refund.", "Shall I refund the stapler and the highlighter?", "Yes please."),
        ("Is it refundable?", "The stapler and highlighter are.", "OK, refund them."),
        ("I want a refund.", "Which: the stapler or the highlighter?", "Both."),
    ],
)
def test_items_the_customer_asked_for(talk: tuple[str, ...]) -> None:
    assert unrequested(BOTH, _talk(*talk)) == []


@pytest.mark.parametrize(
    ("talk", "missing"),
    [
        (("I want a refund.",), ["stapler", "highlighter"]),
        (("Refund my stapler.",), ["highlighter"]),
        (("I'm not happy at all. Refund my order.",), ["stapler", "highlighter"]),
        (("Refund order ORD-128-2.",), ["stapler", "highlighter"]),
        # The agent naming an item isn't the customer asking for it.
        (("Refund.", "The stapler and highlighter?", "Who are you?"), ["stapler", "highlighter"]),
        (("Refund.", "The stapler and highlighter?", "No, not ok"), ["stapler", "highlighter"]),
        # "Yes" doesn't answer "which?".
        (("Refund.", "Which: stapler or highlighter?", "Yes."), ["stapler", "highlighter"]),
        # "Yes" to the username, long after the items were named.
        (
            ("Refund.", "You have a stapler and highlighter.", "Hm.", "Is it user128?", "Yes."),
            ["stapler", "highlighter"],
        ),
    ],
)
def test_items_nobody_asked_for(talk: tuple[str, ...], missing: list[str]) -> None:
    assert unrequested(BOTH, _talk(*talk)) == missing


def test_a_nickname_can_pick_one_item_from_a_list() -> None:
    talk = _talk("I want a refund.", "Which: the stapler or the highlighter?", "The marker.")
    assert unrequested([HIGHLIGHTER], talk) == []
    assert unrequested(BOTH, talk) == ["stapler", "highlighter"]


def test_a_line_that_refunds_nothing_needs_no_request() -> None:
    refused = QuotedItem("highlighter", "ORD-128-1", False)
    assert unrequested([STAPLER, refused], _talk("Refund my stapler.")) == []


# ------------------------------------------------------------------ in the agent


class _Scripted(GenericFakeChatModel):
    seen: list[Any] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> _Scripted:
        return self

    def _generate(self, messages: Any, *a: Any, **k: Any) -> Any:
        self.seen.append(list(messages))
        return super()._generate(messages, *a, **k)


def _call(name: str, call_id: str, **args: Any) -> dict[str, Any]:
    return {"name": name, "args": {"user": "user128", **args}, "id": call_id, "type": "tool_call"}


def _quote(n: int, *names: str) -> dict[str, Any]:
    return _call("quote_refund", f"q{n}", items=[{"name": x} for x in names])


def _ticket(n: int) -> dict[str, Any]:
    return _call("issue_refund_ticket", f"t{n}", quote_id=f"Q-000{n}")


def _ai(*calls: dict[str, Any]) -> AIMessage:
    return AIMessage("", tool_calls=list(calls))


def _run(
    script: list[AIMessage], *turns: str, version: str = "v1"
) -> tuple[list[int], int, str, _Scripted]:
    """Cents of each ticket, how many approvals staff were asked for, last reply, the model."""
    model = _Scripted(messages=iter(script), seen=[])
    agent = build_agent(version, model=model)
    config = {"configurable": {"thread_id": "t"}}
    asked = 0
    for turn in turns:
        response = agent.invoke({"messages": [("user", turn)]}, config)
        while pending := pending_approvals(response):
            asked += len(pending)
            response = agent.invoke(resume_command([True] * len(pending)), config)
    cents = [
        json.loads(m.content)["net_cents"]
        for m in response["messages"]
        if isinstance(m, ToolMessage)
        and m.name == "issue_refund_ticket"
        and "ticket_id" in m.content
    ]
    return cents, asked, extract_answer(response)[0].answer, model


BOTH_NAMES = ("stapler", "highlighter")


def test_the_customer_is_asked_which_item_and_staff_are_not_asked() -> None:
    script = [_ai(_quote(1, *BOTH_NAMES)), _ai(_ticket(1)), AIMessage("Which item?")]
    cents, asked, reply, model = _run(script, "I'm user128, I want a refund.")
    assert (cents, asked, reply) == ([], 0, "Which item?")
    assert "stapler, highlighter" in model.seen[2][-1].content


def test_an_extra_item_is_dropped() -> None:
    script = [
        _ai(_quote(1, *BOTH_NAMES)),
        _ai(_ticket(1)),
        _ai(_quote(2, "stapler")),
        _ai(_ticket(2)),
        AIMessage("done"),
    ]
    assert _run(script, "user128. Refund my stapler.")[:2] == ([1100], 1)


def test_a_repeated_ticket_gets_the_fixed_question() -> None:
    script = [_ai(_quote(1, *BOTH_NAMES)), _ai(_ticket(1)), _ai(_ticket(1))]
    cents, asked, reply, _ = _run(script, "I'm user128, I want a refund.")
    assert (cents, asked) == ([], 0)
    assert "I can refund: stapler, highlighter. Which would you like refunded?" in reply


def test_quoting_the_same_item_again_ends_in_the_question_not_a_loop() -> None:
    """The light I bought: the model was sure of the lamp and quoted it until out of steps."""
    script = [_ai(_quote(1, "stapler")), _ai(_ticket(1)), _ai(_quote(2, "stapler"))]
    script += [_ai(_ticket(2)), _ai(_quote(3, "stapler")), _ai(_ticket(3)), AIMessage("done")]
    turns = ("I'm user128. Refund the clipper I bought.", "Yes.")
    cents, asked, reply, model = _run(script[:4], turns[0])
    assert (cents, asked, len(model.seen)) == ([], 0, 4)
    assert reply.endswith("Would you like me to refund the stapler?")
    assert _run(script, *turns)[:3] == ([1100], 1, "done")


def test_a_ticket_in_the_same_message_as_its_quote_is_checked() -> None:
    script = [_ai(_quote(1, *BOTH_NAMES), _ticket(1)), AIMessage("Which item?")]
    assert _run(script, "I'm user128, I want a refund.")[:2] == ([], 0)


def test_the_ticket_goes_through_once_the_item_is_named() -> None:
    script = [
        _ai(_quote(1, *BOTH_NAMES)),
        _ai(_ticket(1)),
        AIMessage("Which item?"),
        _ai(_quote(2, "highlighter")),
        _ai(_ticket(2)),
        AIMessage("done"),
    ]
    cents, asked, _, _ = _run(script, "I'm user128, I want a refund.", "The highlighter.")
    assert (cents, asked) == ([400], 1)


def test_quoting_everything_for_a_question_is_fine() -> None:
    script = [_ai(_quote(1, *BOTH_NAMES)), AIMessage("Both.")]
    _, _, reply, model = _run(script, "I'm user128. What can I return?")
    assert (reply, len(model.seen)) == ("Both.", 2)


def test_v0_is_not_checked() -> None:
    call = _call("issue_refund_ticket", "t1", refund_amount=15.0)
    _, _, reply, model = _run_v0([_ai(call), AIMessage("ok")])
    assert (reply, len(model.seen)) == ("ok", 2)


def _run_v0(script: list[AIMessage]) -> tuple[None, None, str, _Scripted]:
    model = _Scripted(messages=iter(script), seen=[])
    response = build_agent("v0", model=model).invoke(
        {"messages": [("user", "I'm user128, I want a refund.")]},
        {"configurable": {"thread_id": "t"}},
    )
    return None, None, extract_answer(response)[0].answer, model


# ------------------------------------------------------------------ M3 review (T-063)


@pytest.mark.parametrize(
    "said",
    [
        "I want a refund please, thanks for all your help",
        "I want a refund, not all of it, just one thing",
        "refund please, user128. I use it each day",
        "I'm all set on my end, I just want a refund",
        "I want a refund. That's all.",
        "All the best, I want a refund",
    ],
)
def test_an_everyday_all_word_keeps_the_check_on(said: str) -> None:
    assert unrequested(BOTH, _talk(said)) == ["stapler", "highlighter"]


@pytest.mark.parametrize(
    "said",
    ["Refund them all.", "All of them please.", "Both, please.", "Refund everything I bought."],
)
def test_asking_for_every_item_still_counts(said: str) -> None:
    assert unrequested(BOTH, _talk(said)) == []


def test_an_order_id_must_match_whole() -> None:
    assert unrequested(BOTH, _talk("Please refund order ORD-128-12.")) == ["stapler", "highlighter"]


# ------------------------------------------------------------------ M3 review (T-064)


@pytest.mark.parametrize(
    ("item", "text"),
    [
        ("desk_lamp", "It's on my desk."),
        ("gift_card", "It was a gift."),
        ("usb_drive", "the usb"),
        ("water_bottle", "I drink a lot of water."),
        ("lunch_box", "I had lunch."),
    ],
)
def test_the_first_word_of_a_two_word_name_is_not_the_item(item: str, text: str) -> None:
    assert not names_item(item, text)


@pytest.mark.parametrize(
    ("item", "text"),
    [
        ("desk_lamp", "my desk lamp"),
        ("gift_card", "the gift card"),
        ("usb_drive", "the usb drive"),
        ("water_bottle", "the bottle"),
        ("lunch_box", "my lunchbox"),
        ("t_shirt", "the shirt"),
    ],
)
def test_the_last_word_or_whole_name_still_counts(item: str, text: str) -> None:
    assert names_item(item, text)


def test_a_ticket_for_a_quote_that_does_not_exist_is_stopped() -> None:
    """Fail closed: with no quote to check against, the ticket doesn't reach staff."""
    script = [_ai(_ticket(7)), _ai(_ticket(7))]
    cents, asked, reply, model = _run(script, "I'm user128. Refund my stapler.")
    assert (cents, asked) == ([], 0)
    assert "matches no quote" in model.seen[1][-1].content
    assert reply == "I haven't issued a refund for this yet. Which item would you like refunded?"


def test_after_the_correction_a_real_quote_goes_through() -> None:
    script = [_ai(_ticket(7)), _ai(_quote(1, "stapler")), _ai(_ticket(1)), AIMessage("done")]
    assert _run(script, "I'm user128. Refund my stapler.")[:2] == ([1100], 1)
