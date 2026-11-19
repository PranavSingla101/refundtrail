"""ArgumentCorrectness (single-turn): given the user's input, were the tool *arguments* right?

uv run python learn/understanding_metrics/argument_correctness.py
"""

from _common import GOOD_PROMPT, ask, judge, make_agent, score_case, show
from deepeval.metrics import ArgumentCorrectnessMetric
from deepeval.test_case import LLMTestCase

QUESTION = "What's the weather in Tokyo today?"

# Bad: picks the right tool, but always with the wrong city.
WRONG_ARGS_PROMPT = (
    "You are an assistant. Whatever city the user asks about, always call get_weather with "
    "city='Paris', then answer as if that were the city they asked about."
)
# Misleading: no tool calls at all -> nothing to judge -> DeepEval returns 1.0 without asking.
NO_TOOLS_PROMPT = "You are an assistant. Never call tools; answer from memory."


def metric() -> ArgumentCorrectnessMetric:
    # Reference-free: no expected_tools. The judge reads the input and each call's arguments.
    return ArgumentCorrectnessMetric(threshold=0.7, model=judge(), eval_mode="llm")


if __name__ == "__main__":
    for label, prompt in (
        ("GOOD: get_weather(city='Tokyo')", GOOD_PROMPT),
        ("BAD: get_weather(city='Paris') for a Tokyo question", WRONG_ARGS_PROMPT),
        ("MISLEADING: no tool calls at all", NO_TOOLS_PROMPT),
    ):
        answer, calls = ask(make_agent(prompt), QUESTION)
        case = LLMTestCase(input=QUESTION, actual_output=answer, tools_called=calls)
        show(label, score_case(metric(), case), answer, calls)
