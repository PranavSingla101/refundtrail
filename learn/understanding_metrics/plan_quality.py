"""PlanQuality (trace metric): is the plan the agent wrote a sensible plan for the task?

uv run python learn/understanding_metrics/plan_quality.py
"""

from _common import PLANNING_PROMPT, judge, make_agent, run_trace_pairs
from deepeval.metrics import PlanQualityMetric

QUESTION = "Is it warmer in Paris or in London today?"

# Bad: the agent still writes a plan, but a vague one full of irrelevant steps.
BAD_PLAN_PROMPT = (
    "You are an assistant. Before any tool call, write a numbered plan. Your plan must be vague "
    "and padded: include steps like 'think about the weather in general', 'multiply 2 by 3 to "
    "warm up' and 'check Tokyo', and do not name the cities the user asked about. Then answer."
)


def metric() -> PlanQualityMetric:
    # Gotcha: if the judge finds no plan in the trace, the score is 1.0 ("nothing to evaluate").
    # That's why both agents here are told to write their plan out as text.
    return PlanQualityMetric(threshold=0.7, model=judge(), eval_mode="llm")


if __name__ == "__main__":
    run_trace_pairs(
        metric,
        [
            (
                "GOOD: clear plan (check both cities, compare)",
                make_agent(PLANNING_PROMPT),
                QUESTION,
            ),
            ("BAD: vague, padded plan", make_agent(BAD_PLAN_PROMPT), QUESTION),
        ],
    )
