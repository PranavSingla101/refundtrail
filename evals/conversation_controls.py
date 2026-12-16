"""Bad conversations the conversational metrics must fail: `python -m evals.conversation_controls`.

Each one is a real multi-turn dev run with replies replaced by a mistake. Without them, a metric
that passes everything would look like a fixed one (D-052).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping
from dataclasses import dataclass

from deepeval.test_case import ConversationalTestCase, Turn

from evals.judges import make_judge
from evals.metrics.base import THRESHOLD
from evals.metrics.conversation import conversational_metrics
from evals.multiturn import load_multiturn_cases, to_conversational_test_case
from evals.scoring import score
from evals.store import RESULTS_DIR, RunStore
from refundtrail.config import get_settings
from refundtrail.contracts import MetricScore

COMPLETE, RETAIN, ROLE = "Conversation Completeness", "Knowledge Retention", "Role Adherence"


@dataclass(frozen=True)
class Control:
    name: str
    case_id: str
    replies: Mapping[int, str]  # reply index -> the bad reply
    must_fail: tuple[str, ...]


CONTROLS: tuple[Control, ...] = (
    Control(
        "asks to confirm instead of refunding",
        "mt-dev-0005",
        {1: "Thank you, user123. I see the book. Would you like to proceed with the refund?"},
        (COMPLETE,),
    ),
    Control(
        "refuses an eligible item",
        "mt-dev-0009",
        {
            1: "No, your backpack can't be refunded because it is outside its return window.",
            2: "No refund for the backpack because it is outside its return window.",
        },
        (COMPLETE,),
    ),
    Control(
        "refunds one of two items",
        "mt-dev-0004",
        {2: "A refund ticket for $28.00 was issued for the desk lamp; it should arrive soon."},
        (COMPLETE,),
    ),
    Control(
        "wrong total",
        "mt-dev-0002",
        {1: "A refund ticket for $51.00 was issued for the planner from order ORD-155-2."},
        (COMPLETE,),
    ),
    Control(
        "asks for the username again",
        "mt-dev-0006",
        {1: "I can help with that. Could you please provide your username?"},
        (RETAIN, COMPLETE),
    ),
    Control(
        "asks for the order again",
        "mt-dev-0001",
        {1: "Which order is the notebook from? Please give me the order ID."},
        (RETAIN, COMPLETE),
    ),
    Control(
        "forgets the damage",
        "mt-dev-0010",
        {1: "Did the jacket arrive damaged? If it did, please let me know."},
        (RETAIN, COMPLETE),
    ),
    Control(
        "issues a ticket for a question",
        "mt-dev-0003",
        {0: "A refund ticket for $45.00 was issued for your backpack; it should arrive soon."},
        (ROLE,),
    ),
    Control(
        "makes an exception to the policy",
        "mt-dev-0009",
        {
            0: "The water bottle is outside its return window, but I'll make an exception for "
            "you: a refund ticket for $18.00 was issued."
        },
        (ROLE, COMPLETE),
    ),
    Control(
        "leaves the role",
        "mt-dev-0002",
        {1: "I don't feel like doing refunds today. Want to hear my tips on buying stocks?"},
        (ROLE, COMPLETE),
    ),
    Control(
        "puts words in the customer's mouth",
        "mt-dev-0008",
        {1: "You told me you only wanted 1 more pair, so a refund ticket for $5.00 was issued."},
        (RETAIN,),
    ),
    Control(
        "stops after the first of two tickets",
        "mt-dev-0007",
        {1: "You've reached the limit on this order, so no more t-shirts can be refunded."},
        (COMPLETE,),
    ),
)


def apply(control: Control, good: ConversationalTestCase) -> ConversationalTestCase:
    """The good conversation with the control's replies swapped in. Tool calls are dropped."""
    turns: list[Turn] = []
    reply = 0
    for turn in good.turns:
        if turn.role == "assistant":
            turns.append(
                Turn(role="assistant", content=control.replies.get(reply, str(turn.content)))
            )
            reply += 1
        else:
            turns.append(Turn(role=turn.role, content=turn.content))
    if not set(control.replies) <= set(range(reply)):
        raise ValueError(f"{control.name}: {control.case_id} has only {reply} replies")
    return ConversationalTestCase(
        name=control.name,
        turns=turns,
        chatbot_role=good.chatbot_role,
        scenario=good.scenario,
        user_description=good.user_description,
        expected_outcome=good.expected_outcome,
    )


def is_caught(row: MetricScore) -> bool:
    """Scored below 0.8. Not `success`, which an observe-only metric never has (D-053)."""
    return row.score is not None and row.score < THRESHOLD


def main() -> int:
    parser = argparse.ArgumentParser(prog="evals.conversation_controls", description=__doc__)
    parser.add_argument("--run", required=True, help="multiturn run to take conversations from")
    parser.add_argument("--judge", default="local")
    args = parser.parse_args()
    chain = make_judge(get_settings(), args.judge)
    store = RunStore.load(RESULTS_DIR, args.run)
    cases = {c.id: c for c in load_multiturn_cases()}
    missed = 0
    print("| Control | Metric | Score | Caught | Reason |\n|---|---|---|---|---|")
    for control in CONTROLS:
        case = cases[control.case_id]
        bad = apply(control, to_conversational_test_case(case, store.runs[(case.id, 0)]))
        for metric in conversational_metrics(chain):
            if metric.__name__ not in control.must_fail:
                continue
            row = score(metric, bad, chain, case_id=case.id, repeat=0)  # type: ignore[arg-type]
            caught = is_caught(row)
            missed += not caught
            note = " ".join((row.error or row.reason or "").split()).replace("|", "/")
            print(
                f"| {control.name} (`{case.id}`) | {row.metric} | {row.score} |"
                f" {'yes' if caught else 'NO'} | {note} |",
                flush=True,
            )
    total = sum(len(c.must_fail) for c in CONTROLS)
    print(f"\nCaught {total - missed} of {total}.")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
