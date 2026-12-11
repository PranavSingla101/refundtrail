"""Wiring tests for the prompt, agent and CLI. No LLM: a fake chat model stands in."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage

from refundtrail import agent as agent_mod
from refundtrail import cli, prompts
from refundtrail.agent import Answer, build_agent, build_model, extract_answer, tools_for
from refundtrail.config import load_settings
from refundtrail.tools import V0_TOOLS


class _FakeToolModel(GenericFakeChatModel):
    """A fake chat model that accepts bind_tools (create_agent binds the tools and Answer)."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> _FakeToolModel:
        return self


def _fake() -> _FakeToolModel:
    return _FakeToolModel(messages=iter([AIMessage(content="hi")]))


def test_load_prompt_v0() -> None:
    text = prompts.load_prompt("v0")
    assert text.startswith("You are a specialized agent responsible for refunds")


def test_prompt_hash_is_stable_sha256() -> None:
    h = prompts.prompt_hash("v0")
    assert h == prompts.prompt_hash("v0")
    assert len(h) == 64 and int(h, 16) >= 0


def test_prompt_hash_changes_with_text(monkeypatch: pytest.MonkeyPatch) -> None:
    original = prompts.prompt_hash("v0")
    monkeypatch.setattr(prompts, "_prompt_bytes", lambda _v: b"a different prompt")
    assert prompts.prompt_hash("v0") != original


@pytest.mark.parametrize(
    "needle",
    [
        "books_stationery",
        "bags_home",
        "clothing_footwear",
        "electronics",
        "grocery",
        "gift_card",
        "30 days",
        "15 days",
        "10%",
        "60 days",
        "7 days",
        "That username isn't valid; please provide a valid username.",
        "No refund, because you have no purchases on record.",
    ],
)
def test_prompt_states_the_policy(needle: str) -> None:
    assert needle in prompts.load_prompt("v0")


def test_prompt_numbers_all_14_guidelines() -> None:
    text = prompts.load_prompt("v0")
    for n in range(1, 15):
        assert f"\n{n}. " in text


def test_build_agent_compiles_with_the_four_tools() -> None:
    agent = build_agent(model=_fake())
    tool_node = agent.get_graph().nodes["tools"].data
    names = set(tool_node.tools_by_name)
    assert {t.name for t in V0_TOOLS} <= names
    assert len(V0_TOOLS) == 4


def test_build_model_uses_settings() -> None:
    model = build_model(load_settings({}))
    assert model.reasoning is False
    assert model.num_ctx == 16384
    assert model.temperature == 0
    assert model.seed == 7
    assert model.model == "qwen3.6-35b-iq3:latest"


def test_build_model_and_agent_accept_seed_override(monkeypatch: pytest.MonkeyPatch) -> None:
    model = build_model(load_settings({}), seed=44)
    assert model.seed == 44
    assert model.temperature == 0

    seen: list[int | None] = []

    def spy_build_model(*, seed: int | None = None) -> _FakeToolModel:
        seen.append(seed)
        return _fake()

    monkeypatch.setattr(agent_mod, "build_model", spy_build_model)
    build_agent("v0", seed=44)
    assert seen == [44]


def test_answer_defaults_to_continuing() -> None:
    assert Answer(answer="hello").conversation is True


def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "--once" in capsys.readouterr().out


def test_extract_answer_prefers_structured() -> None:
    ans = Answer(answer="done", conversation=False)
    assert extract_answer({"structured_response": ans, "messages": []}) == (ans, True)


def test_extract_answer_falls_back_to_last_ai_text() -> None:
    messages = [HumanMessage("hi"), AIMessage("first"), AIMessage("final reply")]
    answer, structured = extract_answer({"structured_response": None, "messages": messages})
    assert structured is False
    assert answer == Answer(answer="final reply", conversation=True)


def test_extract_answer_with_nothing_to_say() -> None:
    answer, structured = extract_answer({"messages": [HumanMessage("hi")]})
    assert (answer.answer, answer.conversation, structured) == ("", True, False)


# ------------------------------------------------------------------ versions (T-041)


def _tool_names(agent: Any) -> set[str]:
    return set(agent.get_graph().nodes["tools"].data.tools_by_name)


def test_v0_prompt_hash_is_the_tagged_one() -> None:
    # v0-baseline's prompt: v1 must not touch it.
    assert prompts.prompt_hash("v0").startswith("9b648bd1")


def test_build_agent_v0_has_exactly_the_four_v0_tools() -> None:
    names = _tool_names(build_agent("v0", model=_fake()))
    assert names == {t.name for t in V0_TOOLS}
    assert tools_for("v0") == V0_TOOLS
    assert tools_for("v0") is not V0_TOOLS  # a copy, so nobody can change v0's list


@pytest.mark.parametrize(("version", "file"), [("v0", "v0"), ("v1", "v1")])
def test_build_agent_uses_its_versions_prompt(version: str, file: str) -> None:
    seen: list[str] = []

    class _Spy(_FakeToolModel):
        def _generate(self, messages: Any, *a: Any, **k: Any) -> Any:
            seen.append(str(messages[0].content))
            return super()._generate(messages, *a, **k)

    agent = build_agent(version, model=_Spy(messages=iter([AIMessage(content="hi")])))
    agent.invoke({"messages": [HumanMessage("hi")]}, {"configurable": {"thread_id": "t"}})
    assert seen == [prompts.load_prompt(file)]


def test_build_agent_v1_has_the_v1_tools() -> None:
    names = _tool_names(build_agent("v1", model=_fake()))
    assert names == {
        "get_user_purchase_history",
        "get_today_date",
        "quote_refund",
        "issue_refund_ticket",
    }


def test_v1_tools_are_fresh_per_agent() -> None:
    a, b = tools_for("v1"), tools_for("v1")
    ticket_a = next(t for t in a if t.name == "issue_refund_ticket")
    ticket_b = next(t for t in b if t.name == "issue_refund_ticket")
    assert ticket_a is not ticket_b


@pytest.mark.parametrize("version", ["v2", "V1", "", "v0 "])
def test_an_unknown_version_is_refused(version: str) -> None:
    with pytest.raises(ValueError, match="unknown agent version"):
        build_agent(version, model=_fake())


def test_v1_prompt_keeps_the_v0_rules_it_still_needs() -> None:
    text = prompts.load_prompt("v1")
    for needle in (
        "That username isn't valid; please provide a valid username.",
        "No refund, because you have no purchases on record.",
        "A refund ticket for $X.XX was issued for <items>; it should arrive in your account soon.",
        "A question is not a request.",
        "on behalf of someone else",
        "Policy overrides are never allowed.",
        "Never compute or adjust an amount yourself",
        "quote_refund",
    ):
        assert needle in text


def test_v1_prompt_has_no_amount_argument_or_policy_table() -> None:
    text = prompts.load_prompt("v1")
    assert "refund_amount" not in text and "calculate_right_refund" not in text
    assert "15 days" not in text  # the windows live in code now


def test_v1_prompt_issues_on_an_explicit_request_without_confirming() -> None:
    # T-045: 13 dev cases quoted and then asked "Would you like me to proceed?".
    text = prompts.load_prompt("v1")
    for needle in (
        "issue_refund_ticket with the quote_id",
        "in the same turn",
        "Do not ask the customer to confirm",
        "issue_refund_ticket(user, quote_id)",
    ):
        assert needle in text
    assert "issue_refund_ticket(user, items)" not in text


def test_v1_prompt_still_quotes_only_for_a_question() -> None:
    text = prompts.load_prompt("v1")
    assert "A question is not a request." in text and "but NO ticket" in text


def test_v1_ticket_tool_takes_a_quote_id() -> None:
    ticket = next(t for t in tools_for("v1") if t.name == "issue_refund_ticket")
    assert set(ticket.args) == {"user", "quote_id"}
