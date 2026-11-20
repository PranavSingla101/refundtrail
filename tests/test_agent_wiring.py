"""Wiring tests for the prompt, agent and CLI. No LLM: a fake chat model stands in."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage

from refundtrail import cli, prompts
from refundtrail.agent import Answer, build_agent, build_model, extract_answer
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
