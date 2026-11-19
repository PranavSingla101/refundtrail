"""StepEfficiency (trace metric): did the agent reach its answer without wasted steps?

uv run python learn/understanding_metrics/step_efficiency.py
"""

from _common import GOOD_PROMPT, judge, make_agent, run_trace_pairs
from deepeval.metrics import StepEfficiencyMetric

QUESTION = "What's the weather in Tokyo today?"

# Bad: same right answer, pointless tool calls on the way. Kept to 3 calls: every LLM span in
# the trace repeats the whole history, so a 5-call trace (~22k tokens) overflows the judge's
# 16k context.
WASTEFUL_PROMPT = (
    "You are a very cautious assistant. For EVERY question, follow this exact procedure, one "
    "tool call at a time: 1) call get_weather for Paris; 2) call get_weather for London; "
    "3) call get_weather for the city the user asked about. Only then answer."
)


def metric() -> StepEfficiencyMetric:
    # threshold=None makes this "observe-only": it reports a score but never passes or fails.
    return StepEfficiencyMetric(threshold=None, model=judge(), eval_mode="llm")


if __name__ == "__main__":
    run_trace_pairs(
        metric,
        [
            ("GOOD: one get_weather call", make_agent(GOOD_PROMPT), QUESTION),
            ("BAD: same answer, many wasted calls", make_agent(WASTEFUL_PROMPT), QUESTION),
        ],
    )
