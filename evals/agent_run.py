"""Run the agent once on a case and keep everything the metrics need."""

from __future__ import annotations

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
from refundtrail.agent import build_agent, extract_answer

# create_agent allows 9,999 steps, so a looping agent would hold the Mac for hours. A model call
# and its tool calls are two steps; a normal refund takes about ten.
MAX_STEPS = 50
OUT_OF_STEPS = "(no reply: the agent ran out of steps)"
EMPTY_REPLY = "(empty reply)"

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


def _traced(agent: Any, text: str, thread_id: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """One turn. Returns the agent's response (None when it ran out of steps) and the turn's trace.

    `drop` keeps DeepEval from sending the trace anywhere, whatever keys are configured.
    """
    trace = trace_manager.start_new_trace()
    trace.drop = True
    token = current_trace_context.set(trace)
    try:
        response = agent.invoke(
            {"messages": [{"role": "user", "content": text}]},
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
    agent = build(version, signed_in_as=signed_in)
    thread_id = str(uuid4())
    replies: list[str] = []
    structured: list[bool] = []
    traces: list[dict[str, Any]] = []
    out_of_steps = False
    started = time.perf_counter()
    for turn in case.turns:
        response, trace = _traced(agent, turn, thread_id)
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
        trace=_join(traces, case.turns[: len(replies)]),
        duration_s=round(duration, 2),
    )
