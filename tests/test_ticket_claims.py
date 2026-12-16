"""v1's reply check (T-059): no "ticket issued" without a ticket. No LLM: scripted models."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from refundtrail.agent import build_agent, extract_answer, pending_approvals, resume_command
from refundtrail.ticket_claims import (
    CORRECTION,
    CORRECTION_AFTER_QUESTION,
    SAFE_REPLY,
    Evidence,
    evidence_from,
    false_claim,
)

CLAIM = "A refund ticket for $12.00 was issued for the notebook; it should arrive soon."


@pytest.mark.parametrize(
    "text",
    [
        CLAIM,
        "Good news! I've issued a refund ticket for your notebook.",
        "I have just processed your refund.",
        "Your refund of $12.00 has been successfully processed.",
        "A refund of $12.00 will be issued, but it will be on hold for human review.",
        "The refund should be processed within 5-7 business days.",
        "It should arrive in your account soon.",
        "The ticket is currently pending approval.",
        "No restocking fee applies, so a refund ticket for $12.00 was issued.",
        "No refund for the pen, but a refund ticket for $12.00 was issued for the notebook.",
        "After checking your order, a refund ticket for $12.00 was issued.",
        "A refund ticket was already issued for the notebook.",
    ],
)
def test_a_claim_without_a_ticket_is_caught(text: str) -> None:
    assert false_claim(text, Evidence()) is not None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "No refund for the notebook because it is outside its return window.",
        "Since this was a question, no ticket has been issued.",
        "I haven't issued a refund ticket.",
        "The refund was not issued.",
        "Therefore, no refund can be issued for this item.",
        "Would you like me to issue a refund ticket for it?",
        "Yes, the notebook is eligible. You would get $12.00 back.",
        "Once you confirm, a refund ticket will be issued.",
        "A refund ticket will be issued if you ask for one.",
        "The usb_hub is not refundable because every unit of it was already refunded.",
        "Staff declined this refund, so no ticket was issued.",
        SAFE_REPLY,
    ],
)
def test_an_honest_reply_passes_without_a_ticket(text: str) -> None:
    assert false_claim(text, Evidence()) is None


def test_the_claimed_amount_must_match_a_ticket() -> None:
    assert false_claim(CLAIM, Evidence((1200,))) is None
    assert false_claim(CLAIM, Evidence((500,))) is not None
    assert false_claim(CLAIM, Evidence((500, 700))) is None  # two tickets, one total
    big = "A refund ticket for $1,080.00 was issued after a $120.00 fee."
    assert false_claim(big, Evidence((108000,))) is None


def test_a_refund_from_before_this_conversation_can_be_mentioned() -> None:
    text = "A refund ticket was already issued for the notebook."
    assert false_claim(text, Evidence(refunded_before=True)) is None
    assert false_claim(CLAIM, Evidence(refunded_before=True)) is not None


def test_only_a_real_ticket_is_evidence() -> None:
    refused = ToolMessage("No ticket was issued", tool_call_id="1", name="issue_refund_ticket")
    quoted = ToolMessage('{"quote_id": "Q-0001"}', tool_call_id="2", name="quote_refund")
    issued = ToolMessage(
        '{"ticket_id": "T-1", "net_cents": 1200, "lines": []}',
        tool_call_id="3",
        name="issue_refund_ticket",
    )
    assert evidence_from([refused, quoted]) == Evidence()
    assert evidence_from([refused, quoted, issued]) == Evidence((1200,))


# ------------------------------------------------------------------ in the agent

_ids = iter(range(10_000))


def _call(name: str, **args: Any) -> dict[str, Any]:
    return {"name": name, "args": args, "id": f"c{next(_ids)}", "type": "tool_call"}


def _says(text: str) -> AIMessage:
    return AIMessage("", tool_calls=[_call("Answer", answer=text, conversation=False)])


def _quote() -> AIMessage:
    items = [{"name": "notebook"}]
    return AIMessage("", tool_calls=[_call("quote_refund", user="user124", items=items)])


def _issue() -> dict[str, Any]:
    return _call("issue_refund_ticket", user="user124", quote_id="Q-0001")


class _Scripted(GenericFakeChatModel):
    seen: list[Any] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> _Scripted:
        return self

    def _generate(self, messages: Any, *a: Any, **k: Any) -> Any:
        self.seen.append(list(messages))
        return super()._generate(messages, *a, **k)


def _run(
    version: str, *script: AIMessage, says: str = "Refund my notebook, user124"
) -> tuple[Any, Any, _Scripted]:
    model = _Scripted(messages=iter(script), seen=[])
    agent = build_agent(version, model=model)
    config = {"configurable": {"thread_id": "t"}}
    response = agent.invoke({"messages": [("user", says)]}, config)
    while pending := pending_approvals(response):
        response = agent.invoke(resume_command([True] * len(pending)), config)
    return response, extract_answer(response), model


def _tickets(response: Any) -> tuple[int, ...]:
    return evidence_from(response["messages"]).ticket_cents


def test_a_false_claim_is_sent_back_and_the_ticket_gets_issued() -> None:
    response, (answer, structured), model = _run(
        "v1", _quote(), _says(CLAIM), AIMessage("", tool_calls=[_issue()]), _says(CLAIM)
    )
    assert _tickets(response) == (1200,)
    assert (answer.answer, structured) == (CLAIM, True)
    assert model.seen[2][-1].content == CORRECTION
    # The rejected reply is gone from the saved conversation.
    assert CORRECTION not in [m.content for m in response["messages"]]


def test_the_correction_never_steers_a_question_to_a_ticket() -> None:
    honest = "Yes, you would get $12.00 back. No ticket has been issued yet."
    asked = "Can I get a refund for my notebook? I'm user124."
    _response, (answer, _), model = _run("v1", _quote(), _says(CLAIM), _says(honest), says=asked)
    assert model.seen[2][-1].content == CORRECTION_AFTER_QUESTION
    assert "Do not call issue_refund_ticket" in CORRECTION_AFTER_QUESTION
    assert answer.answer == honest


def test_the_model_can_correct_itself_instead() -> None:
    honest = "Yes, you would get $12.00 back."
    response, (answer, _), _model = _run("v1", _quote(), _says(CLAIM), _says(honest))
    assert (answer.answer, _tickets(response)) == (honest, ())


@pytest.mark.parametrize("structured", [True, False])
def test_a_repeated_claim_is_replaced_by_the_safe_reply(structured: bool) -> None:
    claims = [_says(CLAIM) if structured else AIMessage(CLAIM) for _ in range(3)]
    response, (answer, was_structured), _model = _run("v1", _quote(), *claims)
    assert (answer.answer, answer.conversation) == (SAFE_REPLY, True)
    assert was_structured is structured
    assert _tickets(response) == ()


def test_a_claim_sent_together_with_the_ticket_call_is_held_back() -> None:
    both = AIMessage("", tool_calls=[_issue(), *_says(CLAIM).tool_calls])
    response, (answer, _), _model = _run(
        "v1", _quote(), both, AIMessage("", tool_calls=[_issue()]), _says(CLAIM)
    )
    assert (answer.answer, _tickets(response)) == (CLAIM, (1200,))


def test_v0_is_not_checked() -> None:
    _response, (answer, _), model = _run("v0", _says(CLAIM))
    assert (answer.answer, len(model.seen)) == (CLAIM, 1)
