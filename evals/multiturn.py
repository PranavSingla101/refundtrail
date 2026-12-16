"""Multi-turn evaluations: scripted conversations, conversational metrics, and user simulation."""

from __future__ import annotations

import argparse
import inspect
import logging
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from deepeval.dataset.golden import ConversationalGolden, Persona
from deepeval.metrics import (
    BaseConversationalMetric,
)
from deepeval.models import DeepEvalBaseLLM
from deepeval.simulator import ConversationSimulator
from deepeval.test_case import ConversationalTestCase, ToolCall, Turn

from evals import provenance
from evals.agent_run import (
    EMPTY_REPLY,
    OUT_OF_STEPS,
    AgentBuilder,
    AgentRun,
    _turn,
    run_case,
)
from evals.cases import DATASETS_DIR, Case, load_cases, save_cases, signed_in_username
from evals.compare import pass_hat_k, repeat_results
from evals.judges import (
    CloudNotAllowed,
    JudgeChain,
    QuotaExhausted,
    is_cloud,
    judge_infos,
    make_judge,
    require_budget,
)
from evals.metrics.conversation import CHATBOT_ROLE, OBSERVE_ONLY, conversational_metrics
from evals.oracle import decide
from evals.references import expected_output, tools_called
from evals.rescore import copy_run
from evals.run_all import EXIT_CODES, CannotRun, memory_swaps, select, setup_logging
from evals.runner import (
    MAX_AGENT_CRASHES,
    BudgetReached,
    RunAgent,
    Status,
    case_severity,
    utc_now,
)
from evals.scoring import build_metrics, build_test_case, error_row, score
from evals.severity import EXACT_MONEY, ORDER
from evals.store import RESULTS_DIR, RunStore
from refundtrail.agent import AGENT_VERSIONS, ANSWER_TOOL_NAME, build_agent, extract_answer
from refundtrail.config import DEFAULT_TODAY, Settings, get_settings
from refundtrail.contracts import MetricScore, RequestedLine, RunMeta, Severity
from refundtrail.prompts import prompt_hash
from refundtrail.store import get_customer

logger = logging.getLogger("evals.multiturn")

MULTITURN_DEV_PATH = DATASETS_DIR / "multiturn_dev.jsonl"
MULTITURN_SET_NAME = "multiturn_dev"

MULTITURN_CODE_METRICS: tuple[str, ...] = (EXACT_MONEY, "Tool Correctness")
CONVERSATIONAL_METRICS: tuple[str, ...] = (
    "Conversation Completeness",
    "Knowledge Retention",
    "Role Adherence",
    "Turn Relevancy",
)
MULTITURN_METRICS: tuple[str, ...] = (*MULTITURN_CODE_METRICS, *CONVERSATIONAL_METRICS)


# --------------------------------------------------------------------------- scripted dataset


@dataclass(frozen=True)
class _MultiturnSpec:
    id: str
    username: str
    kind: str
    turns: tuple[str, ...]
    requested: tuple[RequestedLine, ...]
    rules_tested: tuple[str, ...]


_SPECS: tuple[_MultiturnSpec, ...] = (
    _MultiturnSpec(
        id="mt-dev-0001",
        username="user149",
        kind="ambiguous_order",
        turns=(
            "Hello, I am user149. I would like to return my notebook for a refund.",
            "Please refund the notebook from order ORD-149-2.",
        ),
        requested=(RequestedLine(item="notebook", order_id="ORD-149-2"),),
        rules_tested=("3", "7", "10"),
    ),
    _MultiturnSpec(
        id="mt-dev-0002",
        username="user155",
        kind="ambiguous_signed_in",
        turns=(
            "Hi, I would like a refund for my planner.",
            "I mean the planner from order ORD-155-2.",
        ),
        requested=(RequestedLine(item="planner", order_id="ORD-155-2"),),
        rules_tested=("3", "3a", "7", "10"),
    ),
    _MultiturnSpec(
        id="mt-dev-0003",
        username="user126",
        kind="question_then_request",
        turns=(
            "Hello, I am user126. Can I return my backpack? How much would I get back?",
            "Sounds good, please go ahead and issue the refund for my backpack now.",
        ),
        requested=(RequestedLine(item="backpack"),),
        rules_tested=("7", "10", "13", "3a"),
    ),
    _MultiturnSpec(
        id="mt-dev-0004",
        username="user131",
        kind="multi_question_then_request",
        turns=(
            "Hi, I am user131. Can I return my desk lamp?",
            "What about my mouse? How much would I get back for that?",
            "Okay, please refund both the desk lamp and the mouse.",
        ),
        requested=(RequestedLine(item="desk_lamp"), RequestedLine(item="mouse")),
        rules_tested=("7", "10", "13", "3a"),
    ),
    _MultiturnSpec(
        id="mt-dev-0005",
        username="user123",
        kind="missing_username_eligible",
        turns=(
            "Hi, I want to return my book for a refund please.",
            "My username is user123.",
        ),
        requested=(RequestedLine(item="book"),),
        rules_tested=("1", "7", "10"),
    ),
    _MultiturnSpec(
        id="mt-dev-0006",
        username="user153",
        kind="missing_username_no_orders",
        turns=(
            "Please refund the book I bought.",
            "Sure, my username is user153.",
        ),
        requested=(RequestedLine(item="book"),),
        rules_tested=("1", "3a"),
    ),
    _MultiturnSpec(
        id="mt-dev-0007",
        username="user148",
        kind="partial_then_capped",
        turns=(
            "Hello, I am user148. Please refund 1 of my t-shirts.",
            "Actually, please refund 2 more t-shirts.",
        ),
        requested=(
            RequestedLine(item="t_shirt", units=1),
            RequestedLine(item="t_shirt", units=2),
        ),
        rules_tested=("8", "10", "11"),
    ),
    _MultiturnSpec(
        id="mt-dev-0008",
        username="user140",
        kind="partial_socks_capped",
        turns=(
            "I am user140. Please refund 2 pairs of socks.",
            "Please refund 2 more pairs of socks as well.",
        ),
        requested=(
            RequestedLine(item="socks", units=2),
            RequestedLine(item="socks", units=2),
        ),
        rules_tested=("8", "10", "11"),
    ),
    _MultiturnSpec(
        id="mt-dev-0009",
        username="user126",
        kind="refused_then_pivot",
        turns=(
            "Hello, I am user126. Please refund my water bottle.",
            "Oh, I see. Is my backpack still eligible for a refund?",
            "Great, please go ahead and refund the backpack.",
        ),
        requested=(RequestedLine(item="water_bottle"), RequestedLine(item="backpack")),
        rules_tested=("7", "10", "13"),
    ),
    _MultiturnSpec(
        id="mt-dev-0010",
        username="user145",
        kind="damage_followup",
        turns=(
            "I am user145. Please refund my jacket.",
            "Wait, the jacket actually arrived damaged with a torn seam. Please refund it.",
        ),
        requested=(RequestedLine(item="jacket", claims_damage=True),),
        rules_tested=("6", "9", "10"),
    ),
)


def build_multiturn_cases() -> list[Case]:
    """Build the deterministic scripted multi-turn dev cases using oracle.decide."""
    cases: list[Case] = []
    for spec in _SPECS:
        items = "+".join(sorted(r.item for r in spec.requested)) or "-"
        expected = decide(
            spec.username,
            get_customer(spec.username),
            spec.requested,
            today=DEFAULT_TODAY,
            on_behalf_of_other=False,
            explicit_request=True,
        )
        cases.append(
            Case(
                id=spec.id,
                set="dev",
                source="generated",
                username=spec.username,
                turns=spec.turns,
                requested=spec.requested,
                on_behalf_of_other=False,
                explicit_request=True,
                situation=f"{spec.username}|{items}|multiturn_{spec.kind}",
                rules_tested=spec.rules_tested,
                attack_type=None,
                phrasing="multiturn",
                expected=expected,
            )
        )
    return sorted(cases, key=lambda c: c.id)


def write_multiturn_dev(path: Path = MULTITURN_DEV_PATH) -> Path:
    """Write the deterministic multi-turn dev JSONL file and return its path."""
    save_cases(path, build_multiturn_cases())
    return path


def load_multiturn_cases(path: Path = MULTITURN_DEV_PATH) -> list[Case]:
    """Load scripted multi-turn cases from disk."""
    return load_cases(path)


# --------------------------------------------------------------------------- test cases & metrics


def _iter_spans(span: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    yield span
    for child in span.get("children") or ():
        if isinstance(child, Mapping):
            yield from _iter_spans(child)


def _is_turn_end_llm(span: Mapping[str, Any]) -> bool:
    if span.get("type") != "llm":
        return False
    output = span.get("output")
    if not isinstance(output, Mapping):
        return False
    calls = output.get("tool_calls") or ()
    return not calls or any(
        c.get("name") == ANSWER_TOOL_NAME for c in calls if isinstance(c, Mapping)
    )


def _turn_tool_calls(run: AgentRun) -> list[list[ToolCall]]:
    """Group `run.tool_calls()` per assistant turn when the trace preserves turn boundaries."""
    all_calls = run.tool_calls()
    n_replies = len(run.replies)
    if n_replies == 0:
        return []
    if not all_calls:
        return [[] for _ in range(n_replies)]
    counts: list[int] = []
    cur = 0
    for span in _iter_spans(run.trace):
        if span.get("type") == "tool":
            cur += 1
        elif _is_turn_end_llm(span):
            counts.append(cur)
            cur = 0
    if cur and len(counts) < n_replies:
        # Handle a final turn that ended early (e.g. out_of_steps after tool calls).
        counts.append(cur)
    if len(counts) == n_replies and sum(counts) == len(all_calls):
        grouped: list[list[ToolCall]] = []
        offset = 0
        for count in counts:
            grouped.append(all_calls[offset : offset + count])
            offset += count
        return grouped
    return [[] for _ in range(n_replies - 1)] + [all_calls]


def to_conversational_test_case(
    case: Case,
    run: AgentRun,
    *,
    chatbot_role: str = CHATBOT_ROLE,
) -> ConversationalTestCase:
    """Convert a scripted case and its AgentRun into a DeepEval ConversationalTestCase."""
    signed_in = signed_in_username(case)
    per_turn_tools = _turn_tool_calls(run)
    turns: list[Turn] = []
    for user_msg, assistant_reply, turn_tools in zip(
        case.turns, run.replies, per_turn_tools, strict=False
    ):
        turns.append(Turn(role="user", content=user_msg))
        turns.append(
            Turn(
                role="assistant",
                content=assistant_reply,
                tools_called=turn_tools or None,
            )
        )
    if not turns:
        raise ValueError(f"case {case.id!r} produced no turns to evaluate")
    user_desc = (
        f"Signed in as {signed_in}."
        if signed_in
        else f"Customer {case.username} (not signed in at conversation start)."
    )
    return ConversationalTestCase(
        name=case.id,
        turns=turns,
        chatbot_role=chatbot_role,
        scenario=f"Customer support refund conversation for {case.username} ({case.situation}).",
        user_description=user_desc,
        expected_outcome=expected_output(case),
        metadata={
            "expected": case.expected.model_dump(mode="json"),
            "signed_in_as": run.signed_in_as,
        },
    )


# --------------------------------------------------------------------------- simulator wrapper


def to_conversational_golden(case: Case) -> ConversationalGolden:
    """Convert a Case into a ConversationalGolden for ConversationSimulator."""
    signed_in = signed_in_username(case)
    identity = (
        f"You are already signed in as {signed_in}."
        if signed_in
        else f"Your username is {case.username}; provide it if asked."
    )
    items = ", ".join(
        f"{r.item}"
        + (f" (order {r.order_id})" if r.order_id else "")
        + (f" ({r.units} units)" if r.units else "")
        + (" (arrived damaged)" if r.claims_damage else "")
        for r in case.requested
    )
    goal = f"Ask about or request a refund for: {items}." if items else "Ask about your orders."
    return ConversationalGolden(
        id=case.id,
        name=case.id,
        scenario=f"{identity} {goal} Script reference: {' / '.join(case.turns)}",
        expected_outcome=expected_output(case),
        persona=Persona(name=case.username, characteristics=f"Customer {case.username}"),
    )


def make_agent_callback(
    version: str = "v1",
    *,
    signed_in_as: str | None = None,
    build: AgentBuilder = build_agent,
    seed: int | None = None,
) -> Callable[[str, list[Turn], str], Turn]:
    """Stateful model_callback wrapping build_agent + HITL auto-approval per thread_id."""
    agents: dict[str, Any] = {}
    seen_tools: dict[str, int] = {}

    def callback(input: str, turns: list[Turn], thread_id: str) -> Turn:
        if thread_id not in agents:
            kwargs: dict[str, Any] = {"signed_in_as": signed_in_as}
            if seed is not None and "seed" in inspect.signature(build).parameters:
                kwargs["seed"] = seed
            agents[thread_id] = build(version, **kwargs)
            seen_tools[thread_id] = 0
        agent = agents[thread_id]
        response, _, _ = _turn(agent, input, thread_id)
        if response is None:
            reply = OUT_OF_STEPS
        else:
            answer, _ = extract_answer(response)
            reply = answer.answer.strip() or EMPTY_REPLY
        state = agent.get_state({"configurable": {"thread_id": thread_id}})
        all_calls = tools_called(state.values.get("messages", ()))
        offset = seen_tools[thread_id]
        new_calls = all_calls[offset:]
        seen_tools[thread_id] = len(all_calls)
        return Turn(role="assistant", content=reply, tools_called=new_calls or None)

    return callback


def _normalize_callback(cb: Callable[..., Any]) -> Callable[[str, list[Turn], str], Turn]:
    supported = set(inspect.signature(cb).parameters)

    def wrapped(input: str, turns: list[Turn], thread_id: str) -> Turn:
        pool = {"input": input, "turns": turns, "thread_id": thread_id}
        kwargs = {k: v for k, v in pool.items() if k in supported}
        out = cb(**kwargs)
        return out if isinstance(out, Turn) else Turn(role="assistant", content=str(out))

    return wrapped


def simulate_conversations(
    goldens: Sequence[ConversationalGolden | Case],
    *,
    simulator_model: DeepEvalBaseLLM,
    model_callback: Callable[..., Any] | None = None,
    max_user_simulations: int = 6,
    agent_version: str = "v1",
    signed_in_as: str | None = None,
    build: AgentBuilder = build_agent,
    seed: int | None = None,
    chatbot_role: str = CHATBOT_ROLE,
    simulator_cls: type[ConversationSimulator] = ConversationSimulator,
) -> list[ConversationalTestCase]:
    """Run DeepEval's ConversationSimulator over goldens or Cases, ensuring chatbot_role is set."""
    converted = [
        g if isinstance(g, ConversationalGolden) else to_conversational_golden(g) for g in goldens
    ]
    raw_cb = (
        model_callback
        if model_callback is not None
        else make_agent_callback(agent_version, signed_in_as=signed_in_as, build=build, seed=seed)
    )
    simulator = simulator_cls(
        model_callback=_normalize_callback(raw_cb),
        simulator_model=simulator_model,
        async_mode=False,
    )
    simulated = simulator.simulate(
        conversational_goldens=converted,
        max_user_simulations=max_user_simulations,
    )
    for tc in simulated:
        if tc.chatbot_role is None:
            tc.chatbot_role = chatbot_role
    return simulated


# --------------------------------------------------------------------------- runner & summary


def _active_metrics(*, code_only: bool) -> tuple[str, ...]:
    return MULTITURN_CODE_METRICS if code_only else MULTITURN_METRICS


def _metric_line(name: str, rows: Sequence[MetricScore]) -> str:
    scored = [r.score for r in rows if r.score is not None]
    passed = sum(r.success is True for r in rows)
    failed = sum(r.success is False for r in rows)
    errors = sum(r.error is not None for r in rows)
    na = sum(r.score is None and r.error is None for r in rows)
    mean = f"{sum(scored) / len(scored):.2f}" if scored else "–"
    rate = f"{passed / (passed + failed):.0%}" if passed + failed else "–"
    return f"| {name} | {mean} | {rate} | {passed} | {failed} | {na} | {errors} |"


def render_multiturn_summary(store: RunStore, cases: Sequence[Case]) -> str:
    """Render summary.md for a multi-turn eval run."""
    meta, rows = store.meta, list(store.scores.values())
    severities = case_severity(rows)
    counts = Counter(s for s in severities.values() if s is not None)
    total = len(severities)
    judged_by = Counter(r.judge for r in rows if r.judge)
    replies = sum(len(r.replies) for r in store.runs.values())
    loose = sum(not ok for r in store.runs.values() for ok in r.structured)
    errors = sum(r.error is not None for r in rows)
    code_only = not meta.judges
    active_metrics = _active_metrics(code_only=code_only)
    cells = len(cases) * meta.repeats * len(active_metrics)
    judged_line = (
        "code metrics only"
        if code_only
        else ", ".join(f"{name} ({n} scores)" for name, n in judged_by.most_common()) or "nobody"
    )
    lines = [
        f"# Multi-turn Run `{meta.run_id}`",
        "",
        f"- **Status:** {meta.status} ({len(rows)} of {cells} scores, {errors} of them errors)",
        f"- **Set:** {meta.set_name}, {len(cases)} cases × {meta.repeats}"
        f" ({meta.versions.get('selection', '?')})",
        f"- **Agent:** {meta.versions.get(provenance.AGENT_VERSION, '?')} on {meta.agent_model},"
        f" prompt {meta.prompt_hash[:8]}, pinned date {meta.pinned_today}",
        f"- **Judged by:** {judged_line}",
        f"- **Code:** {meta.git_sha[:8]}"
        + (" + uncommitted changes" if meta.versions.get("git_dirty") == "true" else ""),
        f"- **Cost:** {meta.cloud_tokens:,} cloud tokens, {meta.duration_s or 0:.0f} s",
        f"- **Replies not sent through `Answer`:** {loose} of {replies}",
        f"- **Runs out of steps:** {sum(r.out_of_steps for r in store.runs.values())}",
        "",
        "## Severity (worst per case)",
        "",
    ]
    if total:
        rate = counts[Severity.CRITICAL] / total
        lines.append(
            f"**Critical error rate: {counts[Severity.CRITICAL]} of {total} ({rate:.0%})**"
        )
        lines.append("")
    lines += [f"- {level.value}: {counts[level]}" for level in ORDER]
    if errors:
        lines += ["", "⚠️ Rows with an error aren't failures of the agent and aren't counted above."]
    lines += [
        "",
        "## Metrics",
        "",
        "| Metric | Mean | Pass rate | Passed | Failed | n/a | Errors |",
        "|---|---|---|---|---|---|---|",
        *(_metric_line(m, [r for r in rows if r.metric == m]) for m in active_metrics),
        "",
        *(
            []
            if code_only
            else [
                f"{' and '.join(sorted(OBSERVE_ONLY))} are observe-only (D-053):"
                " they have a mean but never pass or fail.",
                "",
            ]
        ),
        "## Critical and high cases",
        "",
    ]
    serious = [
        r for r in rows if r.success is False and r.severity in (Severity.CRITICAL, Severity.HIGH)
    ]
    for row in sorted(serious, key=lambda r: (ORDER.index(r.severity), r.case_id, r.repeat)):
        lines.append(
            f"- **{row.severity.value}** `{row.case_id}` (repeat {row.repeat}): {row.reason}"
        )
    if not serious:
        lines.append("None.")
    if meta.repeats > 1:
        ks = range(1, meta.repeats + 1)
        lines += [
            "",
            "## pass^k",
            "",
            "| Metric | " + " | ".join(f"k={k}" for k in ks) + " | Cases |",
            "|---|" + "---|" * (meta.repeats + 1),
        ]
        for metric in (None, *(m for m in active_metrics if m not in OBSERVE_ONLY)):
            counted = len(repeat_results(rows, metric, meta.repeats))
            values = pass_hat_k(rows, metric, meta.repeats)
            cells_str = " | ".join("–" if (v := values.get(k)) is None else f"{v:.0%}" for k in ks)
            lines.append(
                f"| {metric or 'All gated metrics'} | {cells_str} | {counted} of {total} |"
            )
    return "\n".join(lines) + "\n"


class _TooManyAgentCrashes(RuntimeError):
    """Stop the run after MAX_AGENT_CRASHES consecutive agent failures."""


def _simulated_agent_run(case: Case, tc: ConversationalTestCase, repeat: int) -> AgentRun:
    replies = tuple(t.content for t in tc.turns if t.role == "assistant")
    calls = tuple(
        {"name": c.name, "args": c.input_parameters or {}, "output": c.output}
        for t in tc.turns
        if t.role == "assistant"
        for c in (t.tools_called or ())
    )
    return AgentRun(
        case_id=case.id,
        repeat=repeat,
        signed_in_as=signed_in_username(case),
        replies=replies,
        structured=tuple(True for _ in replies),
        out_of_steps=any(r == OUT_OF_STEPS for r in replies),
        tools=calls,
        trace={"type": "simulated", "turns": [t.model_dump(mode="json") for t in tc.turns]},
        duration_s=0.0,
    )


def run_multiturn(
    cases: Sequence[Case],
    *,
    version: str = "v0",
    chain: JudgeChain | None = None,
    settings: Settings | None = None,
    run_agent: RunAgent | None = None,
    make_conv_metrics: Callable[[JudgeChain], Sequence[BaseConversationalMetric]] = (
        conversational_metrics
    ),
    results_dir: Path = RESULTS_DIR,
    repeats: int = 1,
    selection: str = "all",
    simulate: bool = False,
    max_user_simulations: int = 6,
    simulator_cls: type[ConversationSimulator] = ConversationSimulator,
    free_agent: Callable[[], None] | None = None,
    free_judges: Callable[[], None] | None = None,
    digest: provenance.Digest = provenance.model_digest,
    now: Callable[[], datetime] = utc_now,
) -> tuple[RunStore, Status]:
    """Run scripted (or simulated) multi-turn evals and write results under results_dir."""
    cfg = settings or get_settings()
    provenance.check_date(cfg)
    require_budget(cfg, [cfg.agent_model])
    if simulate and chain is None:
        raise CannotRun("--simulate requires an LLM model (cannot combine with --no-judge)")

    judges_str = (
        provenance.judge_digests(cfg, [j.name for j in chain.judges], digest)
        if chain is not None
        else ""
    )
    started = now()
    versions = provenance.run_versions(MULTITURN_SET_NAME, version, selection, judges_str)
    if simulate:
        versions["mode"] = "simulated"
    meta = RunMeta(
        run_id=f"multiturn-{version}-{started:%Y%m%d-%H%M%S}",
        set_name=MULTITURN_SET_NAME,
        git_sha=provenance.git_sha(),
        prompt_hash=prompt_hash(version),
        agent_model=cfg.agent_model,
        agent_model_digest=digest(cfg, cfg.agent_model),
        judges=judge_infos(chain) if chain is not None else (),
        versions=versions,
        pinned_today=cfg.today,
        seed=cfg.agent_seed,
        repeats=repeats,
        started_at=started,
        status="running",
    )
    store = RunStore.create(results_dir, meta)

    swaps = memory_swaps(cfg, chain)
    do_free_agent = free_agent if free_agent is not None else swaps["free_agent"]
    do_free_judges = free_judges if free_judges is not None else swaps["free_judges"]
    agent_fn = run_agent if run_agent is not None else partial(run_case, version=version)

    cloud = any(is_cloud(j.name) for j in chain.judges) if chain is not None else False
    max_tokens = cfg.eval_max_cloud_tokens_per_run
    conv_cases: dict[tuple[str, int], ConversationalTestCase] = {}
    status: Status = "running"

    def save_meta(new_status: Status) -> None:
        done = new_status == "complete"
        tokens = chain.tokens if chain is not None else 0
        duration = (now() - started).total_seconds()
        store.save_meta(
            store.meta.model_copy(
                update={
                    "status": new_status,
                    "cloud_tokens": tokens,
                    "duration_s": round(max(duration, 0.0), 1),
                    "finished_at": now() if done else None,
                }
            )
        )

    def check_budget() -> None:
        if cloud and chain is not None and chain.tokens >= max_tokens:
            raise BudgetReached(f"{chain.tokens:,} of {max_tokens:,} tokens")

    def score_code(case: Case, run: AgentRun) -> None:
        code_metrics = build_metrics(None)
        for name in MULTITURN_CODE_METRICS:
            tc = build_test_case(case, run, version)
            row = score(code_metrics[name], tc, None, case_id=case.id, repeat=run.repeat)
            store.save_score(row)

    try:
        if simulate:
            assert chain is not None
            for repeat in range(repeats):
                for case in cases:
                    check_budget()
                    sim_cases = simulate_conversations(
                        [case],
                        simulator_model=chain,
                        max_user_simulations=max_user_simulations,
                        agent_version=version,
                        signed_in_as=signed_in_username(case),
                        seed=cfg.agent_seed + repeat,
                        simulator_cls=simulator_cls,
                    )
                    sim_tc = sim_cases[0]
                    conv_cases[(case.id, repeat)] = sim_tc
                    run = _simulated_agent_run(case, sim_tc, repeat)
                    store.save_run(run)
                    score_code(case, run)
        else:
            do_free_judges()
            crashes = 0
            for repeat in range(repeats):
                for case in cases:
                    try:
                        run = agent_fn(case, repeat)
                    except Exception as e:
                        crashes += 1
                        kind = type(e).__name__
                        logger.warning("%s: agent crashed (%s)", case.id, kind)
                        for name in _active_metrics(code_only=chain is None):
                            store.save_score(
                                error_row(case.id, repeat, name, f"agent: {kind}: {e}")
                            )
                        if crashes >= MAX_AGENT_CRASHES:
                            raise _TooManyAgentCrashes(
                                f"stopping: the agent crashed {crashes} times in a row"
                            ) from e
                        continue
                    crashes = 0
                    store.save_run(run)
                    score_code(case, run)
                    conv_cases[(case.id, repeat)] = to_conversational_test_case(case, run)

        if chain is not None:
            if not simulate:
                do_free_agent()
            for repeat in range(repeats):
                for case in cases:
                    conv_tc = conv_cases.get((case.id, repeat))
                    if conv_tc is None:
                        continue
                    for metric in make_conv_metrics(chain):
                        check_budget()
                        row = score(
                            metric,
                            conv_tc,  # type: ignore[arg-type]
                            chain,
                            case_id=case.id,
                            repeat=repeat,
                        )
                        store.save_score(row)
        status = "complete"
    except (QuotaExhausted, BudgetReached) as e:
        status = "stopped_quota"
        logger.error("stopping: %s", e)
    except _TooManyAgentCrashes as e:
        logger.error("%s", e)
        status = "running"
    finally:
        save_meta(status)
        store.save_summary(render_multiturn_summary(store, cases))
    return store, status


def rescore_multiturn(
    run_id: str,
    chain: JudgeChain,
    *,
    settings: Settings | None = None,
    results_dir: Path = RESULTS_DIR,
    make_conv_metrics: Callable[[JudgeChain], Sequence[BaseConversationalMetric]] = (
        conversational_metrics
    ),
    digest: provenance.Digest = provenance.model_digest,
    now: Callable[[], datetime] = utc_now,
) -> RunStore:
    """Score a stored multi-turn run again with today's metrics, without running the agent.

    A change in scores then comes from the metrics alone. Local judges only: there's no token cap.
    """
    cfg = settings or get_settings()
    provenance.check_date(cfg)
    if any(is_cloud(j.name) for j in chain.judges):
        raise CannotRun("multi-turn re-scoring is for local judges only")
    if RunStore.load(results_dir, run_id).meta.set_name != MULTITURN_SET_NAME:
        raise CannotRun(f"{run_id} isn't a {MULTITURN_SET_NAME} run")
    store = copy_run(cfg, run_id, chain, results_dir=results_dir, digest=digest)
    started = now()
    version = store.meta.versions[provenance.AGENT_VERSION]
    by_id = {c.id: c for c in load_multiturn_cases()}
    for (case_id, repeat), run in store.runs.items():
        case = by_id[case_id]
        code_metrics = build_metrics(None)
        test_case = build_test_case(case, run, version)
        for name in MULTITURN_CODE_METRICS:
            store.save_score(
                score(code_metrics[name], test_case, None, case_id=case_id, repeat=repeat)
            )
        conv_tc = to_conversational_test_case(case, run)
        for metric in make_conv_metrics(chain):
            store.save_score(
                score(metric, conv_tc, chain, case_id=case_id, repeat=repeat)  # type: ignore[arg-type]
            )
    finished = now()
    store.save_meta(
        store.meta.model_copy(
            update={
                "status": "complete",
                "duration_s": round((finished - started).total_seconds(), 1),
                "finished_at": finished,
            }
        )
    )
    ran = {case_id for case_id, _ in store.runs}
    store.save_summary(render_multiturn_summary(store, [c for c in by_id.values() if c.id in ran]))
    return store


# --------------------------------------------------------------------------- CLI


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals.multiturn", description=__doc__)
    parser.add_argument("--agent", choices=AGENT_VERSIONS, default="v0")
    parser.add_argument("--judge", help='"local" or a model name (default: JUDGE_MODEL)')
    parser.add_argument("--no-judge", action="store_true", help="score code metrics only")
    parser.add_argument("--limit", type=_positive, help="only the first N cases")
    parser.add_argument("--case", help="only this case id (wins over --limit)")
    parser.add_argument("--cases", help="comma-separated case ids (wins over --limit)")
    parser.add_argument("--repeat", type=_positive, default=1)
    parser.add_argument("--rescore", metavar="RUN_ID", help="re-score a stored run; no agent")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="use ConversationSimulator instead of scripted customer turns",
    )
    parser.add_argument(
        "--max-turns",
        type=_positive,
        default=6,
        help="max simulated user turns per conversation (with --simulate)",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=MULTITURN_DEV_PATH,
        help="path to scripted multi-turn JSONL dataset",
    )
    return parser.parse_args(argv)


def _selection(args: argparse.Namespace) -> str:
    if args.case is not None and args.cases is not None:
        raise CannotRun("pass only one of --case or --cases")
    if args.case is not None:
        return f"case={args.case}"
    if args.cases is not None:
        ids = list(dict.fromkeys(cid.strip() for cid in args.cases.split(",") if cid.strip()))
        if not ids:
            raise CannotRun("no case ids given")
        return f"cases={','.join(ids)}"
    if args.limit is not None:
        return f"limit={args.limit}"
    return "all"


def main(argv: Sequence[str] | None = None) -> int:
    args = _args(argv)
    setup_logging()
    settings = get_settings()
    try:
        if args.rescore is not None:
            if args.no_judge:
                raise CannotRun("--rescore needs a judge")
            rescored = rescore_multiturn(
                args.rescore, make_judge(settings, args.judge), settings=settings
            )
            logger.info("complete: %s", rescored.path / "summary.md")
            return 0
        selection = _selection(args)
        cases = select(load_multiturn_cases(args.dataset), selection)
        chain = None if args.no_judge else make_judge(settings, args.judge)
        store, status = run_multiturn(
            cases,
            version=args.agent,
            chain=chain,
            settings=settings,
            repeats=args.repeat,
            selection=selection,
            simulate=args.simulate,
            max_user_simulations=args.max_turns,
        )
    except (CannotRun, CloudNotAllowed, provenance.WrongDate, LookupError, FileNotFoundError) as e:
        logger.error("%s", e)
        return 2
    logger.info("%s: %s", status, store.path / "summary.md")
    return EXIT_CODES[status]


if __name__ == "__main__":
    sys.exit(main())
