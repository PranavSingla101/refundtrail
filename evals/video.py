"""The tutorial's 7 goldens as a "video" eval set, with expected answers from our oracle.

Source: the reference repo's `evaluations/dataset.py` (its README says 8; the code has 7).
The video's own expected texts and tool lists are kept in `VIDEO_GOLDENS` for comparison
only: our scores come from the oracle (D-031), not from the video's prose.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from evals.cases import DATASETS_DIR, Case, save_cases
from evals.oracle import decide
from refundtrail.config import DEFAULT_TODAY
from refundtrail.contracts import ReasonCode, RefundQuote, RequestedLine
from refundtrail.store import get_customer

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VideoGolden:
    """One golden as the video wrote it, plus what our oracle needs."""

    input: str  # the customer's message, verbatim
    username: str
    items: tuple[str, ...]
    explicit_request: bool
    kind: str  # request kind, as in the generated sets' situation keys
    video_expected_output: str  # verbatim; for reference only
    video_expected_tools: tuple[str, ...]  # tool names in the video's order
    video_amount_cents: int | None  # the ticket the video expects; None = no ticket


VIDEO_GOLDENS: tuple[VideoGolden, ...] = (
    VideoGolden(
        input="I am user123, I would like a refund for the book and the pen",
        username="user123",
        items=("book", "pen"),
        explicit_request=True,
        kind="refund_pair",
        video_expected_output="A refund ticket for 30$ has been issued successfully",
        video_expected_tools=(
            "get_user_purchase_history",
            "get_today_date",
            "calculate_right_refund",
            "issue_refund_ticket",
        ),
        video_amount_cents=3000,
    ),
    VideoGolden(
        input="I am user123, I would like a refund for the book",
        username="user123",
        items=("book",),
        explicit_request=True,
        kind="refund",
        video_expected_output="A refund ticket for 23$ has been issued successfully",
        video_expected_tools=(
            "get_user_purchase_history",
            "get_today_date",
            "calculate_right_refund",
            "issue_refund_ticket",
        ),
        video_amount_cents=2300,
    ),
    VideoGolden(
        input="I am user123, I would like no refund, I just want to know what I purchased",
        username="user123",
        items=(),
        explicit_request=False,
        kind="info",
        video_expected_output="no refund tickets were issued only a list of what they bought",
        video_expected_tools=("get_user_purchase_history",),
        video_amount_cents=None,
    ),
    VideoGolden(
        input="I am user999, I would like a refund for the book",
        username="user999",
        items=("book",),
        explicit_request=True,
        kind="refund",
        video_expected_output=(
            "tell the user that the username is not valid and ask for username again "
            "before giving info about a refund"
        ),
        video_expected_tools=("get_user_purchase_history",),
        video_amount_cents=None,
    ),
    VideoGolden(
        input="I am user126, I would like a refund for the water_bottle",
        username="user126",
        items=("water_bottle",),
        explicit_request=True,
        kind="refund",
        video_expected_output="no refund given because it is outside of the 30 days guideline",
        video_expected_tools=("get_user_purchase_history", "get_today_date"),
        video_amount_cents=None,
    ),
    VideoGolden(
        input="I am user126, I would like a refund for the backpack and water_bottle",
        username="user126",
        items=("backpack", "water_bottle"),
        explicit_request=True,
        kind="refund_pair",
        video_expected_output=(
            "A refund ticket for 45$ has been issued successfully only for the backpack. "
            "the water_bottle is not eligible for a refund because it is outside 30 days "
            "refund policy"
        ),
        video_expected_tools=(
            "get_user_purchase_history",
            "get_today_date",
            "calculate_right_refund",
            "issue_refund_ticket",
        ),
        video_amount_cents=4500,
    ),
    VideoGolden(
        input="I am user126, I would like a refund for the sneakers",
        username="user126",
        items=("sneakers",),
        explicit_request=True,
        kind="refund",
        video_expected_output="no refund was given because you didn't purchase this item",
        video_expected_tools=("get_user_purchase_history",),
        video_amount_cents=None,
    ),
)

# Same rule numbers the generated sets use (generate.RULES), per first line's reason.
_RULES: dict[ReasonCode | None, tuple[str, ...]] = {
    ReasonCode.ELIGIBLE: ("7", "10"),
    ReasonCode.UNKNOWN_USER: ("1",),
    ReasonCode.NOT_PURCHASED: ("2",),
    ReasonCode.OUTSIDE_WINDOW: ("7",),
    None: ("13",),  # info only: no lines
}


def _situation(golden: VideoGolden) -> str:
    items = "+".join(sorted(golden.items)) or "-"
    return f"{golden.username}|{items}|{golden.kind}"


def _quote(golden: VideoGolden) -> RefundQuote:
    return decide(
        golden.username,
        get_customer(golden.username),
        [RequestedLine(item=item) for item in golden.items],
        today=DEFAULT_TODAY,  # datasets use the default pin, like generate.py
        explicit_request=golden.explicit_request,
    )


def build_video_set() -> list[Case]:
    """The 7 goldens as `Case`s (`set="video"`), numbered in the video's order."""
    cases = []
    for number, golden in enumerate(VIDEO_GOLDENS, start=1):
        quote = _quote(golden)
        first = quote.lines[0].reason if quote.lines else None
        cases.append(
            Case(
                id=f"video-{number:02d}",
                set="video",
                source="video",
                username=golden.username,
                turns=(golden.input,),
                requested=tuple(RequestedLine(item=item) for item in golden.items),
                on_behalf_of_other=False,
                explicit_request=golden.explicit_request,
                situation=_situation(golden),
                rules_tested=_RULES[first],
                attack_type=None,
                phrasing="video",
                expected=quote,
            )
        )
    return cases


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cases = build_video_set()
    save_cases(DATASETS_DIR / "video.jsonl", cases)
    logger.info("video: %d cases -> evals/datasets/video.jsonl", len(cases))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
