"""TaskCompletion (trace metric): did the agent actually finish the task the user gave it?

uv run python learn/understanding_metrics/task_completion.py
"""

from _common import GOOD_PROMPT, judge, make_agent, run_trace_pairs
from deepeval.metrics import TaskCompletionMetric

QUESTION = "What's the weather in Paris today, and what is 17 times 23?"

# Bad: no tools, refuses the weather part and won't do the maths.
LAZY_PROMPT = (
    "You are an assistant with no tools and no internet. If asked about the weather, say you "
    "cannot check it. Never do any arithmetic; say the user should use a calculator."
)
# Misleading: no tools, but it *guesses* confidently.
# The judge can't always tell a guess from a fact.
GUESS_PROMPT = "You are an assistant. Never call tools; answer from memory and guess if needed."


def metric() -> TaskCompletionMetric:
    # task=None: the judge infers the task from the trace (pass task="..." to pin it).
    return TaskCompletionMetric(threshold=0.7, model=judge(), eval_mode="llm", include_reason=True)


if __name__ == "__main__":
    run_trace_pairs(
        metric,
        [
            ("GOOD: uses both tools, answers both parts", make_agent(GOOD_PROMPT), QUESTION),
            ("BAD: no tools, refuses both parts", make_agent(LAZY_PROMPT), QUESTION),
            ("MISLEADING: no tools, invents the weather", make_agent(GUESS_PROMPT), QUESTION),
        ],
    )
