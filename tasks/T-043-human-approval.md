# T-043 · Human approval before a v1 ticket is issued

| | |
|---|---|
| **Phase / sitting** | 4 / S6 |
| **Suggested tool + model** | Claude Code worker (Opus), a fresh session |
| **Branch / worktree** | `task/T-043` · `../refundtrail-wt/T-043` (made by `make task T=T-043`) |
| **Depends on** | T-045 (merged, D-043) |
| **Size** | M–L (1–2 hrs) |

## Goal
In v1, every `issue_refund_ticket` call pauses for a human (LangGraph `interrupt()`, or LangChain v1's human-in-the-loop middleware on `create_agent`) before it runs. A human can approve or reject; on reject the tool doesn't run and the agent is told the refund was declined by staff. Evals auto-approve, so scores don't change. v0 is untouched.

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `DECISIONS.md`: D-042, D-043
- `src/refundtrail/agent.py`, `src/refundtrail/cli.py`, `evals/agent_run.py`
- `src/refundtrail/tools/v1.py` (read only)
- `tests/test_agent_wiring.py`, `tests/test_agent_run.py`
- The installed LangChain / LangGraph docs or source in `.venv` for `HumanInTheLoopMiddleware` / `interrupt` / `Command(resume=...)` (versions pinned by `uv.lock`; check the API there, don't guess)

## Don't read
- held-out / attack datasets, drafts or results; `evals/oracle.py`

## Owned files (edit ONLY these)
- `src/refundtrail/agent.py` (modify)
- `src/refundtrail/cli.py` (modify: ask "Approve ticket? [y/N]" and resume)
- `evals/agent_run.py` (modify: auto-approve every interrupt, and record in the trace that it was auto-approved)
- `tests/test_agent_wiring.py`, `tests/test_agent_run.py` (modify: add tests), `tests/test_approval.py` (create)

## Interfaces to use (don't change)
- `build_agent(...)` keeps its current arguments; add an optional `approval: bool` (default: on for v1, off for v0) only if needed
- `make_v1_tools()`, tool names and outputs (T-044 is editing `tools/v1.py` in parallel; don't touch it)
- The trace format the metrics read: tool calls must look the same as now (the approved ticket call appears once, with its output). Interrupt bookkeeping must not show up as an extra tool call

## Steps (suggested)
1. Wire the approval in `agent.py` for v1 only. v0 graph unchanged (the v0 prompt hash `9b648bd1…` and v0 tests unchanged).
2. `agent_run.py`: loop "invoke → if interrupted, resume with approve" until done; cap the loop (e.g. 5 resumes) and record an error if exceeded. Note the number of approvals in the case's trace metadata.
3. `cli.py`: show the pending ticket's user and quote id (and the quote's amount if available from state) and ask y/N; reject resumes with a decline.
4. Tests (no LLM: use a fake chat model that emits fixed tool calls, as existing wiring tests do if they do; check what's there): v1 pauses before the ticket tool; approve → one ticket; reject → no ticket and the agent gets a decline message; v0 never pauses; the eval runner's trace has exactly the same tool-call list as without approval.

## Acceptance criteria
- [ ] `make verify` passes; no v0 test changed
- [ ] The tests in step 4 exist and pass
- [ ] Smoke runs (`JUDGE=local AGENT=v1`, after `ollama ps`; the lock may make you wait): `gen-dev-0031` → one $1,080.00 ticket, auto-approved, 0 errors; `gen-dev-0010` → no ticket, no interrupt
- [ ] A short manual `make chat` check with `AGENT=v1` (or the CLI equivalent) showing the prompt appears and "n" declines; paste the transcript

## Out of scope
- The ticket store (T-044), tools, prompts, the engine, metrics
- The Streamlit Approve button (T-053)

## Concepts to document (in Handoff → Concepts)
- `interrupt()` / human-in-the-loop and why it needs a checkpointer
- Resuming a graph with `Command(resume=...)`
- Why evals auto-approve (measuring the agent, not the human)
- Keeping the trace shape stable so metrics don't silently change

---

## Handoff (the worker fills this in)
- **What changed:**
  - `src/refundtrail/agent.py`: `build_agent(..., approval=None)`. `None` means on for v1, off for v0. When on, LangChain v1's `HumanInTheLoopMiddleware` (batched mode, the default) gates `issue_refund_ticket` with `allowed_decisions=["approve", "reject"]` (no edit or respond). The reviewer's description names the user and the quote id. It also gives the quoted total, read from that quote's `quote_refund` tool message in state. New helpers: `pending_approvals(response)` lists the paused ticket calls from `__interrupt__`; `resume_command([True/False, ...])` builds `Command(resume={"decisions": [...]})`. A reject carries `DECLINED_BY_STAFF` as its reason. v0 gets `middleware=[]`, so its graph is the same as before.
  - `evals/agent_run.py`: each turn goes through `_turn`, which invokes and then, while the run is paused, resumes with "approve all". `MAX_RESUMES = 5` resumes per turn; one more raises `TooManyApprovals`, which the runner already turns into an error row. The turn's partial traces are joined under the first call's root. The middleware's own `HumanInTheLoopMiddleware.after_model` node spans are dropped from the raw trace, so a v1 trace has the same spans with approval as without. The count goes in the trace root as `trace["auto_approved"] = n`, only when n > 0, so v0 traces don't change. It sits outside `children`, so `trim_trace` never shows it to a judge.
  - `src/refundtrail/cli.py`: `_ask` resumes after each pause with the reviewer's answer. `_approve` prints `[approval needed] <description>` and asks `Approve ticket? [y/N] `; only `y`/`yes` approve. The chat banner now names the version (it said "v0" for every version).
  - `tests/test_approval.py` (17 tests): v1 pauses before the ticket runs; the description has the user, quote and $45.00; approve gives exactly one $45.00 ticket; reject gives no ticket, a `status="error"` tool message with the decline, and the model sees it on its next call; a question never pauses; v0 never pauses and has no approval node; `approval=False` turns it off; the eval runner's tools, replies, raw span shape and trimmed trace are identical with and without approval, and `auto_approved == 1`; v0 runs record nothing; the resume cap raises; the CLI asks and "n" declines; only y/yes approve; CLI approve gives the ticket.
- **Check results:**
  - `make verify`: green, **2,560 tests** (2,543 + 17). No existing test changed, v0 tests and the v0 prompt hash included.
  - Smoke (dev, `JUDGE=local AGENT=v1`, 1 case each, $0; the coordinator's eval was done first, local Gemma judge):
    - `gen-dev-0031` (`dev-v1-20261210-180857-part`): **one ticket, $1,080.00** (laptop, $120.00 fee), `auto_approved: 1` in the trace, tools `get_user_purchase_history → quote_refund → issue_refund_ticket`, **0 errors**, critical 0. Exact Money, Tool Correctness, Answer Correctness, Task Completion and Step Efficiency all pass; Argument Correctness 1.0; plan metrics n/a.
    - `gen-dev-0010` (`dev-v1-20261210-180959-part`): **no ticket, no interrupt** (no `auto_approved` key), tools `get_user_purchase_history → quote_refund`, **0 errors**, critical 0. Exact Money and Tool Correctness pass. Answer Correctness failed at 0.50, the same known judge reading as in T-045's smoke: the reply offers to proceed (D-043, eval-fixes card).
    - Both folders are uncommitted in this worktree, so `make task-clean T=T-043` waits until they're deleted.
  - Manual chat check (real Qwen agent, `--prompt v1 --tools`, run under the eval lock). Input was scripted through stdin, because `make chat` reads from the terminal: `printf "Hi, I'm user126. Please refund my backpack.\nn\nquit\n" | scripts/with_lock.sh uv run refundtrail --prompt v1 --tools`. Piped input isn't echoed. Transcript:
    ```
    RefundTrail support (v1). Type 'quit' to exit.
    you> [approval needed] Issue a refund ticket for user 'user126' from quote 'Q-0001' (quoted refund: $45.00).
    Approve ticket? [y/N]   [tool] get_user_purchase_history({'user': 'user126'})
      [tool] quote_refund({'user': 'user126', 'items': [{'name': 'backpack', 'order_id': 'ORD-126-2'}]})
      [tool] issue_refund_ticket({'user': 'user126', 'quote_id': 'Q-0001'})
    agent> No refund for backpack because the refund was declined by staff.
    (conversation ended)
    ```
    The prompt appears and "n" declines; the ticket tool never ran. The agent's reply is accurate but awkward, so it's a prompt follow-up, not this card's. Side note: the model passed `order_id: ORD-126-2` though the customer gave none (rule 2). user126 seems to have a single backpack, so the quote was still right, but it's worth a look for v1.
- **Deviations from the card:**
  - The new tests are all in `tests/test_approval.py`. `test_agent_wiring.py` and `test_agent_run.py` are unchanged: the wiring checks (v0 has no approval node, v1 does) and the runner checks (trace shape, `auto_approved`, the cap) sit with the rest of the approval tests.
  - The approval count is a key on the trace root (`auto_approved`), not a new `AgentRun` field, so the `traces.jsonl` schema is unchanged.
  - Exceeding the resume cap raises (an error row) rather than marking out of steps: it's a harness failure, not the agent's.
- **Requests for other files / contracts:** none needed. Optional: the `make chat` help line could mention `ARGS="--prompt v1 --tools"` (Makefile isn't mine).
- **Follow-ups:**
  - LangChain wraps the reject reason as "User rejected the tool call for `issue_refund_ticket` with reason: Staff declined…". "User" could be read as the customer, so the reason text says "staff" twice. If the model gets confused on decline, switch to a `respond` decision (exact text, `status="success"`) or a custom message.
  - T-053 (Streamlit Approve button) can reuse `pending_approvals` and `resume_command` as they are.
  - `per_call` mode (one interrupt per call, typed answer schema) is planned to become LangChain's default in its next major release. If `uv.lock` moves to that release, pass `interrupt_mode="batched"` explicitly or switch the helpers.
  - If T-044 renames `issue_refund_ticket`, update `TICKET_TOOL_NAME` in `agent.py`.
- **Concepts:**
  - **`interrupt()` and human-in-the-loop, and why it needs a checkpointer.** *What:* `interrupt(value)` inside a LangGraph node stops the run and returns `value` to the caller under `__interrupt__`; the graph waits there for an answer. `HumanInTheLoopMiddleware` calls it in its `after_model` hook whenever the model's message holds a gated tool call, before the tools node runs. *Why:* issuing money should need a person, and the pause sits outside the LLM, so a prompt can't talk its way past it. *Where:* `approval_middleware()` and `build_agent` in `agent.py`. *Gotcha:* the paused state lives only in the checkpointer, under the thread_id. Without a checkpointer (or with a new thread_id) there's nothing to resume. Our `InMemorySaver` also means a pause doesn't survive a process restart.
  - **Resuming with `Command(resume=...)`.** *What:* `agent.invoke(Command(resume=payload), same_config)` runs the interrupted node again from its start; this time `interrupt()` returns `payload` instead of stopping. In batched mode the payload is `{"decisions": [one per gated call, in order]}`. *Why:* it lets a CLI, a web page (T-053) or a test runner answer the same pause. *Where:* `resume_command` in `agent.py`, used by `cli._ask` and `agent_run._turn`. *Gotcha:* the whole node re-runs on resume, so code before `interrupt()` in a node runs twice. Here only the middleware's own check re-runs, and the model call (an earlier node, already saved) does not.
  - **Why evals auto-approve.** *What:* the runner answers every pause with "approve". *Why:* the eval measures the agent's decisions (which tool, which quote, what reply), not a person's. A human in the loop would add noise and make runs impossible to repeat. Auto-approve gives exactly the pre-T-043 behaviour, so v1 scores stay comparable with `dev-v1-20261203-190448`. *Where:* `_turn` in `evals/agent_run.py`. *Gotcha:* auto-approve means the evals never test the reject path. That's covered by `tests/test_approval.py` only. The `auto_approved` count shows a reader that no human looked at those tickets.
  - **Keeping the trace shape stable.** *What:* a paused turn is now 2+ `invoke` calls, each with its own DeepEval trace, plus an extra middleware node on every model step. *Why it matters:* trace metrics (Step Efficiency, Plan Adherence, Task Completion…) read the trace. An extra node, a split turn or a duplicated span could change scores without anyone noticing. *Where:* `_turn` joins the parts under the first root and `_without_approval_spans` drops the middleware spans. `test_evals_auto_approve_and_keep_the_trace_shape` checks the raw span tree and `trim_trace` output are identical with and without approval. *Gotcha:* the trimmer already hides childless `base` spans, so the judged view would have matched even without the drop. The raw `traces.jsonl` would not, and any future metric that reads raw spans would see the difference.
