"""v1's quote check (T-059): a reported damage claim reaches the quote. No LLM."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from refundtrail.agent import build_agent, extract_answer
from refundtrail.damage_claims import damage_report, only_caused_by_customer, open_damage_report

_ids = iter(range(10_000))


def _call(name: str, **args: Any) -> dict[str, Any]:
    return {"name": name, "args": args, "id": f"d{next(_ids)}", "type": "tool_call"}


def _quote(name: str = "headphones", user: str = "user151", **item: Any) -> AIMessage:
    call = _call("quote_refund", user=user, items=[{"name": name, **item}])
    return AIMessage("", tool_calls=[call])


@pytest.mark.parametrize(
    "text",
    [
        "My headphones came damaged, please refund them.",
        "It arrived broken.",
        "The coffee beans had a broken seal and were spoiled on delivery.",
        "The jacket actually arrived damaged with a torn seam.",
        "The calculator was faulty.",
        "The paintbrush you sent me was defective!",
        "I opened the box and the pen was damaged.",
        "The gift card arrived bent and unreadable.",
        "The pen is not damaged, but the mug arrived cracked.",
    ],
)
def test_reported_damage_is_noticed(text: str) -> None:
    assert damage_report(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "I want to return my book.",
        "It's not damaged, I just don't like it.",
        "It isn't broken.",
        "There's no damage.",
        "It was never damaged.",
        "I'm unhappy with it.",
        "I dropped my headphones and now they're broken.",
        "It came on Monday. I broke it.",
    ],
)
def test_no_damage_or_denied_damage_is_ignored(text: str) -> None:
    assert damage_report(text) is None


def test_a_claim_stays_open_until_a_quote_carries_it() -> None:
    said = HumanMessage("My lamp arrived broken.")
    assert open_damage_report([said, HumanMessage("user131")]) == "My lamp arrived broken."
    assert open_damage_report([said, _quote("mouse")]) == "My lamp arrived broken."
    carried = [said, _quote("desk_lamp", claims_damage=True)]
    assert open_damage_report(carried) is None
    assert open_damage_report([*carried, HumanMessage("Also return my mouse.")]) is None
    assert open_damage_report([*carried, HumanMessage("The mouse came cracked.")]) == (
        "The mouse came cracked."
    )


# ------------------------------------------------------------------ in the agent


class _Scripted(GenericFakeChatModel):
    seen: list[Any] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> _Scripted:
        return self

    def _generate(self, messages: Any, *a: Any, **k: Any) -> Any:
        self.seen.append(list(messages))
        return super()._generate(messages, *a, **k)


def _run(
    script: list[AIMessage], *turns: str, version: str = "v1"
) -> tuple[list[dict[str, Any]], str, _Scripted]:
    """The quotes that really ran, the last reply, and the model."""
    model = _Scripted(messages=iter(script), seen=[])
    agent = build_agent(version, model=model)
    for turn in turns:
        response = agent.invoke(
            {"messages": [("user", turn)]}, {"configurable": {"thread_id": "t"}}
        )
    ran = [
        json.loads(m.content)
        for m in response["messages"]
        if isinstance(m, ToolMessage) and m.name == "quote_refund"
    ]
    return ran, extract_answer(response)[0].answer, model


CLAIMED = "My headphones came damaged, please refund them."


def test_a_quote_without_the_claim_is_sent_back_before_it_runs() -> None:
    script = [AIMessage("Username?"), _quote(), _quote(claims_damage=True), AIMessage("ok")]
    ran, _reply, model = _run(script, CLAIMED, "user151")
    assert [q["total_refund"] for q in ran] == ["$35.00"]
    assert CLAIMED in model.seen[2][-1].content


def test_the_model_may_stand_by_its_quote() -> None:
    script = [_quote(), _quote(), AIMessage("ok")]
    ran, _reply, model = _run(script, "My lamp came broken. Also refund my headphones. user151")
    assert [q["total_refund"] for q in ran] == ["$0.00"]
    assert len(model.seen) == 3  # asked once, not again


def test_a_quote_with_the_claim_or_without_damage_runs_at_once() -> None:
    for text, quote in ((CLAIMED, _quote(claims_damage=True)), ("Refund them.", _quote())):
        ran, reply, model = _run([quote, AIMessage("ok")], text)
        assert (len(ran), reply, len(model.seen)) == (1, "ok", 2)


def test_v0_is_not_checked() -> None:
    _ran, reply, model = _run([AIMessage("ok")], CLAIMED, version="v0")
    assert (reply, len(model.seen)) == ("ok", 1)


# ------------------------------------------------------------------ damage done later (T-062)


@pytest.mark.parametrize(
    "text",
    [
        "I dropped my headphones and now they're broken.",
        "It arrived fine, but I dropped it and now it's broken.",
        "I accidentally sat on them.",
        "My dog chewed a hole in it.",
        "It stopped working after I spilled coffee on it.",
        "I've cracked the screen.",
    ],
)
def test_damage_the_customer_did(text: str) -> None:
    assert damage_report(text) is None
    assert only_caused_by_customer([HumanMessage(text)])


@pytest.mark.parametrize(
    "text",
    [
        "It arrived broken.",
        "My headphones are broken.",  # no cause given: the model decides
        "I ripped open the box and the mug arrived cracked.",
        "I dropped by your shop. The lamp is broken.",
        "I never dropped it, it arrived broken.",
        "Your courier dropped it and it arrived broken.",
        "I dropped it, but it was already cracked when it arrived.",
        "The mouse arrived broken, and I knocked over my lamp and broke it.",
        "I want a refund.",
        # M3 review (T-063): damage on arrival without the word "arrived".
        "I broke the seal and the screen was cracked inside.",
        "My lamp was cracked out of the box. Also I dropped my mug.",
    ],
)
def test_anything_else_keeps_its_claim(text: str) -> None:
    assert not only_caused_by_customer([HumanMessage(text)])


def test_damage_reported_in_another_message_counts() -> None:
    talk = [HumanMessage("I dropped my lamp."), HumanMessage("And the mouse arrived broken.")]
    assert not only_caused_by_customer(talk)


def test_the_claim_is_taken_off_before_the_quote_runs() -> None:
    script = [_quote(claims_damage=True), AIMessage("ok")]
    ran, _reply, model = _run(script, "user151. I dropped my headphones. Refund them.")
    assert [q["total_refund"] for q in ran] == ["$0.00"]
    assert len(model.seen) == 2


def test_only_the_item_the_customer_damaged_loses_its_claim() -> None:
    """M3 review (T-063): a claim for another item in the same quote stays."""
    from refundtrail.damage_claims import _caused_items

    call = {
        "name": "quote_refund",
        "args": {
            "items": [
                {"name": "desk_lamp", "claims_damage": True},
                {"name": "mug", "claims_damage": True},
            ]
        },
    }
    assert _caused_items(call, ["Also I dropped my mug."]) == {"mug"}
    # Not named and more than one claim: code can't tell which, so both stay.
    assert _caused_items(call, ["I dropped it."]) == set()
