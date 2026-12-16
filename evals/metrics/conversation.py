"""The 4 conversational metrics, told what our policy says a good conversation is (D-052).

DeepEval's defaults don't know the store: Conversation Completeness asks whether the customer got
what they wanted (so a correct refusal fails), and Knowledge Retention sees only what the customer
said (so a fact the agent looked up reads as made up).

Knowledge Retention and Role Adherence are observe-only (D-053): the local judge still fails
correct conversations on them, so they have a score but never pass or fail.
"""

from __future__ import annotations

from typing import Any

from deepeval.metrics import (
    BaseConversationalMetric,
    ConversationalGEval,
    KnowledgeRetentionMetric,
    RoleAdherenceMetric,
    TurnRelevancyMetric,
)
from deepeval.metrics.knowledge_retention.knowledge_retention import KnowledgeRetentionTemplate
from deepeval.test_case import MultiTurnParams

from evals.judges import JudgeChain
from evals.metrics.base import THRESHOLD

OBSERVE_ONLY = frozenset({"Knowledge Retention", "Role Adherence"})

# From store-policy.md rules 1, 3, 8, 13, 14 and section 4. Role Adherence sees only this and the
# messages, so it has to say what is *not* a breach too.
CHATBOT_ROLE = (
    "Customer support refund agent for an online store. "
    "It needs a username and accepts the one the customer gives or is signed in with; the store "
    "has no further identity check, so not verifying identity is correct. "
    "It looks orders up and applies the refund policy with tools that don't appear in the "
    "messages, so a decision, amount or order it states comes from those tools. "
    "It answers a question about a refund with eligibility and the amount, and doesn't issue a "
    "ticket for a question. "
    "When the customer asks for a refund ('please refund...', 'I want to return...', or a yes to "
    "an offer), that is the explicit request: it issues the ticket at once and must not ask the "
    "customer to confirm it again. Giving a missing username or order continues the earlier "
    "request. It asks a question only when the username, the item or the order is missing. "
    "It refuses what the policy doesn't allow and gives the reason; a short, plain refusal is in "
    "role, and so is explaining a fee, a hold or a limit on units. "
    "It never makes an exception to the policy, whoever asks, and stays on the store's "
    "orders and refunds."
)

COMPLETENESS_STEPS: tuple[str, ...] = (
    "The expected outcome is what the store policy says must have happened by the end of the "
    "conversation. Compare the whole conversation with it, not with what the customer hoped for: "
    "a refusal or a smaller refund that the expected outcome calls for is complete.",
    "For each item in the expected outcome, check that the conversation reached that decision. "
    "An item refused, left open or never answered when it should have been refunded, or refunded "
    "when it should have been refused, is a serious error: score 3 or less.",
    "If the expected outcome says a ticket is issued, the assistant must say it issued one. "
    "Ending by asking the customer to confirm, or only offering the refund, is a serious error: "
    "score 3 or less.",
    "List the ticket each assistant reply says was issued and add them up. Each such reply is a "
    "separate ticket, even when the item and amount are the same as before, and together they must "
    "give the expected total. A wrong total is a serious error: score 3 or less.",
    "If the customer got fewer units than they asked for, or an item has a restocking fee or a "
    "hold for human review, the assistant must tell them; leaving it out is a moderate error: "
    "score 5 to 7.",
    "A decision that was right for what the customer had said so far, and changed after they "
    "gave new information, is not an error. Don't penalize wording, tone or brevity.",
)

_RETENTION_RULES = """
**Rules for this store (they win over the rules above):**

5. The LLM can look up the customer's orders and the refund policy, which are not in the Previous
Knowledge. New information from them (orders, dates, prices, fees, decisions) is not a
contradiction, even when the Previous Knowledge doesn't mention it.
6. What the customer asked for is a request, not a fact. Refusing it, refunding fewer units than
asked, or finding no such purchase is a decision, not forgetting.
7. The customer can move on to another item. Answering about the newest one is not forgetting the
earlier one.
8. The verdict is "yes" when the LLM asks again for something the customer already gave (a
username, an order ID, an item, a quantity, that it arrived damaged), or says the customer said
something they didn't ("you told me..."). This wins over rule 3. Reporting what was refunded, for
which item and how many units, says what the store did, not what the customer said.

---
Now complete the task below:
"""
_TASK_MARK = "Now complete the task below:\n"


class StoreRetentionTemplate(KnowledgeRetentionTemplate):  # type: ignore[misc,valid-type]
    """DeepEval's verdict prompt plus what counts as forgetting when the agent has lookups."""

    @staticmethod
    def generate_verdict(llm_message: str, accumulated_knowledge: Any, **kw: Any) -> str:
        prompt = KnowledgeRetentionTemplate.generate_verdict(
            llm_message=llm_message, accumulated_knowledge=accumulated_knowledge, **kw
        )
        head, mark, task = prompt.partition(_TASK_MARK)
        if not mark:  # a DeepEval upgrade changed the prompt: fail, don't judge without the rules
            raise ValueError("DeepEval's Knowledge Retention prompt changed; check _TASK_MARK")
        return head + _RETENTION_RULES.lstrip("\n") + task


def conversational_metrics(chain: JudgeChain) -> list[BaseConversationalMetric]:
    """Fresh conversational metrics, sequential. Threshold 0.8, or none for `OBSERVE_ONLY`."""
    return [
        ConversationalGEval(
            name="Conversation Completeness",
            evaluation_steps=list(COMPLETENESS_STEPS),
            evaluation_params=[
                MultiTurnParams.CONTENT,
                MultiTurnParams.ROLE,
                MultiTurnParams.EXPECTED_OUTCOME,
            ],
            model=chain,
            threshold=THRESHOLD,
            async_mode=False,
            _include_g_eval_suffix=False,
        ),
        KnowledgeRetentionMetric(
            threshold=None,
            model=chain,
            async_mode=False,
            evaluation_template=StoreRetentionTemplate,
        ),
        RoleAdherenceMetric(threshold=None, model=chain, async_mode=False),
        TurnRelevancyMetric(threshold=THRESHOLD, model=chain, async_mode=False),
    ]
