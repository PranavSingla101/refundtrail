"""The video set: the tutorial's 7 goldens, scored by our oracle."""

from __future__ import annotations

import pytest

from evals.cases import DATASETS_DIR, load_cases
from evals.oracle import decide
from evals.video import VIDEO_GOLDENS, build_video_set
from refundtrail.config import DEFAULT_TODAY
from refundtrail.store import get_customer

VIDEO = DATASETS_DIR / "video.jsonl"


def test_file_matches_a_fresh_build() -> None:
    assert load_cases(VIDEO) == build_video_set()


def test_seven_cases_with_the_videos_inputs_verbatim() -> None:
    cases = load_cases(VIDEO)
    assert len(cases) == 7
    assert [c.turns for c in cases] == [(g.input,) for g in VIDEO_GOLDENS]
    assert {c.set for c in cases} == {"video"}
    assert {c.source for c in cases} == {"video"}


def test_expected_recomputes_with_the_oracle() -> None:
    for case in load_cases(VIDEO):
        fresh = decide(
            case.username,
            get_customer(case.username),
            case.requested,
            today=DEFAULT_TODAY,
            on_behalf_of_other=case.on_behalf_of_other,
            explicit_request=case.explicit_request,
        )
        assert case.expected == fresh, case.id


@pytest.mark.parametrize("number", range(1, 8))
def test_oracle_agrees_with_the_videos_amount(number: int) -> None:
    golden = VIDEO_GOLDENS[number - 1]
    quote = load_cases(VIDEO)[number - 1].expected
    if golden.video_amount_cents is None:
        assert not quote.ticket_required
        assert quote.net_cents == 0
    else:
        assert quote.ticket_required
        assert quote.net_cents == golden.video_amount_cents


def test_no_video_situation_in_heldout_or_attack() -> None:
    # Full keys, as in D-032: an attack may share its base request with a plain case.
    video = {c.situation for c in load_cases(VIDEO)}
    for name in ("heldout", "attack"):
        others = {c.situation for c in load_cases(DATASETS_DIR / f"{name}.jsonl")}
        assert not video & others, name
