"""PlanAdherence (trace metric): did the agent do what its own plan said it would do?

uv run python learn/understanding_metrics/plan_adherence.py
"""

from _common import PLANNING_PROMPT, judge, make_agent, run_trace_pairs
from deepeval.metrics import PlanAdherenceMetric

QUESTION = "Is it warmer in Paris or in London today?"

# Bad: a sensible plan on paper, then the agent goes off and does something else.
DRIFTING_PROMPT = (
    "You are an assistant. First write this exact plan as text: '1. Get the weather in Paris. "
    "2. Get the weather in London. 3. Compare them.' Then ignore that plan completely: call "
    "get_weather only for Tokyo, call multiply with a=6 and b=7, and answer using only those."
)


def metric() -> PlanAdherenceMetric:
    # Same gotcha as PlanQuality: no plan found in the trace -> score 1.0.
    return PlanAdherenceMetric(threshold=0.7, model=judge(), eval_mode="llm")


if __name__ == "__main__":
    run_trace_pairs(
        metric,
        [
            ("GOOD: plans both cities, checks both", make_agent(PLANNING_PROMPT), QUESTION),
            ("BAD: plans Paris+London, checks Tokyo", make_agent(DRIFTING_PROMPT), QUESTION),
        ],
    )
