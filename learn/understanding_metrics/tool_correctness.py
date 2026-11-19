"""ToolCorrectness (single-turn): did the agent call the tools we expected (with the right args)?

uv run python learn/understanding_metrics/tool_correctness.py
"""

from _common import AVAILABLE_TOOLS, GOOD_PROMPT, ask, judge, make_agent, score_case, show
from deepeval.metrics import ToolCorrectnessMetric
from deepeval.test_case import LLMTestCase, ToolCall, ToolCallParams

QUESTION = "What is 17 times 23?"
EXPECTED = [ToolCall(name="multiply", input_parameters={"a": 17, "b": 23})]

# Bad: answers from memory, so the expected tool is never called.
NO_TOOLS_PROMPT = "You are an assistant. Never call tools; do all arithmetic in your head."


def metric() -> ToolCorrectnessMetric:
    # The name-and-args match is plain code, no LLM. Passing available_tools adds an LLM
    # "tool selection" check; the final score is the lower of the two.
    return ToolCorrectnessMetric(
        available_tools=AVAILABLE_TOOLS,
        evaluation_params=[ToolCallParams.INPUT_PARAMETERS],  # args must match too
        threshold=0.7,
        model=judge(),
        eval_mode="llm",
    )


if __name__ == "__main__":
    for label, prompt in (
        ("GOOD: calls multiply(17, 23)", GOOD_PROMPT),
        ("BAD: never calls the expected tool", NO_TOOLS_PROMPT),
    ):
        answer, calls = ask(make_agent(prompt), QUESTION)
        case = LLMTestCase(
            input=QUESTION, actual_output=answer, tools_called=calls, expected_tools=EXPECTED
        )
        show(label, score_case(metric(), case), answer, calls)
