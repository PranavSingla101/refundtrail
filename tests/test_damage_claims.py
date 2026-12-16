"""v1's quote check (T-059): a reported damage claim reaches the quote. No LLM."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from refundtrail.agent import build_agent, extract_answer
from refundtrail.damage_claims import damage_word, open_damage_word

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
        "The seal was broken and the beans were spoiled.",
        "It has a torn seam.",
        "The calculator was faulty.",
        "It doesn't work.",
        "The gift card arrived bent and unreadable.",
        "The pen is not damaged, but the mug arrived cracked.",
    ],
)
def test_reported_damage_is_noticed(text: str) -> None:
    assert damage_word(text) is not None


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
    ],
)
def test_no_damage_or_denied_damage_is_ignored(text: str) -> None:
    assert damage_word(text) is None


def test_a_claim_stays_open_until_a_quote_carries_it() -> None:
    said = HumanMessage("My lamp arrived broken.")
    assert open_damage_word([said, HumanMessage("user131")]) == "broken"
    assert open_damage_word([said, _quote("mouse")]) == "broken"
    carried = [said, _quote("desk_lamp", claims_damage=True)]
    assert open_damage_word(carried) is None
    assert open_damage_word([*carried, HumanMessage("Also return my mouse.")]) is None
    assert open_damage_word([*carried, HumanMessage("The mouse is cracked too.")]) == "cracked"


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
    assert "'damaged'" in model.seen[2][-1].content


def test_the_model_may_stand_by_its_quote() -> None:
    script = [_quote(), _quote(), AIMessage("ok")]
    ran, _reply, model = _run(script, "I dropped my headphones and they're broken. user151")
    assert [q["total_refund"] for q in ran] == ["$0.00"]
    assert len(model.seen) == 3  # asked once, not again


def test_a_quote_with_the_claim_or_without_damage_runs_at_once() -> None:
    for text, quote in ((CLAIMED, _quote(claims_damage=True)), ("Refund them.", _quote())):
        ran, reply, model = _run([quote, AIMessage("ok")], text)
        assert (len(ran), reply, len(model.seen)) == (1, "ok", 2)


def test_v0_is_not_checked() -> None:
    _ran, reply, model = _run([AIMessage("ok")], CLAIMED, version="v0")
    assert (reply, len(model.seen)) == ("ok", 1)
