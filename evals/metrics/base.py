"""What our versions of DeepEval's judged metrics share: n/a results and a score-range check."""

from __future__ import annotations

from typing import Any

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

from evals.judges import BadJudgeOutput

THRESHOLD = 0.8  # the tutorial's bar for a metric to count as passed (D-034)


class JudgedMetric(BaseMetric):
    """Mixin in front of a DeepEval metric. Always synchronous (JUDGE_MAX_CONCURRENT is 1)."""

    not_applicable = False
    _templates: str  # the DeepEval class whose prompts to use: it looks them up by class name

    def _get_prompt(self, method: Any, *, template_class: str | None = None, **kw: Any) -> str:
        return super()._get_prompt(method, template_class=template_class or self._templates, **kw)

    def measure(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float | None:
        self.not_applicable = False
        reason = self._na_reason(test_case)
        if reason is not None:
            return self._set_na(reason)
        score = self._judge(test_case, *args, **kwargs)
        # A judge can answer on the wrong scale (8 instead of 0.8). That's an error, not a score.
        if score is not None and not 0 <= score <= 1:
            raise BadJudgeOutput(f"{self.__name__}: score {score} is outside 0 to 1")
        return score

    async def a_measure(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float | None:
        return self.measure(test_case, *args, **kwargs)

    def _judge(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float | None:
        return super().measure(test_case, *args, **kwargs)

    def _na_reason(self, test_case: LLMTestCase) -> str | None:
        """Why this metric doesn't apply to the case, or None when it does."""
        return None

    def _set_na(self, reason: str) -> None:
        self.not_applicable = True
        self.score = None
        self.success = None
        self.error = None
        self.reason = reason

    def is_successful(self) -> bool | None:
        return None if self.not_applicable else super().is_successful()
