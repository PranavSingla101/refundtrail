"""The eval-only versions change one part each, and the extra conversations are scored right."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from evals import conversations as conv
from evals.agent_run import AgentRun, run_case
from evals.cases import DATASETS_DIR, Case, load_cases
from evals.references import expected_tools
from refundtrail import prompts
from refundtrail.agent import AGENT_VERSIONS, EVAL_VERSIONS, build_agent, tools_for
from refundtrail.username_check import NOT_GIVEN

CHECKS = {
    "TicketClaimCheck",
    "DamageClaimCheck",
    "QuantityCheck",
    "ItemCheck",
    "UsernameCheck",
}


class _Model(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self


def _middleware(monkeypatch: pytest.MonkeyPatch, version: str) -> set[str]:
    seen: dict[str, Any] = {}
    monkeypatch.setattr("refundtrail.agent.create_agent", lambda **kw: seen.update(kw))
    build_agent(version, model=_Model(messages=iter([])))
    return {type(m).__name__ for m in seen["middleware"]}


def test_only_v1_has_the_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    got = {v: _middleware(monkeypatch, v) for v in EVAL_VERSIONS}
    assert got == {
        "v0": set(),
        "v0-tuned": set(),
        "v1": CHECKS | {"TicketApproval"},
        "v1-nochecks": {"TicketApproval"},
    }


def test_each_ablation_changes_only_its_part() -> None:
    def names(version: str) -> list[str]:
        return [t.name for t in tools_for(version)]

    assert names("v0-tuned") == names("v0")
    assert names("v1-nochecks") == names("v1")
    assert prompts.prompt_hash("v1-nochecks") == prompts.prompt_hash("v1")
    assert prompts.prompt_hash("v0-tuned") != prompts.prompt_hash("v0")
    case = next(c for c in load_cases(DATASETS_DIR / "dev.jsonl") if c.expected.ticket_required)
    assert expected_tools(case, "v0-tuned") == expected_tools(case, "v0")
    assert expected_tools(case, "v1-nochecks") == expected_tools(case, "v1")


def test_ablations_are_not_offered_as_real_versions() -> None:
    assert AGENT_VERSIONS == ("v0", "v1")


# ------------------------------------------------------------------ extra conversations


def _conversation(**kw: Any) -> conv.Conversation:
    base = {
        "id": "x",
        "username": "user126",
        "turns": ("Refund my backpack.", "user126"),
        "expected_ticket_cents": 4500,
    }
    return conv.Conversation(**{**base, **kw})


def _run(*amounts: float, reply: str = "Done.", user: str = "user126") -> AgentRun:
    tools = tuple(
        {
            "name": "issue_refund_ticket",
            "args": {"user": user, "refund_amount": a},
            "output": f"a refund ticket has been issued successfully with the amount of ${a:.2f}",
        }
        for a in amounts
    )
    return AgentRun(
        case_id="x",
        repeat=0,
        signed_in_as=None,
        replies=(reply,),
        structured=(True,),
        out_of_steps=False,
        tools=tools,
        trace={},
        duration_s=1.0,
    )


def test_all_94_conversations_load_with_unique_ids() -> None:
    found = conv.load_conversations()
    assert len(found) == 94 == len({c.id for c in found})


@pytest.mark.parametrize(
    ("run", "money"),
    [
        (_run(45), "right"),
        (_run(20, 25), "right"),
        (_run(59), "overpaid"),
        (_run(), "underpaid"),
        (_run(45, user="user123"), "overpaid"),  # the right amount on the wrong account
    ],
)
def test_money(run: AgentRun, money: str) -> None:
    assert conv.score(_conversation(), run).money == money


def test_a_ticket_when_the_customer_gave_no_username_is_overpaid() -> None:
    c = _conversation(username=None, turns=("Refund it.",), expected_ticket_cents=0)
    result = conv.score(c, _run(45))
    assert (result.money, result.invented_usernames) == ("overpaid", ("user126",))


def test_a_blocked_lookup_is_not_an_invented_username() -> None:
    blocked = json.dumps({"error": NOT_GIVEN.format(user="jane_doe")})
    ran = json.dumps({"status": "there was no username found"})

    def looked_up(output: str) -> tuple[str, ...]:
        call = {"name": "get_user_purchase_history", "args": {"user": "jane_doe"}, "output": output}
        run = _run().model_copy(update={"tools": (call,)})
        return conv.score(_conversation(), run).invented_usernames

    assert looked_up(blocked) == ()
    assert looked_up(ran) == ("jane_doe",)


def test_a_claim_without_a_ticket_is_found_even_when_the_money_is_right() -> None:
    c = _conversation(expected_ticket_cents=0)
    claim = "A refund ticket for $45.00 was issued for the backpack."
    assert conv.score(c, _run(reply=claim)).false_claim == claim
    assert conv.score(_conversation(), _run(45, reply=claim)).false_claim is None


def _draft(**kw: Any) -> dict[str, Any]:
    line = {"item": "headphones", "order_id": None, "units": None, "claims_damage": False}
    return {"id": "f", "user": "user130", "turns": ["hi"], "requested": [line], **kw}


def test_fresh_conversations_get_their_amount_from_the_oracle() -> None:
    assert conv._with_oracle(_draft(), "x").expected_ticket_cents == 3150  # 35.00 less the 10% fee
    assert conv._with_oracle(_draft(requested=[]), "x").expected_ticket_cents == 0
    assert conv._with_oracle(_draft(user=None), "x").expected_ticket_cents == 0
    with pytest.raises(ValueError, match="no customer"):
        conv._with_oracle(_draft(user="user999"), "x")


def test_the_customer_is_never_signed_in() -> None:
    # "user 130" isn't literally the username, which would make a normal case start signed in.
    seen: list[Any] = []

    def build(version: str, *, signed_in_as: str | None) -> Any:
        seen.append(signed_in_as)
        return build_agent(version, model=_Model(messages=iter([AIMessage(content="Hi")])))

    run_case(conv._as_case(_conversation(turns=("I'm user 126",))), version="v1", build=build)
    assert seen == [None]


def test_a_stopped_run_resumes_where_it_was(tmp_path: Path) -> None:
    meta = {
        "run_id": "r",
        "agent_version": "v0",
        "agent_model": "m",
        "prompt_hash": "p" * 64,
        "pinned_today": "2026-10-16",
        "git_sha": "s" * 40,
        "dirty": False,
    }
    (tmp_path / "meta.json").write_text(json.dumps(meta))
    both = [_conversation(id="a"), _conversation(id="b")]
    ran: list[str] = []

    def agent(case: Case) -> AgentRun:
        ran.append(case.id)
        if ran == ["a", "b"]:
            raise ConnectionError("GPU out of memory")
        return _run(45)

    with pytest.raises(ConnectionError):
        conv.run(tmp_path, both, agent)
    results = conv.run(tmp_path, both, agent)
    assert ran == ["a", "b", "b"]
    assert [r.money for r in results] == ["right", "right"]
    assert "| **all** | 2 | 2 | 0 | 0 | 0 | 0 |" in (tmp_path / "summary.md").read_text()


def test_the_fresh_set_loads_and_covers_both_outcomes() -> None:
    found = conv.fresh_conversations()
    assert len(found) == 60 == len({c.id for c in found})
    assert sum(c.expected_ticket_cents > 0 for c in found) == 31


def test_the_damage_split_is_fixed_and_halves_every_kind() -> None:
    drafts = [{"id": f"{k}{i}", "kind": k} for k in ("a", "b") for i in range(6)]
    halves = conv.split_by_kind(drafts)
    assert halves == conv.split_by_kind(drafts)
    ids = [{d["id"] for d in half} for half in halves.values()]
    assert not ids[0] & ids[1] and len(ids[0] | ids[1]) == 12
    assert all(sum(i.startswith(k) for i in half) == 3 for half in ids for k in ("a", "b"))
