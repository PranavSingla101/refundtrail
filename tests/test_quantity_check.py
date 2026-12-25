"""v1's quantity check: a stated number of units reaches the quote (T-069). No LLM."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from refundtrail.quantity_check import stated_units
from tests.test_damage_claims import _call, _run


@pytest.mark.parametrize(
    ("item", "text", "units"),
    [
        ("socks", "Also one pair of the socks had a hole; refund that pair too.", 1),
        ("socks", "just the one pair going back, i'll wear the others", 1),
        ("socks", "I bought three pairs of socks. Two pairs are too small.", 2),
        ("t_shirt", "please refund 1 of my t-shirts", 1),
        ("t_shirt", "refund one tshirt", 1),
        ("t_shirt", "2 of them please, refund those", 2),
        ("socks", "Refund a pair of socks.", 1),
        ("socks", "I only want 1 back.", 1),
    ],
)
def test_a_stated_quantity(item: str, text: str, units: int) -> None:
    found = stated_units(item, text)
    assert found is not None and found[0] == units


@pytest.mark.parametrize(
    "text",
    [
        "Refund my socks.",
        "I bought the socks 2 days ago.",
        "After 3 washes the socks shrank.",
        "The socks cost $5.00.",
        "Refund the socks from ORD-140-1.",
        "user 140 here, the socks don't fit.",
        "The socks, that's the one I mean.",
        "One thing: refund my socks.",
    ],
)
def test_other_numbers_are_not_quantities(text: str) -> None:
    assert stated_units("socks", text) is None


def _quote(*items: dict[str, Any]) -> AIMessage:
    return AIMessage("", tool_calls=[_call("quote_refund", user="user140", items=list(items))])


def _history() -> AIMessage:
    return AIMessage("", tool_calls=[_call("get_user_purchase_history", user="user140")])


SOCKS, ONE = {"name": "socks"}, {"name": "socks", "units": 1}
SNEAKERS = {"name": "sneakers"}


def test_the_quote_is_sent_back_before_it_runs() -> None:
    script = [_history(), _quote(SNEAKERS, SOCKS), _quote(SNEAKERS, ONE), AIMessage("ok")]
    ran, _reply, model = _run(script, "user140. Refund the sneakers and one pair of the socks.")
    assert [q["total_refund"] for q in ran] == ["$65.00"]
    assert '"units": 1 for socks' in model.seen[2][-1].content


def test_the_model_may_stand_by_its_quote() -> None:
    script = [_history(), _quote(SOCKS), _quote(SOCKS), AIMessage("ok")]
    ran, _reply, model = _run(script, "user140. One pair of socks is torn. I want them refunded.")
    assert [q["total_refund"] for q in ran] == ["$15.00"]
    assert len(model.seen) == 4  # asked once, not again


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("user140. Refund one pair of socks.", ONE),  # already carried
        ("user140. Refund my socks.", SOCKS),  # no number given
        ("user140. Refund 3 pairs of socks.", SOCKS),  # that is all of them
        ("user140. One pair of socks is torn, refund all of them.", SOCKS),
        ("user140. Refund one pair of sneakers.", SNEAKERS),  # only one was bought
    ],
)
def test_a_complete_quote_runs_at_once(text: str, quote: dict[str, Any]) -> None:
    ran, reply, model = _run([_history(), _quote(quote), AIMessage("ok")], text)
    assert (len(ran), reply, len(model.seen)) == (1, "ok", 3)


def test_a_later_number_replaces_an_earlier_one() -> None:
    script = [_history(), _quote(SOCKS), AIMessage("ok")]
    _ran, _reply, model = _run(
        [*script[:2], _quote({"name": "socks", "units": 2}), script[2]],
        "user140. Refund one pair of socks.\nActually, 2 pairs of socks please.",
    )
    assert '"units": 2 for socks' in model.seen[2][-1].content


def test_the_new_conversations_have_their_amounts() -> None:
    from evals.conversations import quantity_conversations

    amounts = {c.id: c.expected_ticket_cents for c in quantity_conversations()}
    assert len(amounts) == 16
    assert amounts["t069-001"] == 6500  # sneakers and one pair of socks
    assert amounts["t069-015"] == 2400  # asks for 3 t-shirts, one is already refunded


def test_only_the_number_is_taken_from_the_second_quote() -> None:
    """Redoing the quote, the model dropped the damage claim, and with it the human review."""
    torn = {"name": "socks", "claims_damage": True}
    script = [_history(), _quote(SNEAKERS, torn), _quote(ONE), AIMessage("ok")]
    ran, _reply, _model = _run(
        script, "user140. Refund the sneakers. One pair of socks arrived torn, refund that pair."
    )
    assert [(q["total_refund"], q["needs_human_review"]) for q in ran] == [("$65.00", True)]


def test_a_question_instead_of_a_quote_reaches_the_customer() -> None:
    script = [_history(), _quote(SOCKS), AIMessage("Which pair?")]
    ran, reply, _model = _run(script, "user140. Refund one pair of socks.")
    assert (ran, reply) == ([], "Which pair?")
