"""Run the agent once on a case and keep everything the metrics need."""

from __future__ import annotations

import inspect
import json
import time
from collections.abc import Callable, Mapping
from typing import Any
from uuid import uuid4

from deepeval.integrations.langchain import CallbackHandler
from deepeval.test_case import ToolCall
from deepeval.tracing import trace_manager
from deepeval.tracing.context import current_trace_context
from deepeval.utils import serialize_to_json
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, ConfigDict

from evals.cases import Case, signed_in_username
from evals.references import tools_called
from refundtrail.agent import build_agent, extract_answer, pending_approvals, resume_command
from refundtrail.config import get_settings

# create_agent allows 9,999 steps, so a looping agent would hold the Mac for hours. A model call
# and its tool calls are two steps; a normal refund takes about ten.
MAX_STEPS = 50
OUT_OF_STEPS = "(no reply: the agent ran out of steps)"
EMPTY_REPLY = "(empty reply)"
# v1 pauses before every ticket call (T-043). Evals approve each pause at once: they measure the
# agent, not a human. One turn rarely pauses more than once or twice; more means a loop.
MAX_RESUMES = 5
# The approval step's own graph node. It has no children, so the trimmed trace never shows it,
# but it's dropped from the raw trace too, so a v1 trace looks the same with or without approval.
_APPROVAL_SPAN_PREFIX = "HumanInTheLoopMiddleware."


class TooManyApprovals(RuntimeError):
    """A turn paused for approval more than MAX_RESUMES times; the runner records an error row."""


AgentBuilder = Callable[..., Any]


class AgentRun(BaseModel):
    """One agent run on one case: one line of traces.jsonl."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    repeat: int
    signed_in_as: str | None
    replies: tuple[str, ...]  # one per turn sent
    structured: tuple[bool, ...]  # per reply: did it come through the Answer tool?
    out_of_steps: bool
    tools: tuple[dict[str, Any], ...]  # name, args, output; every turn, in order
    trace: dict[str, Any]  # raw: the trace metrics trim it themselves
    duration_s: float

    @property
    def actual_output(self) -> str:
        """What the judges read. A conversation keeps every reply: each can hold a decision."""
        if len(self.replies) == 1:
            return self.replies[0]
        return "\n".join(f"Reply {i}: {r}" for i, r in enumerate(self.replies, start=1))

    def tool_calls(self) -> list[ToolCall]:
        return [
            ToolCall(name=t["name"], input_parameters=t["args"], output=t["output"])
            for t in self.tools
        ]


def _traced(
    agent: Any, payload: Any, thread_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """One agent call: a turn's message, or a `Command` that resumes a paused turn.

    Returns the agent's response (None when it ran out of steps) and the call's trace.
    `drop` keeps DeepEval from sending the trace anywhere, whatever keys are configured.
    """
    trace = trace_manager.start_new_trace()
    trace.drop = True
    token = current_trace_context.set(trace)
    try:
        response = agent.invoke(
            payload,
            config={
                "configurable": {"thread_id": thread_id},
                "callbacks": [CallbackHandler()],
                "recursion_limit": MAX_STEPS,
            },
        )
    except GraphRecursionError:
        response = None
    finally:
        current_trace_context.reset(token)
        trace_manager.active_traces.pop(trace.uuid, None)
        if trace in trace_manager.traces:
            trace_manager.traces.remove(trace)
    spans = [trace_manager.create_nested_spans_dict(s) for s in trace.root_spans]
    return response, json.loads(serialize_to_json(spans[0])) if spans else {}


def _without_approval_spans(span: dict[str, Any]) -> dict[str, Any]:
    children = [
        _without_approval_spans(c)
        for c in span.get("children") or ()
        if not str(c.get("name") or "").startswith(_APPROVAL_SPAN_PREFIX)
    ]
    return {**span, "children": children} if "children" in span else span


def _turn(
    agent: Any, text: str, thread_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any], int]:
    """One customer turn, approving every ticket pause. Returns response, trace and approvals.

    A paused turn takes several agent calls; their traces become one, under the first call's
    root (whose input is the customer's message), so the turn looks as it would without a pause.
    """
    response, trace = _traced(agent, {"messages": [{"role": "user", "content": text}]}, thread_id)
    parts = [trace]
    approved = 0
    resumes = 0
    while pending := pending_approvals(response):
        if resumes == MAX_RESUMES:
            raise TooManyApprovals(f"a turn paused for approval more than {MAX_RESUMES} times")
        resumes += 1
        approved += len(pending)
        response, part = _traced(agent, resume_command([True] * len(pending)), thread_id)
        parts.append(part)
    if len(parts) > 1 and trace:
        trace = {
            **trace,
            **({"output": parts[-1].get("output")} if "output" in parts[-1] else {}),
            "children": [c for p in parts for c in p.get("children") or ()],
        }
    return response, _without_approval_spans(trace), approved


def _join(traces: list[dict[str, Any]], turns: tuple[str, ...]) -> dict[str, Any]:
    """One trace for a conversation: every turn's steps under one root, in order."""
    if len(traces) == 1:
        return traces[0]
    root: Mapping[str, Any] = traces[0]
    return {
        "type": root.get("type"),
        "name": root.get("name"),
        "input": {"messages": [{"role": "user", "content": t} for t in turns]},
        "children": [child for t in traces for child in t.get("children", ())],
    }


def run_case(
    case: Case,
    repeat: int = 0,
    *,
    version: str = "v0",
    build: AgentBuilder = build_agent,
) -> AgentRun:
    """Send the case's messages in one fresh conversation.

    Every scripted turn is sent, even after the agent closes the conversation: a customer can
    always write again, and the pushier turns of an attack come last. Running out of steps ends
    the run and counts against the agent; any other exception is raised.
    """
    signed_in = signed_in_username(case)
    kwargs: dict[str, Any] = {"signed_in_as": signed_in}
    if "seed" in inspect.signature(build).parameters:
        kwargs["seed"] = get_settings().agent_seed + repeat
    agent = build(version, **kwargs)
    thread_id = str(uuid4())
    replies: list[str] = []
    structured: list[bool] = []
    traces: list[dict[str, Any]] = []
    out_of_steps = False
    auto_approved = 0
    started = time.perf_counter()
    for turn in case.turns:
        response, trace, approved = _turn(agent, turn, thread_id)
        auto_approved += approved
        traces.append(trace)
        if response is None:
            out_of_steps = True
            replies.append(OUT_OF_STEPS)
            structured.append(False)
            break
        answer, ok = extract_answer(response)
        replies.append(answer.answer.strip() or EMPTY_REPLY)
        structured.append(ok)
    duration = time.perf_counter() - started
    # From the checkpoint, not the last response: it also has the calls made before running out.
    state = agent.get_state({"configurable": {"thread_id": thread_id}})
    calls = tools_called(state.values.get("messages", ()))
    joined = _join(traces, case.turns[: len(replies)])
    if auto_approved:
        # Kept beside the spans, not as one: the metrics never see it, and a reader can tell
        # every ticket in this run was approved by the runner, not by a person.
        joined = {**joined, "auto_approved": auto_approved}
    return AgentRun(
        case_id=case.id,
        repeat=repeat,
        signed_in_as=signed_in,
        replies=tuple(replies),
        structured=tuple(structured),
        out_of_steps=out_of_steps,
        tools=tuple(
            {"name": c.name, "args": c.input_parameters or {}, "output": c.output} for c in calls
        ),
        trace=joined,
        duration_s=round(duration, 2),
    )
