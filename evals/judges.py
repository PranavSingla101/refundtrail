"""Judge factory: the LLMs that score the judged metrics, with a fallback chain for quota stops.

`JudgeModel` is one Ollama model (cloud or local). It sends what DeepEval's own `OllamaModel`
doesn't (`think`, a pinned `num_ctx`), repairs fenced JSON, retries on a bad shape, and backs off
on rate limits. `JudgeChain` tries several in order. It moves on only when a judge is out of
quota, never because of bad JSON: a different judge would hide a judge problem.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from typing import Any

import ollama
from deepeval.models import DeepEvalBaseLLM
from pydantic import BaseModel, ValidationError

from refundtrail.config import Settings
from refundtrail.contracts import JudgeInfo

logger = logging.getLogger(__name__)

LOCAL = "local"
BACKOFF_S: tuple[float, ...] = (5.0, 20.0, 60.0)  # waits between tries of one rate-limited call
JSON_TRIES = 3
TIMEOUT_S = 300.0
UNLOAD_TRIES = 30  # seconds

_QUOTA_STATUS = frozenset({402, 429})
_TRANSIENT_STATUS = frozenset({500, 502, 503, 504})


class QuotaExhausted(Exception):
    """A judge (or, from a chain, every judge in it) is rate limited or out of quota."""


class BadJudgeOutput(ValueError):
    """A judge kept replying with JSON that doesn't fit the metric's schema."""


class CloudNotAllowed(ValueError):
    """A cloud model was asked for while the budget is $0: cloud calls cost money."""


def is_cloud(model: str) -> bool:
    """Ollama Cloud models are tagged `:cloud` or `-cloud`; everything else runs on this Mac."""
    return model.lower().endswith(("-cloud", ":cloud"))


def require_budget(settings: Settings, models: Sequence[str]) -> None:
    """Refuse cloud models while the budget is $0 (D-038)."""
    cloud = [m for m in models if is_cloud(m)]
    if cloud and not settings.eval_budget_usd > 0:  # written so that NaN is refused too
        raise CloudNotAllowed(
            f"{', '.join(cloud)} would cost money and EVAL_BUDGET_USD is 0. Use JUDGE=local; if "
            "you didn't ask for a cloud model, remove JUDGE_MODEL and JUDGE_FALLBACKS from .env"
        )


def think_for(model: str) -> str | bool:
    """gpt-oss can't switch thinking off, only down; Qwen can."""
    return "low" if model.startswith("gpt-oss") else False


def _json_text(content: str) -> str:
    """The JSON object inside a reply: without ``` fences or prose around it."""
    start, end = content.find("{"), content.rfind("}")
    return content[start : end + 1] if 0 <= start < end else content.strip()


class _Judge(DeepEvalBaseLLM):
    """What DeepEval's metrics need from us, on top of a synchronous `generate`.

    Our runs are sequential (JUDGE_MAX_CONCURRENT=1), so the async methods just call it.
    """

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        raise NotImplementedError

    async def a_generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        return self.generate(prompt, schema)

    # DeepEval's versions swallow a TypeError and silently call again without the schema.
    def generate_with_schema(
        self, prompt: str, schema: type[BaseModel] | None = None, **_: Any
    ) -> Any:
        return self.generate(prompt, schema)

    async def a_generate_with_schema(
        self, prompt: str, schema: type[BaseModel] | None = None, **_: Any
    ) -> Any:
        return self.generate(prompt, schema)

    def get_model_name(self) -> str:
        return self.name


class JudgeModel(_Judge):
    """One Ollama judge: temperature 0, pinned context, schema output, 429 backoff."""

    def __init__(
        self,
        model: str,
        *,
        base_url: str,
        num_ctx: int,
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        backoff: Sequence[float] = BACKOFF_S,
    ) -> None:
        self.base_url = base_url
        self.num_ctx = num_ctx
        self.tokens = 0  # cloud tokens only: local ones are free
        self.bad_json = 0
        self._client = client
        self._sleep = sleep
        self._backoff = tuple(backoff)
        super().__init__(model)
        self.name = model  # exactly as Ollama knows it

    def load_model(self) -> Any:
        if self._client is None:
            self._client = ollama.Client(host=self.base_url, timeout=TIMEOUT_S)
        return self._client

    def _chat(self, messages: list[dict[str, str]], schema: type[BaseModel] | None) -> str:
        """One reply, waiting out rate limits and server hiccups."""
        for wait in (*self._backoff, None):
            try:
                reply = self.load_model().chat(
                    model=self.name,
                    messages=messages,
                    format=schema.model_json_schema() if schema else None,
                    think=think_for(self.name),
                    # The agent's context size: another one makes Ollama reload local Qwen.
                    options={"temperature": 0, "num_ctx": self.num_ctx},
                )
            except ollama.ResponseError as e:
                quota = e.status_code in _QUOTA_STATUS
                if not quota and e.status_code not in _TRANSIENT_STATUS:
                    raise
                if wait is None:
                    if quota:
                        raise QuotaExhausted(f"{self.name}: {e}") from e
                    raise
                logger.warning("judge %s: %s; waiting %.0fs", self.name, e, wait)
                self._sleep(wait)
                continue
            if is_cloud(self.name):
                self.tokens += (reply.prompt_eval_count or 0) + (reply.eval_count or 0)
            return reply.message.content or ""
        raise AssertionError("unreachable: the last try returns or raises")

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        messages = [{"role": "user", "content": prompt}]
        if schema is None:
            return self._chat(messages, None)
        for left in range(JSON_TRIES - 1, -1, -1):
            content = self._chat(messages, schema)
            try:
                return schema.model_validate_json(_json_text(content))
            except ValidationError as e:
                self.bad_json += 1
                if not left:
                    raise BadJudgeOutput(
                        f"{self.name}: no valid {schema.__name__} in {JSON_TRIES} tries: {e}"
                    ) from e
                # At temperature 0 the same prompt tends to fail the same way, so say what's wrong.
                messages = [
                    *messages[:1],
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": (
                            f"That reply doesn't fit the required JSON schema: {e}\n"
                            "Reply again with only the corrected JSON object."
                        ),
                    },
                ]
        raise AssertionError("unreachable: the last try returns or raises")


class JudgeChain(_Judge):
    """Judges tried in order. A judge that runs out of quota is skipped from then on."""

    def __init__(self, judges: Sequence[JudgeModel]) -> None:
        if not judges:
            raise ValueError("a judge chain needs at least one judge")
        self.judges = tuple(judges)
        self.last_used = ""  # the judge that produced the last answer
        self.used: list[str] = []  # every judge since clear_used(), in order of first use
        self._exhausted: set[str] = set()
        super().__init__(self.judges[0].name)

    @property
    def tokens(self) -> int:
        """Cloud tokens used so far, over every judge."""
        return sum(j.tokens for j in self.judges)

    @property
    def bad_json(self) -> int:
        return sum(j.bad_json for j in self.judges)

    def clear_used(self) -> None:
        """Call before a metric: one score can take several calls, so possibly two judges."""
        self.used.clear()

    def load_model(self) -> Any:
        return None  # each JudgeModel has its own client

    def get_model_name(self) -> str:
        return self.judges[0].name

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        for judge in self.judges:
            if judge.name in self._exhausted:
                continue
            try:
                result = judge.generate(prompt, schema)
            except QuotaExhausted as e:
                logger.warning("judge out of quota, skipping it from now on: %s", e)
                self._exhausted.add(judge.name)
                continue
            self.last_used = judge.name
            if judge.name not in self.used:
                self.used.append(judge.name)
            return result
        raise QuotaExhausted(
            "every judge is out of quota: " + ", ".join(j.name for j in self.judges)
        )


def make_judge(settings: Settings, judge: str | None = None) -> JudgeChain:
    """The judge for a run.

    None gives the default plus its fallbacks; "local" only the local model (what workers use);
    any other name only that model. A chain that starts in the cloud has no local model in it: out
    of quota it stops, to be resumed, rather than finish the run on a weaker judge.
    """
    if judge is None:
        names = tuple(dict.fromkeys((settings.judge_model, *settings.judge_fallbacks)))
        if is_cloud(settings.judge_model):
            names = tuple(n for n in names if is_cloud(n))
    else:
        names = (settings.local_judge_model if judge == LOCAL else judge,)
    return chain_of(settings, names)


def chain_of(settings: Settings, names: Sequence[str]) -> JudgeChain:
    """A chain of exactly these models (a resumed run uses the judges it started with).

    Every chain is built here, so this is where unpaid cloud judges are refused.
    """
    require_budget(settings, names)
    return JudgeChain(
        [
            JudgeModel(n, base_url=settings.ollama_base_url, num_ctx=settings.agent_num_ctx)
            for n in names
        ]
    )


def _tagged(model: str) -> str:
    """Ollama's own name for a model: an untagged one is `:latest`."""
    return model if ":" in model else f"{model}:latest"


def unload(
    settings: Settings,
    model: str,
    *,
    client: Any = None,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Free a local model's memory, and wait until it's gone.

    The agent and the judge are 14 GB each and the Mac has 32. Never raises: if it fails, Ollama
    makes room by itself when the next model loads, only less predictably.
    """
    try:
        client = client or ollama.Client(host=settings.ollama_base_url, timeout=TIMEOUT_S)
        client.generate(model=model, keep_alive=0)  # no prompt: just unload
        for _ in range(UNLOAD_TRIES):
            if _tagged(model) not in {m.model for m in client.ps().models}:
                return
            sleep(1.0)
        logger.warning("%s is still loaded after %d s", model, UNLOAD_TRIES)
    except Exception as e:
        logger.warning("couldn't unload %s (%s)", model, type(e).__name__)


def judge_infos(chain: JudgeChain) -> tuple[JudgeInfo, ...]:
    """The chain's judges and their roles, for `RunMeta.judges`."""
    return tuple(
        JudgeInfo(
            model=j.name,
            role="local" if not is_cloud(j.name) else "default" if i == 0 else "fallback",
        )
        for i, j in enumerate(chain.judges)
    )
