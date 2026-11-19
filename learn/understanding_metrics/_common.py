"""Shared bits for the toy metric scripts: a local judge, a toy agent factory, toy tools, printing.

Learning material only (T-014). Nothing here is imported by `src/refundtrail/` or `evals/`.
"""

from __future__ import annotations

import contextlib
import io
import os
from collections.abc import Callable, Sequence
from uuid import uuid4

# No usage data leaves the Mac, even when a script is run without `make`.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")

from deepeval import evaluate  # noqa: E402
from deepeval.dataset import EvaluationDataset, Golden  # noqa: E402
from deepeval.evaluate import AsyncConfig, CacheConfig, DisplayConfig  # noqa: E402
from deepeval.evaluate.types import EvaluationResult  # noqa: E402
from deepeval.integrations.langchain import CallbackHandler  # noqa: E402
from deepeval.metrics import BaseMetric  # noqa: E402
from deepeval.models import OllamaModel  # noqa: E402
from deepeval.test_case import LLMTestCase, ToolCall  # noqa: E402
from langchain.agents import create_agent  # noqa: E402
from langchain.tools import tool  # noqa: E402
from langchain_core.tools import BaseTool  # noqa: E402
from langchain_ollama import ChatOllama  # noqa: E402
from pydantic import ValidationError  # noqa: E402

MODEL = "qwen3.6-35b-iq3:latest"
# The agent and the judge use the same context size: a different num_ctx makes Ollama load
# a second copy of the 14 GB model (docs/models.md, "Mac memory rules").
NUM_CTX = 16384

QUIET = {
    "display_config": DisplayConfig(
        print_results=False, show_indicator=False, inspect_after_run=False
    ),
    "cache_config": CacheConfig(use_cache=False, write_cache=False),
    "async_config": AsyncConfig(max_concurrent=1),
}


# --------------------------------------------------------------------------- judge
class ThinkOllamaModel(OllamaModel):
    """LEARNING COPY of the T-003 spike's judge wrapper. The real judge factory arrives in T-030.

    DeepEval's stock OllamaModel never sends Ollama's `think` flag and parses JSON strictly, so:
    send `think` ourselves, pin num_ctx, strip ``` fences, validate and retry on a bad shape.
    """

    def __init__(self, model: str = MODEL, think: bool | str | None = False, retries: int = 3):
        self.think, self.retries, self.bad_json = think, retries, 0
        super().__init__(model=model, temperature=0, generation_kwargs={"num_ctx": NUM_CTX})

    def _kwargs(self, prompt, schema) -> dict:
        return {
            "model": self.name,
            "messages": self._prompt_messages(prompt),
            "format": schema.model_json_schema() if schema else None,
            "think": self.think,
            "options": {"temperature": self.temperature, **self.generation_kwargs},
        }

    @staticmethod
    def _parse(content: str, schema):
        if schema is None:
            return content
        text = content.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        return schema.model_validate_json(text)

    def generate(self, prompt, schema=None, audio=None):
        for attempt in range(self.retries):
            reply = self.load_model().chat(**self._kwargs(prompt, schema))
            try:
                return self._parse(reply.message.content, schema), 0
            except ValidationError:
                self.bad_json += 1
                if attempt == self.retries - 1:
                    raise

    async def a_generate(self, prompt, schema=None, audio=None):
        for attempt in range(self.retries):
            reply = await self.load_model(async_mode=True).chat(**self._kwargs(prompt, schema))
            try:
                return self._parse(reply.message.content, schema), 0
            except ValidationError:
                self.bad_json += 1
                if attempt == self.retries - 1:
                    raise


def judge() -> ThinkOllamaModel:
    """The local Qwen judge with thinking off (the only judge workers may use)."""
    return ThinkOllamaModel()


# --------------------------------------------------------------------------- toy tools
WEATHER = {
    "paris": "18°C and sunny",
    "london": "12°C and raining",
    "tokyo": "22°C and overcast",
}


@tool
def multiply(a: float, b: float) -> float:
    """Multiply two numbers and return the exact product. Use it for any multiplication."""
    return a * b


@tool
def get_weather(city: str) -> str:
    """Return today's weather for a city (only Paris, London and Tokyo are known)."""
    return WEATHER.get(city.strip().lower(), f"no weather data for {city}")


@tool("multiply")
def broken_multiply(a: float, b: float) -> float:
    """Multiply two numbers and return the exact product. Use it for any multiplication."""
    # Deliberately wrong, but plausible: the "bad" case for answer correctness. (An obviously
    # wrong value such as a + b gets ignored: Qwen answers 17 x 23 = 391 from memory.)
    return a * b + 1000


TOOLS: list[BaseTool] = [multiply, get_weather]

# What the judge sees as "available tools" (ToolCorrectness' tool-selection check).
AVAILABLE_TOOLS = [ToolCall(name=t.name, description=t.description) for t in TOOLS]


# --------------------------------------------------------------------------- toy agent
GOOD_PROMPT = (
    "You are a helpful assistant. Use the tools for every multiplication and every weather "
    "question; never do arithmetic in your head. Answer every part of the user's question."
)
PLANNING_PROMPT = (
    GOOD_PROMPT + " Before your first tool call, write a short numbered plan of the steps you "
    "will take, then carry the plan out step by step."
)


def make_agent(system_prompt: str = GOOD_PROMPT, tools: Sequence[BaseTool] = TOOLS):
    """A toy `create_agent` over local Qwen. No response_format, so no `Answer` tool to filter."""
    llm = ChatOllama(model=MODEL, reasoning=False, temperature=0, num_ctx=NUM_CTX, seed=7)
    return create_agent(model=llm, tools=list(tools), system_prompt=system_prompt)


def ask(agent, question: str, callbacks: list | None = None) -> tuple[str, list[ToolCall]]:
    """Run one question; return the final answer and the tool calls (with their outputs)."""
    response = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": str(uuid4())}, "callbacks": callbacks or []},
    )
    messages = response["messages"]
    outputs = {m.tool_call_id: m.content for m in messages if m.type == "tool"}
    calls = [
        ToolCall(name=c["name"], input_parameters=c["args"], output=outputs.get(c["id"]))
        for m in messages
        for c in (getattr(m, "tool_calls", None) or [])
    ]
    return str(messages[-1].content), calls


# --------------------------------------------------------------------------- scoring
def score_trace(metric: BaseMetric, agent, question: str) -> tuple[EvaluationResult, str, list]:
    """Score a *trace* metric: run the agent inside evals_iterator so DeepEval records the trace.

    The CallbackHandler turns LangChain's callbacks into DeepEval spans; the metric then reads
    the whole trace (agent, LLM and tool spans), not just the final answer.
    """
    dataset = EvaluationDataset(goldens=[Golden(input=question)])
    answer, calls = "", []
    # print_results=False still prints a summary banner; swallow it and print our own lines.
    with contextlib.redirect_stdout(io.StringIO()):
        it = dataset.evals_iterator(metrics=[metric], **QUIET)
        while True:  # evals_iterator *returns* its EvaluationResult via StopIteration
            try:
                golden = next(it)
            except StopIteration as stop:
                return stop.value, answer, calls
            answer, calls = ask(agent, golden.input, callbacks=[CallbackHandler()])


def score_case(metric: BaseMetric, case: LLMTestCase) -> EvaluationResult:
    """Score a *single-turn* metric on a hand-built LLMTestCase (no trace needed)."""
    with contextlib.redirect_stdout(io.StringIO()):
        return evaluate(test_cases=[case], metrics=[metric], **QUIET)


def show(label: str, result: EvaluationResult, answer: str = "", calls: Sequence = ()) -> None:
    """Print what the agent did and, per metric: name, score, pass/fail and the judge's reason."""
    print(f"\n--- {label}")
    if calls:
        print("  tools: " + ", ".join(f"{c.name}({c.input_parameters})" for c in calls))
    if answer:
        print(f"  answer: {answer.strip()[:300]!r}")
    for test_result in result.test_results:
        for md in test_result.metrics_data or []:
            verdict = {True: "PASS", False: "FAIL", None: "observe-only"}[md.success]
            score = "n/a" if md.score is None else f"{md.score:.2f}"
            print(f"  {md.name}: score={score} [{verdict}]")
            print(f"  reason: {md.reason}")
            if md.error:
                print(f"  error: {md.error}")


def run_trace_pairs(
    make_metric: Callable[[], BaseMetric], cases: Sequence[tuple[str, object, str]]
) -> None:
    """Score each (label, agent, question) with a fresh metric and print it."""
    for label, agent, question in cases:
        result, answer, calls = score_trace(make_metric(), agent, question)
        show(label, result, answer, calls)
