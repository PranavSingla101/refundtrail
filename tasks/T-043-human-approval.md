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
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
