"""T-003 throwaway: prove create_agent + ChatOllama + response_format -> DeepEval trace -> Ollama judge.

uv run python spikes/chain_spike.py [--judges gpt-oss:120b-cloud,gpt-oss:20b-cloud,...] [--think low]
"""

import argparse
import subprocess
import time
from uuid import uuid4

from deepeval import evaluate
from deepeval.dataset import EvaluationDataset, Golden
from deepeval.evaluate import AsyncConfig, CacheConfig, DisplayConfig
from deepeval.integrations.langchain import CallbackHandler
from deepeval.metrics import GEval, TaskCompletionMetric
from deepeval.models import OllamaModel
from deepeval.test_case import LLMTestCase, SingleTurnParams, ToolCall
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field, ValidationError

AGENT_MODEL = "qwen3.6-35b-iq3:latest"
DATA = {
    "user123": {
        "book": {"price": 23, "date": "2026-10-05"},
        "pen": {"price": 7, "date": "2026-10-03"},
    }
}
QUESTION = "I am user123. What did I buy, and when? I don't want a refund."


class Answer(BaseModel):
    answer: str = Field(description="the answer to the user's question")
    conversation: bool = Field(description="True if the conversation should continue", default=True)


@tool
def get_user_purchase_history(user: str) -> dict:
    """Return the purchase history of a username, or a status message if the user doesn't exist."""
    return DATA.get(user, {"status": "there was no username found"})


class ThinkOllamaModel(OllamaModel):
    """DeepEval's OllamaModel never sends Ollama's top-level `think` and parses JSON strictly.

    gpt-oss:20b-cloud ignores `format` (wraps JSON in ``` fences, sometimes changes the shape), so
    strip fences, validate, and retry on a bad shape. The real version belongs in T-030.
    """

    def __init__(self, model: str, think: bool | str | None, retries: int = 3, **kw):
        self.think, self.retries, self.bad_json = think, retries, 0
        # Same num_ctx as the agent: a different context size makes Ollama reload local Qwen.
        super().__init__(model=model, temperature=0, generation_kwargs={"num_ctx": 16384}, **kw)

    def _kwargs(self, prompt, schema):
        return dict(
            model=self.name,
            messages=self._prompt_messages(prompt),
            format=schema.model_json_schema() if schema else None,
            think=self.think,
            options={"temperature": self.temperature, **self.generation_kwargs},
        )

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
            r = self.load_model().chat(**self._kwargs(prompt, schema))
            try:
                return self._parse(r.message.content, schema), 0
            except ValidationError:
                self.bad_json += 1
                if attempt == self.retries - 1:
                    raise

    async def a_generate(self, prompt, schema=None, audio=None):
        for attempt in range(self.retries):
            r = await self.load_model(async_mode=True).chat(**self._kwargs(prompt, schema))
            try:
                return self._parse(r.message.content, schema), 0
            except ValidationError:
                self.bad_json += 1
                if attempt == self.retries - 1:
                    raise


def build_agent():
    llm = ChatOllama(model=AGENT_MODEL, reasoning=False, temperature=0, num_ctx=16384, seed=7)
    return create_agent(
        model=llm,
        tools=[get_user_purchase_history],
        system_prompt="You are a refund support agent. Look up the user's purchases with the tool.",
        response_format=Answer,
        checkpointer=InMemorySaver(),
    )


def run_judge(agent, judge_name: str, think) -> None:
    judge = ThinkOllamaModel(judge_name, think)
    quiet = dict(
        display_config=DisplayConfig(
            print_results=False, inspect_after_run=False, show_indicator=False
        ),
        cache_config=CacheConfig(use_cache=False, write_cache=False),
        async_config=AsyncConfig(max_concurrent=1),
    )
    task = TaskCompletionMetric(threshold=0.8, model=judge, eval_mode="llm", include_reason=True)
    dataset = EvaluationDataset(goldens=[Golden(input=QUESTION)])
    it, response, t0 = dataset.evals_iterator(metrics=[task], **quiet), None, time.perf_counter()
    while True:  # evals_iterator *returns* its EvaluationResult via StopIteration
        try:
            golden = next(it)
        except StopIteration as stop:
            trace_result = stop.value
            break
        t_agent = time.perf_counter()
        response = agent.invoke(
            {"messages": [{"role": "user", "content": golden.input}]},
            config={"configurable": {"thread_id": str(uuid4())}, "callbacks": [CallbackHandler()]},
        )
        print(f"  agent: {time.perf_counter() - t_agent:.1f}s")
    t_trace = time.perf_counter() - t0

    calls = [
        ToolCall(name=c["name"], input_parameters=c["args"])
        for m in response["messages"]
        for c in (getattr(m, "tool_calls", None) or [])
    ]
    answer = response["structured_response"]
    print(f"  tools: {[(c.name, c.input_parameters) for c in calls]}")
    print(f"  structured_response: {answer!r}")

    geval = GEval(
        name="Answer Correctness",
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
        ],
        evaluation_steps=["Check the actual and expected output reach the same conclusion."],
        threshold=0.8,
        model=judge,
    )
    case = LLMTestCase(
        input=QUESTION,
        actual_output=answer.answer,
        expected_output="Lists a book ($23, 2026-10-05) and a pen ($7, 2026-10-03); no refund issued.",
        tools_called=calls,
    )
    t1 = time.perf_counter()
    single_result = evaluate(test_cases=[case], metrics=[geval], **quiet)
    t_single = time.perf_counter() - t1

    for label, res, secs in (("trace", trace_result, t_trace), ("single", single_result, t_single)):
        for tr in res.test_results:
            for md in tr.metrics_data or []:
                print(
                    f"  [{label} {secs:.1f}s] {md.name}: score={md.score} success={md.success} "
                    f"error={md.error!r}\n      reason={md.reason!r}"
                )
    print(f"  judge JSON retries (bad/invalid replies): {judge.bad_json}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--judges", default="gpt-oss:120b-cloud,gpt-oss:20b-cloud," + AGENT_MODEL)
    p.add_argument(
        "--think", default="auto", help="auto | low | medium | high | true | false | none"
    )
    args = p.parse_args()
    agent = build_agent()
    for name in args.judges.split(","):
        think = {"true": True, "false": False, "none": None}.get(args.think, args.think)
        if args.think == "auto":  # gpt-oss can't turn thinking off, only down; Qwen can
            think = "low" if name.startswith("gpt-oss") else False
        print(f"\n=== judge {name} (think={think!r})")
        try:
            run_judge(agent, name, think)
        except Exception as e:  # spike: record the failure and keep going
            print(f"  FAILED: {type(e).__name__}: {e}")
        print("  ollama ps:", subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout)


if __name__ == "__main__":
    main()
