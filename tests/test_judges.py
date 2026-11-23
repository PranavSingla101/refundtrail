"""Judge factory: JSON repair, backoff, the fallback chain. A fake Ollama client, no network."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import ollama
import pytest
from pydantic import BaseModel

from evals.judges import (
    BadJudgeOutput,
    CloudNotAllowed,
    JudgeChain,
    JudgeModel,
    QuotaExhausted,
    chain_of,
    is_cloud,
    judge_infos,
    make_judge,
    think_for,
    unload,
)
from refundtrail.config import Settings

CLOUD = "gpt-oss:120b-cloud"
CLOUD_2 = "gpt-oss:20b-cloud"
LOCAL_MODEL = "qwen3.6-35b-iq3:latest"
GOOD = '{"score": 0.5, "reason": "ok"}'


class Verdict(BaseModel):
    score: float
    reason: str


class FakeClient:
    """Plays back replies (text) and errors, and records every call."""

    def __init__(self, *script: str | Exception) -> None:
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []

    def chat(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(
            message=SimpleNamespace(content=item), prompt_eval_count=100, eval_count=10
        )


def error(status: int) -> ollama.ResponseError:
    return ollama.ResponseError("nope", status)


def judge(
    *script: str | Exception, model: str = CLOUD, backoff: tuple[float, ...] = (1.0, 2.0)
) -> tuple[JudgeModel, FakeClient, list[float]]:
    client, waits = FakeClient(*script), []
    model_ = JudgeModel(
        model,
        base_url="http://fake",
        num_ctx=16384,
        client=client,
        sleep=waits.append,
        backoff=backoff,
    )
    return model_, client, waits


# ------------------------------------------------------------------ requests


def test_request_pins_temperature_context_schema_and_think() -> None:
    j, client, _ = judge(GOOD)
    assert j.generate("p", Verdict) == Verdict(score=0.5, reason="ok")
    call = client.calls[0]
    assert call["model"] == CLOUD
    assert call["think"] == "low"
    assert call["options"] == {"temperature": 0, "num_ctx": 16384}
    assert call["format"] == Verdict.model_json_schema()


@pytest.mark.parametrize(
    ("model", "think"), [(CLOUD, "low"), (CLOUD_2, "low"), (LOCAL_MODEL, False)]
)
def test_think_per_model(model: str, think: str | bool) -> None:
    assert think_for(model) == think


def test_without_a_schema_the_text_comes_back() -> None:
    j, client, _ = judge("just text")
    assert j.generate("p") == "just text"
    assert client.calls[0]["format"] is None


def test_deepeval_entry_points_use_the_schema() -> None:
    j, client, _ = judge(GOOD, GOOD)
    assert j.generate_with_schema("p", schema=Verdict).score == 0.5
    assert asyncio.run(j.a_generate_with_schema("p", schema=Verdict)).score == 0.5
    assert all(c["format"] for c in client.calls)


def test_a_type_error_is_not_swallowed_into_a_schemaless_retry() -> None:
    j, client, _ = judge(TypeError("bug"), GOOD)
    with pytest.raises(TypeError):
        j.generate_with_schema("p", schema=Verdict)
    assert len(client.calls) == 1


# ------------------------------------------------------------------ JSON repair


@pytest.mark.parametrize(
    "reply",
    [
        f"```json\n{GOOD}\n```",
        f"```\n{GOOD}\n```",
        f"```json\n{GOOD}",  # fence never closed
        f"Here is the verdict:\n{GOOD}\nHope that helps.",
        f"  {GOOD}\n",
    ],
)
def test_fences_and_prose_are_stripped(reply: str) -> None:
    j, client, _ = judge(reply)
    assert j.generate("p", Verdict).score == 0.5
    assert len(client.calls) == 1
    assert j.bad_json == 0


def test_bad_shape_is_retried_with_the_error_then_works() -> None:
    j, client, waits = judge('{"score": 0.5, "reason": ["a"]}', GOOD)
    assert j.generate("p", Verdict).reason == "ok"
    assert j.bad_json == 1
    assert waits == []
    retry = client.calls[1]["messages"]
    assert [m["role"] for m in retry] == ["user", "assistant", "user"]
    assert retry[0]["content"] == "p"
    assert "reason" in retry[2]["content"]


def test_bad_json_every_time_raises() -> None:
    j, client, _ = judge("no", "still no", "{}")
    with pytest.raises(BadJudgeOutput, match="Verdict"):
        j.generate("p", Verdict)
    assert len(client.calls) == 3
    assert len(client.calls[2]["messages"]) == 3  # only the last bad reply is kept


# ------------------------------------------------------------------ rate limits


def test_429_then_success_waits_once() -> None:
    j, client, waits = judge(error(429), GOOD)
    assert j.generate("p", Verdict).score == 0.5
    assert waits == [1.0]
    assert len(client.calls) == 2


@pytest.mark.parametrize("status", [429, 402])
def test_quota_every_time_raises_quota_exhausted(status: int) -> None:
    j, client, waits = judge(*[error(status)] * 3)
    with pytest.raises(QuotaExhausted, match=CLOUD):
        j.generate("p", Verdict)
    assert waits == [1.0, 2.0]
    assert len(client.calls) == 3


def test_server_errors_are_retried_but_are_not_quota() -> None:
    j, _, waits = judge(*[error(503)] * 3)
    with pytest.raises(ollama.ResponseError):
        j.generate("p", Verdict)
    assert waits == [1.0, 2.0]


def test_other_errors_are_raised_at_once() -> None:
    j, client, waits = judge(error(400), GOOD)
    with pytest.raises(ollama.ResponseError):
        j.generate("p", Verdict)
    assert waits == []
    assert len(client.calls) == 1


# ------------------------------------------------------------------ tokens


def test_cloud_tokens_include_failed_json_tries() -> None:
    j, _, _ = judge("bad", GOOD)
    j.generate("p", Verdict)
    assert j.tokens == 220


def test_local_tokens_are_not_counted() -> None:
    j, _, _ = judge(GOOD, model=LOCAL_MODEL)
    j.generate("p", Verdict)
    assert j.tokens == 0


# ------------------------------------------------------------------ chain


def test_chain_uses_the_first_judge_while_it_works() -> None:
    a, _, _ = judge(GOOD)
    b, b_client, _ = judge(GOOD, model=CLOUD_2)
    chain = JudgeChain([a, b])
    chain.generate("p", Verdict)
    assert chain.last_used == CLOUD
    assert b_client.calls == []


def test_chain_falls_back_in_order_and_counts_tokens() -> None:
    a, _, _ = judge(*[error(429)] * 3)
    b, _, _ = judge(*[error(429)] * 3, model=CLOUD_2)
    c, _, _ = judge(GOOD, model=LOCAL_MODEL)
    chain = JudgeChain([a, b, c])
    assert chain.generate("p", Verdict).score == 0.5
    assert chain.last_used == LOCAL_MODEL
    assert chain.tokens == 0


def test_tokens_add_up_across_a_fallback() -> None:
    a, _, _ = judge(GOOD, *[error(429)] * 3)
    b, _, _ = judge(GOOD, model=CLOUD_2)
    chain = JudgeChain([a, b])
    chain.generate("p", Verdict)
    assert (chain.last_used, chain.tokens) == (CLOUD, 110)
    chain.generate("p", Verdict)
    assert (chain.last_used, chain.tokens) == (CLOUD_2, 220)
    assert chain.used == [CLOUD, CLOUD_2]  # this score took two judges
    chain.clear_used()
    assert chain.used == []


def test_an_exhausted_judge_is_not_tried_again() -> None:
    a, a_client, _ = judge(*[error(429)] * 3)
    b, _, _ = judge(GOOD, GOOD, model=CLOUD_2)
    chain = JudgeChain([a, b])
    chain.generate("p", Verdict)
    chain.generate("p", Verdict)
    assert len(a_client.calls) == 3


def test_chain_raises_when_every_judge_is_exhausted() -> None:
    a, _, _ = judge(*[error(429)] * 3)
    b, _, _ = judge(*[error(429)] * 3, model=CLOUD_2)
    chain = JudgeChain([a, b])
    with pytest.raises(QuotaExhausted, match="every judge"):
        chain.generate("p", Verdict)
    assert chain.last_used == ""
    with pytest.raises(QuotaExhausted):  # and still, without calling anyone
        chain.generate("p", Verdict)


@pytest.mark.parametrize("failure", [["x", "x", "x"], [error(400)], [error(503)] * 3])
def test_chain_does_not_fall_back_on_anything_but_quota(failure: list[Any]) -> None:
    a, _, _ = judge(*failure)
    b, b_client, _ = judge(GOOD, model=CLOUD_2)
    with pytest.raises((BadJudgeOutput, ollama.ResponseError)):
        JudgeChain([a, b]).generate("p", Verdict)
    assert b_client.calls == []


def test_chain_works_through_deepevals_async_entry_point() -> None:
    a, _, _ = judge(GOOD)
    chain = JudgeChain([a])
    assert asyncio.run(chain.a_generate_with_schema("p", schema=Verdict)).score == 0.5


def test_empty_chain_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one"):
        JudgeChain([])


# ------------------------------------------------------------------ factory


def names(chain: JudgeChain) -> list[str]:
    return [j.name for j in chain.judges]


GEMMA = "gemma4-26b-iq4:latest"
# An account with money on it, and the judges an .env from before D-038 still names.
PAID = Settings(
    eval_budget_usd=1, judge_model=CLOUD, judge_fallbacks=(CLOUD_2, LOCAL_MODEL), agent_model="a"
)
OLD_ENV = PAID.model_copy(update={"eval_budget_usd": 0.0})


@pytest.mark.parametrize("judge", [None, "local"])
def test_the_default_judge_is_local_gemma(judge: str | None) -> None:
    chain = make_judge(Settings(), judge)
    assert names(chain) == [GEMMA]
    assert [i.role for i in judge_infos(chain)] == ["local"]


def test_the_default_judge_is_not_the_agents_model() -> None:
    assert Settings().judge_model != Settings().agent_model


def test_local_means_gemma_whatever_an_old_env_says() -> None:
    assert names(make_judge(OLD_ENV, "local")) == [GEMMA]


@pytest.mark.parametrize("budget", [0.0, -1.0, float("nan")])
@pytest.mark.parametrize("judge", [None, CLOUD, "new-model:CLOUD"])
def test_cloud_judges_are_refused_without_a_budget(budget: float, judge: str | None) -> None:
    with pytest.raises(CloudNotAllowed, match="EVAL_BUDGET_USD is 0"):
        make_judge(OLD_ENV.model_copy(update={"eval_budget_usd": budget}), judge)


def test_one_cloud_judge_anywhere_in_a_chain_is_refused() -> None:
    with pytest.raises(CloudNotAllowed, match=CLOUD_2):
        chain_of(Settings(), [LOCAL_MODEL, CLOUD_2])
    with pytest.raises(CloudNotAllowed):
        make_judge(Settings(judge_fallbacks=(CLOUD_2,)))
    with pytest.raises(CloudNotAllowed):
        make_judge(Settings(local_judge_model=CLOUD), "local")


def test_a_paid_cloud_chain_never_ends_on_the_local_model() -> None:
    chain = make_judge(PAID)
    assert names(chain) == [CLOUD, CLOUD_2]
    assert [i.role for i in judge_infos(chain)] == ["default", "fallback"]
    assert [i.model for i in judge_infos(chain)] == names(chain)


def test_a_chain_that_starts_local_keeps_all_its_judges() -> None:
    chain = make_judge(Settings(judge_model="my-local:latest", judge_fallbacks=(LOCAL_MODEL,)))
    assert names(chain) == ["my-local:latest", LOCAL_MODEL]


def test_chain_of_is_exactly_the_given_models() -> None:
    assert names(chain_of(PAID, [CLOUD_2, LOCAL_MODEL])) == [CLOUD_2, LOCAL_MODEL]


def test_a_named_judge_stands_alone() -> None:
    chain = make_judge(PAID, CLOUD_2)
    assert names(chain) == [CLOUD_2]
    assert [i.role for i in judge_infos(chain)] == ["default"]


def test_a_repeated_fallback_is_listed_once() -> None:
    settings = PAID.model_copy(update={"judge_fallbacks": (CLOUD, CLOUD_2)})
    assert names(make_judge(settings)) == [CLOUD, CLOUD_2]


class FakeOllama:
    """Says a model is loaded for the first `busy` looks."""

    def __init__(self, loaded: str, busy: int = 0) -> None:
        self.loaded, self.busy, self.asked = loaded, busy, []

    def generate(self, **kwargs: Any) -> None:
        self.asked.append(kwargs)

    def ps(self) -> Any:
        self.busy -= 1
        there = [SimpleNamespace(model=self.loaded)] if self.busy >= 0 else []
        return SimpleNamespace(models=[SimpleNamespace(model="other:latest"), *there])


@pytest.mark.parametrize("name", ["m:latest", "m"])
def test_unload_waits_until_the_model_is_gone(name: str) -> None:
    client, waits = FakeOllama("m:latest", busy=2), []
    unload(Settings(), name, client=client, sleep=waits.append)
    assert client.asked == [{"model": name, "keep_alive": 0}]  # no prompt, so nothing is generated
    assert waits == [1.0, 1.0]


def test_unload_gives_up_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    waits: list[float] = []
    unload(Settings(), "m", client=FakeOllama("m:latest", busy=999), sleep=waits.append)
    assert len(waits) == 30
    assert "still loaded" in caplog.text


def test_unload_never_raises(caplog: pytest.LogCaptureFixture) -> None:
    unload(Settings(), "m", client=object())
    assert "couldn't unload m (AttributeError)" in caplog.text


def test_settings_reach_the_judges() -> None:
    settings = Settings(ollama_base_url="http://elsewhere:1", agent_num_ctx=8192)
    for j in make_judge(settings).judges:
        assert (j.base_url, j.num_ctx) == ("http://elsewhere:1", 8192)


@pytest.mark.parametrize(
    ("model", "cloud"),
    [(CLOUD, True), ("glm:cloud", True), (LOCAL_MODEL, False), ("cloudy:latest", False)],
)
def test_is_cloud(model: str, cloud: bool) -> None:
    assert is_cloud(model) is cloud
