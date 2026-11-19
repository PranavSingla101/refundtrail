"""Answer correctness (single-turn, G-Eval): does the final answer agree with the expected one?

uv run python learn/understanding_metrics/answer_correctness.py
"""

from _common import (
    GOOD_PROMPT,
    ask,
    broken_multiply,
    get_weather,
    judge,
    make_agent,
    score_case,
    show,
)
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

QUESTION = "What is 487 times 263?"
EXPECTED = "487 times 263 is 128081."


def metric() -> GEval:
    # G-Eval is a custom metric built from plain-English criteria. It has no eval_mode argument.
    return GEval(
        name="Answer Correctness",
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
        ],
        evaluation_steps=[
            "Find the final number or fact in the actual output and in the expected output.",
            "Heavily penalize the actual output if its final answer differs from the expected one.",
            "Do not penalize extra wording, formatting or politeness if the answer is the same.",
        ],
        threshold=0.7,
        model=judge(),
    )


if __name__ == "__main__":
    for label, agent in (
        ("GOOD: real multiply tool -> 128081", make_agent(GOOD_PROMPT)),
        # Bad: same agent and prompt, but its "multiply" tool adds 1000 to every product.
        (
            "BAD: broken multiply tool -> wrong answer",
            make_agent(GOOD_PROMPT, [broken_multiply, get_weather]),
        ),
    ):
        answer, calls = ask(agent, QUESTION)
        case = LLMTestCase(input=QUESTION, actual_output=answer, expected_output=EXPECTED)
        show(label, score_case(metric(), case), answer, calls)
