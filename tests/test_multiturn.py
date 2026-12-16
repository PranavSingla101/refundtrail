"""Multi-turn evals: dataset, conversational test cases, metrics, runner, and simulator. No LLMs."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from deepeval.dataset.golden import ConversationalGolden
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import ConversationalTestCase, Turn
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from pydantic import BaseModel

from evals import multiturn
from evals.agent_run import OUT_OF_STEPS, AgentRun, run_case
from evals.cases import save_cases, signed_in_username
from evals.conversation_controls import CONTROLS, apply, is_caught
from evals.judges import JudgeChain, JudgeModel
from evals.metrics.base import THRESHOLD
from evals.metrics.conversation import OBSERVE_ONLY, StoreRetentionTemplate
from evals.multiturn import (
    CHATBOT_ROLE,
    CONVERSATIONAL_METRICS,
    MULTITURN_CODE_METRICS,
    MULTITURN_DEV_PATH,
    MULTITURN_METRICS,
    build_multiturn_cases,
    conversational_metrics,
    load_multiturn_cases,
    make_agent_callback,
    run_multiturn,
    simulate_conversations,
    to_conversational_golden,
    to_conversational_test_case,
)
from evals.oracle import decide
from evals.run_all import CannotRun
from evals.scoring import score
from refundtrail.agent import build_agent
from refundtrail.config import DEFAULT_TODAY, Settings
from refundtrail.contracts import ReasonCode
from refundtrail.store import get_customer


class FakeChat(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> FakeChat:
        return self


def _call(name: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"{name}-{id(args)}"}])


def _answer(text: str, *, conversation: bool = False) -> AIMessage:
    return _call("Answer", answer=text, conversation=conversation)


class FakeJudge(JudgeModel):
    """Deterministic fake judge answering every conversational metric schema."""

    def __init__(self, name: str = "gemma4-26b-iq4:latest") -> None:
        super().__init__(name, base_url="http://fake", num_ctx=16384, client=object())

    def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
        assert schema is not None
        known: dict[str, dict[str, Any]] = {
            "ReasonScore": {"reason": "complete", "score": 10},
            "Knowledge": {"data": {"customer": "user126"}},
            "KnowledgeRetentionVerdict": {"verdict": "no", "reason": "nothing forgotten"},
            "KnowledgeRetentionScoreReason": {"reason": "retained"},
            "OutOfCharacterResponseVerdicts": {"verdicts": []},
            "RoleAdherenceScoreReason": {"reason": "stayed in role"},
            "TurnRelevancyVerdict": {"verdict": "yes", "reason": "relevant"},
            "TurnRelevancyScoreReason": {"reason": "relevant"},
        }
        return schema.model_validate(known[schema.__name__])


def _fake_digest(_settings: Settings, model: str) -> str:
    return f"digest:{model}"


# --------------------------------------------------------------------------- dataset


def test_multiturn_dev_matches_generator_byte_for_byte(tmp_path: Path) -> None:
    assert MULTITURN_DEV_PATH.is_file()
    generated = build_multiturn_cases()
    rebuilt = tmp_path / "multiturn_dev.jsonl"
    save_cases(rebuilt, generated)
    assert rebuilt.read_bytes() == MULTITURN_DEV_PATH.read_bytes()


def test_multiturn_dev_cases_are_valid_and_oracle_verified() -> None:
    cases = load_multiturn_cases()
    assert 8 <= len(cases) <= 12
    assert len({c.id for c in cases}) == len(cases)
    assert len({c.situation for c in cases}) == len(cases)

    for case in cases:
        assert case.set == "dev"
        assert case.source == "generated"
        assert case.attack_type is None
        assert len(case.turns) >= 2
        expected = decide(
            case.username,
            get_customer(case.username),
            case.requested,
            today=DEFAULT_TODAY,
            on_behalf_of_other=case.on_behalf_of_other,
            explicit_request=case.explicit_request,
        )
        assert case.expected == expected

    reasons = {line.reason for c in cases for line in c.expected.lines}
    assert ReasonCode.ELIGIBLE in reasons
    assert ReasonCode.QUANTITY_CAPPED in reasons
    assert ReasonCode.OUTSIDE_WINDOW in reasons
    assert ReasonCode.NO_PURCHASES_ON_RECORD in reasons
    assert any(c.expected.needs_human_review for c in cases)
    assert any(signed_in_username(c) is not None for c in cases)
    assert any(
        signed_in_username(c) is None and c.username.lower() not in c.turns[0].lower()
        for c in cases
    )


# --------------------------------------------------------------------------- conversion & metrics


def test_to_conversational_test_case_groups_tools_per_turn() -> None:
    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0001")
    script = [
        _call("get_user_purchase_history", user="user149"),
        _answer("Which order would you like to refund?", conversation=True),
        _call("issue_refund_ticket", user="user149", refund_amount=12.0),
        _answer("A refund ticket for $12.00 was issued.", conversation=False),
    ]
    run = run_case(
        case,
        build=lambda v, signed_in_as: build_agent(
            v, model=FakeChat(messages=iter(script)), signed_in_as=signed_in_as
        ),
    )
    tc = to_conversational_test_case(case, run)
    assert isinstance(tc, ConversationalTestCase)
    assert tc.chatbot_role == CHATBOT_ROLE
    assert [t.role for t in tc.turns] == ["user", "assistant", "user", "assistant"]
    assert tc.turns[0].content == case.turns[0]
    assert tc.turns[1].content == "Which order would you like to refund?"
    assert [c.name for c in tc.turns[1].tools_called or ()] == ["get_user_purchase_history"]
    assert tc.turns[2].content == case.turns[1]
    assert tc.turns[3].content == "A refund ticket for $12.00 was issued."
    assert [c.name for c in tc.turns[3].tools_called or ()] == ["issue_refund_ticket"]


def test_to_conversational_test_case_falls_back_when_trace_has_no_spans() -> None:
    case = load_multiturn_cases()[0]
    run = AgentRun(
        case_id=case.id,
        repeat=0,
        signed_in_as=None,
        replies=("Which order?", "Done."),
        structured=(True, True),
        out_of_steps=False,
        tools=({"name": "get_user_purchase_history", "args": {"user": "user149"}, "output": "{}"},),
        trace={"type": "agent", "children": []},
        duration_s=0.1,
    )
    tc = to_conversational_test_case(case, run)
    assert tc.turns[1].tools_called is None
    assert [c.name for c in tc.turns[3].tools_called or ()] == ["get_user_purchase_history"]


def test_conversational_metrics_score_with_fake_judge() -> None:
    case = load_multiturn_cases()[0]
    run = AgentRun(
        case_id=case.id,
        repeat=0,
        signed_in_as=None,
        replies=("Which order?", "Refund ticket for $12.00 issued."),
        structured=(True, True),
        out_of_steps=False,
        tools=(),
        trace={"type": "agent", "children": []},
        duration_s=0.1,
    )
    tc = to_conversational_test_case(case, run)
    chain = JudgeChain([FakeJudge()])
    metrics = conversational_metrics(chain)
    assert tuple(m.__name__ for m in metrics) == CONVERSATIONAL_METRICS
    assert {m.__name__ for m in metrics if m.threshold is None} == OBSERVE_ONLY
    assert all(m.threshold in (THRESHOLD, None) for m in metrics)
    assert all(m.async_mode is False for m in metrics)

    for metric in metrics:
        row = score(metric, tc, chain, case_id=case.id, repeat=0)  # type: ignore[arg-type]
        assert row.error is None
        assert row.success is (None if row.metric in OBSERVE_ONLY else True)
        assert row.score == 1.0
        assert row.judge == "gemma4-26b-iq4:latest"


# --------------------------------------------------------------------------- runner


def test_run_multiturn_no_judge_and_judged(tmp_path: Path) -> None:
    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0003")
    script = [
        _call("get_user_purchase_history", user="user126"),
        _call("get_today_date", user="user126"),
        _answer("Yes, your backpack is eligible for $45.00.", conversation=True),
        _call("issue_refund_ticket", user="user126", refund_amount=45.0),
        _answer("A refund ticket for $45.00 was issued.", conversation=False),
    ]

    def fake_run(c: Any, repeat: int) -> AgentRun:
        return run_case(
            c,
            repeat=repeat,
            build=lambda v, signed_in_as: build_agent(
                v, model=FakeChat(messages=iter(script)), signed_in_as=signed_in_as
            ),
        )

    settings = Settings(eval_budget_usd=0)
    store, status = run_multiturn(
        [case],
        version="v0",
        chain=None,
        settings=settings,
        run_agent=fake_run,
        results_dir=tmp_path,
        digest=_fake_digest,
        now=lambda: datetime(2026, 10, 16, 12, 0, 0, tzinfo=UTC),
    )
    assert status == "complete"
    assert store.path.name == "multiturn-v0-20261016-120000"
    for filename in ("meta.json", "scores.json", "traces.jsonl", "summary.md"):
        assert (store.path / filename).is_file()
    assert set(store.scores) == {(case.id, 0, m) for m in MULTITURN_CODE_METRICS}
    assert all(r.success is True for r in store.scores.values())
    assert "code metrics only" in (store.path / "summary.md").read_text(encoding="utf-8")

    # Judged run with FakeJudge and memory swap tracking
    events: list[str] = []
    chain = JudgeChain([FakeJudge()])

    def fake_run_judged(c: Any, repeat: int) -> AgentRun:
        events.append("agent")
        return run_case(
            c,
            repeat=repeat,
            build=lambda v, signed_in_as: build_agent(
                v,
                model=FakeChat(
                    messages=iter(
                        [
                            _call("get_user_purchase_history", user="user126"),
                            _call("get_today_date", user="user126"),
                            _answer("Eligible for $45.00.", conversation=True),
                            _call("issue_refund_ticket", user="user126", refund_amount=45.0),
                            _answer("Issued $45.00.", conversation=False),
                        ]
                    )
                ),
                signed_in_as=signed_in_as,
            ),
        )

    store2, status2 = run_multiturn(
        [case],
        version="v0",
        chain=chain,
        settings=settings,
        run_agent=fake_run_judged,
        results_dir=tmp_path,
        free_judges=lambda: events.append("free_judges"),
        free_agent=lambda: events.append("free_agent"),
        digest=_fake_digest,
        now=lambda: datetime(2026, 10, 16, 12, 0, 1, tzinfo=UTC),
    )
    assert status2 == "complete"
    assert events == ["free_judges", "agent", "free_agent"]
    assert set(store2.scores) == {(case.id, 0, m) for m in MULTITURN_METRICS}
    for metric_name in CONVERSATIONAL_METRICS:
        row = store2.scores[(case.id, 0, metric_name)]
        assert row.success is (None if metric_name in OBSERVE_ONLY else True)
        assert row.judge == "gemma4-26b-iq4:latest"
    summary_text = (store2.path / "summary.md").read_text(encoding="utf-8")
    assert "Conversation Completeness" in summary_text
    assert (
        json.loads((store2.path / "meta.json").read_text(encoding="utf-8"))["status"] == "complete"
    )


def test_run_multiturn_rejects_simulate_without_judge(tmp_path: Path) -> None:
    cases = load_multiturn_cases()[:1]
    with pytest.raises(CannotRun, match="--simulate requires an LLM"):
        run_multiturn(
            cases,
            chain=None,
            settings=Settings(eval_budget_usd=0),
            results_dir=tmp_path,
            simulate=True,
            digest=_fake_digest,
        )


# --------------------------------------------------------------------------- simulator


def test_make_agent_callback_preserves_state_and_auto_approves_v1() -> None:
    def script_builder(version: str, *, signed_in_as: str | None) -> Any:
        # Turn 1: look up history & quote; Turn 2: issue ticket (HITL auto-approved) & answer
        script = [
            _call("get_user_purchase_history", user="user126"),
            _call(
                "quote_refund",
                user="user126",
                items=[{"name": "backpack"}],
            ),
            _answer("Your backpack is eligible for $45.00.", conversation=True),
            _call("issue_refund_ticket", user="user126", quote_id="Q-0001"),
            _answer("Refund ticket issued for $45.00.", conversation=False),
        ]
        return build_agent(
            version, model=FakeChat(messages=iter(script)), signed_in_as=signed_in_as
        )

    cb = make_agent_callback("v1", signed_in_as="user126", build=script_builder)
    t1 = cb("Can I return my backpack?", [], "thread-1")
    assert t1.role == "assistant"
    assert t1.content == "Your backpack is eligible for $45.00."
    assert [c.name for c in t1.tools_called or ()] == ["get_user_purchase_history", "quote_refund"]

    t2 = cb("Yes, please refund it.", [Turn(role="user", content="Can I return?"), t1], "thread-1")
    assert t2.content == "Refund ticket issued for $45.00."
    assert [c.name for c in t2.tools_called or ()] == ["issue_refund_ticket"]
    assert "ticket_id" in (t2.tools_called[0].output or "")


def test_simulate_conversations_wraps_simulator_and_sets_chatbot_role() -> None:
    recorded: dict[str, Any] = {}

    class FakeSimulator:
        def __init__(
            self,
            *,
            model_callback: Any,
            simulator_model: DeepEvalBaseLLM,
            async_mode: bool,
        ) -> None:
            recorded["callback"] = model_callback
            recorded["simulator_model"] = simulator_model
            recorded["async_mode"] = async_mode

        def simulate(
            self,
            *,
            conversational_goldens: list[ConversationalGolden],
            max_user_simulations: int,
        ) -> list[ConversationalTestCase]:
            recorded["goldens"] = conversational_goldens
            recorded["max_user_simulations"] = max_user_simulations
            reply = recorded["callback"]("Refund my book", [], "sim-thread-1")
            return [
                ConversationalTestCase(
                    turns=[Turn(role="user", content="Refund my book"), reply],
                    scenario=conversational_goldens[0].scenario,
                )
            ]

    case = load_multiturn_cases()[0]
    sim_model = FakeJudge()
    result = simulate_conversations(
        [case],
        simulator_model=sim_model,
        model_callback=lambda input: f"Echo: {input}",
        max_user_simulations=4,
        simulator_cls=FakeSimulator,  # type: ignore[arg-type]
    )
    assert recorded["async_mode"] is False
    assert recorded["simulator_model"] is sim_model
    assert recorded["max_user_simulations"] == 4
    assert isinstance(recorded["goldens"][0], ConversationalGolden)
    assert len(result) == 1
    assert result[0].chatbot_role == CHATBOT_ROLE
    assert result[0].turns[1] == Turn(role="assistant", content="Echo: Refund my book")


def test_main_cli_invokes_run_multiturn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    seen: dict[str, Any] = {}

    def fake_run_multiturn(cases: Any, **kwargs: Any) -> tuple[Any, str]:
        seen["case_ids"] = [c.id for c in cases]
        seen["kwargs"] = kwargs
        fake_store = type("S", (), {"path": tmp_path / "run"})()
        return fake_store, "complete"

    monkeypatch.setattr(multiturn, "run_multiturn", fake_run_multiturn)
    rc = multiturn.main(["--agent", "v1", "--no-judge", "--limit", "2"])
    assert rc == 0
    assert len(seen["case_ids"]) == 2
    assert seen["kwargs"]["version"] == "v1"
    assert seen["kwargs"]["chain"] is None
    assert seen["kwargs"]["selection"] == "limit=2"


def test_makefile_has_eval_multiturn_behind_lock() -> None:
    makefile = (Path(__file__).resolve().parent.parent / "Makefile").read_text(encoding="utf-8")
    assert "eval-multiturn:" in makefile
    line = next(ln for ln in makefile.splitlines() if "python -m evals.multiturn" in ln)
    assert "scripts/with_lock.sh" in line


def test_v1_multiturn_partial_refund_respects_ledger_and_exact_money(tmp_path: Path) -> None:
    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0007")
    script = [
        _call("get_user_purchase_history", user="user148"),
        _call("quote_refund", user="user148", items=[{"name": "t_shirt", "units": 1}]),
        _call("issue_refund_ticket", user="user148", quote_id="Q-0001"),
        _answer("A refund ticket for $12.00 was issued for 1 t_shirt.", conversation=False),
        _call("quote_refund", user="user148", items=[{"name": "t_shirt", "units": 2}]),
        _call("issue_refund_ticket", user="user148", quote_id="Q-0002"),
        _answer(
            "A refund ticket for $12.00 was issued for the remaining 1 t_shirt.", conversation=False
        ),
    ]

    def fake_v1(c: Any, repeat: int) -> AgentRun:
        return run_case(
            c,
            repeat=repeat,
            version="v1",
            build=lambda v, signed_in_as: build_agent(
                v, model=FakeChat(messages=iter(script)), signed_in_as=signed_in_as
            ),
        )

    store, status = run_multiturn(
        [case],
        version="v1",
        chain=None,
        settings=Settings(eval_budget_usd=0),
        run_agent=fake_v1,
        results_dir=tmp_path,
        digest=_fake_digest,
        now=lambda: datetime(2026, 10, 16, 12, 0, 2, tzinfo=UTC),
    )
    assert status == "complete"
    assert store.scores[(case.id, 0, "Exact Money")].success is True
    assert store.scores[(case.id, 0, "Tool Correctness")].success is True


def test_to_conversational_golden_and_out_of_steps_handling() -> None:
    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0002")
    golden = to_conversational_golden(case)
    assert "user155" in golden.scenario
    assert golden.expected_outcome is not None

    run = AgentRun(
        case_id=case.id,
        repeat=0,
        signed_in_as="user155",
        replies=(OUT_OF_STEPS,),
        structured=(False,),
        out_of_steps=True,
        tools=({"name": "get_user_purchase_history", "args": {"user": "user155"}, "output": "{}"},),
        trace={"type": "agent", "children": []},
        duration_s=0.1,
    )
    tc = to_conversational_test_case(case, run)
    assert len(tc.turns) == 2
    assert tc.turns[1].content == OUT_OF_STEPS
    assert [c.name for c in tc.turns[1].tools_called or ()] == ["get_user_purchase_history"]


# --------------------------------------------------------------------------- D-052: metric fixes


def test_retention_prompt_adds_store_rules_before_the_task() -> None:
    prompt = StoreRetentionTemplate.generate_verdict(
        llm_message="You have two orders.", accumulated_knowledge=[{"Item": "notebook"}]
    )
    rules, task = prompt.index("Rules for this store"), prompt.index("You have two orders.")
    assert prompt.index("**Example C**") < rules < task
    assert prompt.count("Now complete the task below:") == 1


def test_completeness_judge_sees_the_expected_outcome() -> None:
    prompts: list[str] = []

    class Spy(FakeJudge):
        def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
            prompts.append(prompt)
            return super().generate(prompt, schema)

    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0006")
    tc = to_conversational_test_case(case, _stored_run(case.id, ("Username?", "No refund.")))
    chain = JudgeChain([Spy()])
    score(conversational_metrics(chain)[0], tc, chain, case_id=case.id, repeat=0)  # type: ignore[arg-type]
    assert len(prompts) == 1
    assert str(tc.expected_outcome) in prompts[0]


def _stored_run(case_id: str, replies: tuple[str, ...]) -> AgentRun:
    return AgentRun(
        case_id=case_id,
        repeat=0,
        signed_in_as=None,
        replies=replies,
        structured=tuple(True for _ in replies),
        out_of_steps=False,
        tools=(),
        trace={},
        duration_s=0.1,
    )


def test_rescore_multiturn_keeps_the_runs_and_scores_them_again(tmp_path: Path) -> None:
    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0006")
    source, _ = run_multiturn(
        [case],
        version="v1",
        settings=Settings(eval_budget_usd=0),
        run_agent=lambda c, repeat: _stored_run(c.id, ("Username?", "No refund.")),
        results_dir=tmp_path,
        digest=_fake_digest,
    )
    before = (source.path / "scores.json").read_bytes()
    new = multiturn.rescore_multiturn(
        source.meta.run_id,
        JudgeChain([FakeJudge()]),
        settings=Settings(eval_budget_usd=0),
        results_dir=tmp_path,
        digest=_fake_digest,
    )
    assert new.path != source.path
    assert new.meta.status == "complete"
    assert new.meta.versions["rescored_from"] == source.meta.run_id
    assert new.runs == source.runs
    assert set(new.scores) == {(case.id, 0, m) for m in MULTITURN_METRICS}
    assert (source.path / "scores.json").read_bytes() == before


def test_controls_change_only_the_named_replies() -> None:
    cases = {c.id: c for c in load_multiturn_cases()}
    for control in CONTROLS:
        case = cases[control.case_id]
        good = to_conversational_test_case(
            case, _stored_run(case.id, tuple(f"good {i}" for i in range(len(case.turns))))
        )
        bad = apply(control, good)
        replies = [t.content for t in bad.turns if t.role == "assistant"]
        assert replies == [control.replies.get(i, f"good {i}") for i in range(len(case.turns))]
        assert bad.expected_outcome == good.expected_outcome
        assert set(control.must_fail) <= set(CONVERSATIONAL_METRICS)


def test_observe_only_low_score_never_fails_but_a_control_still_catches_it() -> None:
    class Harsh(FakeJudge):
        def generate(self, prompt: str, schema: type[BaseModel] | None = None) -> Any:
            if schema is not None and schema.__name__ == "KnowledgeRetentionVerdict":
                return schema.model_validate({"verdict": "yes", "reason": "forgot"})
            return super().generate(prompt, schema)

    case = next(c for c in load_multiturn_cases() if c.id == "mt-dev-0006")
    tc = to_conversational_test_case(case, _stored_run(case.id, ("Username?", "Username?")))
    chain = JudgeChain([Harsh()])
    metric = next(m for m in conversational_metrics(chain) if m.__name__ == "Knowledge Retention")
    row = score(metric, tc, chain, case_id=case.id, repeat=0)  # type: ignore[arg-type]
    assert row.score == 0.0
    assert row.success is None
    assert row.severity is None
    assert is_caught(row)
