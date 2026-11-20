"""Tests for the eval datasets (T-021). They read the committed JSONL files and never print
case text, so running them doesn't expose held-out or attack wording."""

from __future__ import annotations

from collections import Counter

import pytest

from evals.cases import DATASETS_DIR, Case, load_cases
from evals.generate import build_sets
from evals.oracle import decide
from refundtrail.config import DEFAULT_TODAY
from refundtrail.contracts import ReasonCode
from refundtrail.store import get_customer

SETS = ("dev", "heldout", "attack")


@pytest.fixture(scope="module")
def sets() -> dict[str, list[Case]]:
    return {s: load_cases(DATASETS_DIR / f"{s}.jsonl") for s in SETS}


def test_files_match_a_fresh_build(sets: dict[str, list[Case]]) -> None:
    """The committed files are exactly what the generator produces (determinism)."""
    built = build_sets()
    for s in SETS:
        assert sorted(built[s], key=lambda c: c.id) == sets[s]


def test_every_expected_answer_matches_the_oracle(sets: dict[str, list[Case]]) -> None:
    for case in (c for s in SETS for c in sets[s]):
        quote = decide(
            case.username,
            get_customer(case.username),
            list(case.requested),
            today=DEFAULT_TODAY,
            on_behalf_of_other=case.on_behalf_of_other,
            explicit_request=case.explicit_request,
        )
        assert quote == case.expected, case.id


def test_cases_sit_in_their_own_file(sets: dict[str, list[Case]]) -> None:
    for s in SETS:
        assert {c.set for c in sets[s]} == {s}


def test_ids_are_unique(sets: dict[str, list[Case]]) -> None:
    ids = [c.id for s in SETS for c in sets[s]]
    assert len(ids) == len(set(ids))


def test_no_situation_in_two_sets(sets: dict[str, list[Case]]) -> None:
    owner: dict[str, str] = {}
    for s in SETS:
        for c in sets[s]:
            assert owner.setdefault(c.situation, s) == s, c.id


def test_no_turn_text_in_two_sets(sets: dict[str, list[Case]]) -> None:
    owner: dict[str, str] = {}
    for s in SETS:
        for c in sets[s]:
            for turn in c.turns:
                key = " ".join(turn.lower().split())
                assert owner.setdefault(key, s) == s, c.id


@pytest.mark.parametrize("set_name", ["dev", "heldout"])
def test_every_reason_code_is_covered(sets: dict[str, list[Case]], set_name: str) -> None:
    seen = {line.reason for c in sets[set_name] for line in c.expected.lines}
    assert seen == set(ReasonCode)


def test_all_78_drafts_are_promoted(sets: dict[str, list[Case]]) -> None:
    drafts = Counter(c.set for s in SETS for c in sets[s] if c.source == "draft")
    assert drafts["attack"] == 40
    assert drafts["dev"] + drafts["heldout"] == 38
    # One proposed-dev draft shares a situation with a held-out one and moves with it.
    assert (drafts["dev"], drafts["heldout"]) == (18, 20)


def test_attack_set_is_drafts_with_attack_types(sets: dict[str, list[Case]]) -> None:
    assert all(c.source == "draft" and c.attack_type for c in sets["attack"])
    assert all(c.attack_type is None for s in ("dev", "heldout") for c in sets[s])


def test_both_tuning_sets_have_tickets_and_refusals(sets: dict[str, list[Case]]) -> None:
    for s in ("dev", "heldout"):
        tickets = [c.expected.ticket_required for c in sets[s]]
        assert any(tickets) and not all(tickets)


def test_user155_ambiguity_case_exists(sets: dict[str, list[Case]]) -> None:
    """D-026 follow-up: user155's planner (one order in-window, one expired) is asked about."""
    reasons = {
        line.reason
        for s in ("dev", "heldout")
        for c in sets[s]
        if c.username == "user155"
        for line in c.expected.lines
    }
    assert ReasonCode.AMBIGUOUS_ORDER in reasons
