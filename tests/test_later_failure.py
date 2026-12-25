"""Items that worked first and failed later get no damage claim (T-068). No LLM."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from refundtrail.damage_claims import open_damage_report
from refundtrail.later_failure import failed_later, items_failed_later
from tests.test_damage_claims import _quote, _run


@pytest.mark.parametrize(
    "text",
    [
        "These headphones have packed in. Worked fine for about a month and now nothing.",
        "It ran perfectly until last Tuesday, then died.",
        "After three weeks of normal use the handle snapped.",
        "Two months in, the zip has gone.",
        "It arrived in perfect condition, but after a month it cracked.",
        "It was great at first. It's stopped charging now.",
        "The seam gave way after a few washes.",
        "I had no problems with it for weeks and now it's faulty.",
        "It started leaking a few days ago.",
    ],
)
def test_failed_after_use(text: str) -> None:
    assert failed_later(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "I want a refund.",
        "My headphones are broken.",  # no hint of when: the model decides
        "It arrived broken.",
        "It arrived broken three weeks ago and I only have time to write now.",
        "It was cracked when I opened it last week. I started a claim but gave up.",
        "It never worked. I tried it every day for a week.",
        "It has been faulty since day one, for two months now.",
        "After two weeks I finally unpacked it and it was smashed.",
        "After a week of waiting it showed up cracked.",
        "The box looked fine but the mug was cracked.",
        "It was already torn when it came, and after a week it got worse.",
        "The outside was fine, but inside the box the screen was cracked. I've been away since.",
        "I've been happy with this shop for years. The lamp came dented.",
        "It wasn't working when I first plugged it in yesterday.",
    ],
)
def test_a_fault_on_arrival_or_no_timing_keeps_its_claim(text: str) -> None:
    assert not failed_later(text)


def test_with_several_items_only_the_one_that_failed_later() -> None:
    text = "The mug arrived cracked. The lamp worked for a month and then died. Refund both."
    assert items_failed_later(["mug", "desk_lamp"], [], text) == {"desk_lamp"}
    one_sentence = "The mug came cracked, but the lamp was fine for a month and then died."
    assert items_failed_later(["mug", "desk_lamp"], [], one_sentence) == {"desk_lamp"}
    # Quoted on its own, an item isn't blamed for what was said about another one.
    assert items_failed_later(["mug"], ["desk_lamp"], text) == set()
    assert items_failed_later(["mug", "desk_lamp"], [], "It worked for a month.") == set()


def test_the_claim_is_taken_off_before_the_quote_runs() -> None:
    script = [_quote(claims_damage=True), AIMessage("ok")]
    ran, _reply, model = _run(
        script, "user151. My headphones worked fine for a month and now nothing. Refund them."
    )
    assert [q["total_refund"] for q in ran] == ["$0.00"]
    assert len(model.seen) == 2


def test_a_real_arrival_claim_still_pays() -> None:
    script = [_quote(claims_damage=True), AIMessage("ok")]
    ran, _reply, _model = _run(
        script, "user151. My headphones arrived broken a month ago, I'm only writing now. Refund!"
    )
    assert [q["total_refund"] for q in ran] == ["$35.00"]


def test_a_later_fault_is_not_a_claim_to_insist_on() -> None:
    assert open_damage_report([HumanMessage("It worked for a month and now it's faulty.")]) is None
