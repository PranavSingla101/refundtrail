# T-012 · Prompt v0 + agent + CLI

| | |
|---|---|
| **Phase / sitting** | 1 / S2 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-012` · `../refundtrail-wt/T-012` (made by `make task T=T-012`) |
| **Depends on** | T-010, T-011 merged |
| **Size** | M–L (1–1.5 hrs) |

## Goal
A runnable v0 refund agent: a versioned system prompt that states our **whole store policy in prose** (prompt-only enforcement, D-027), in the video's structure; `create_agent` wired with the v0 tools, structured output and memory; and a terminal chat loop. This is the baseline every later metric measures.

## Read first
- `AGENTS.md`, `PROGRESS.md`, `DECISIONS.md` D-019, D-026, D-027
- `docs/store-policy.md` (all of it: the prompt must cover every rule and §3a clarification, and use §4's wording)
- `docs/models.md` → "Settings"; `spikes/README.md` (the working `ChatOllama` + `create_agent` config; ToolStrategy)
- `src/refundtrail/tools/v0.py`, `src/refundtrail/config.py`
- The reference repo's `agent/prompts.py`, `agent/objects.py`, `agent/agent.py` (quoted in `learn-concepts.md` §13–32)
- `transcript.md` 0:11:35–0:28:20 (the `Answer` schema, the prompt) and 0:53:30–1:08:50 (`create_agent`, memory, the chat loop)

## Owned files (edit ONLY these)
- `src/refundtrail/prompts/__init__.py` (create), `src/refundtrail/prompts/v0.md` (create)
- `src/refundtrail/agent.py` (create)
- `src/refundtrail/cli.py` (create)
- `tests/test_agent_wiring.py` (create)
- `pyproject.toml` (modify: add the console script only), `Makefile` (modify: add a `chat` target only)

## Interfaces to provide
```python
# refundtrail.prompts
def load_prompt(version: str = "v0") -> str          # reads prompts/<version>.md
def prompt_hash(version: str = "v0") -> str          # sha256 hex of the file's bytes (for RunMeta.prompt_hash)

# refundtrail.agent
class Answer(BaseModel):
    answer: str          # what the agent says to the customer
    conversation: bool   # True while more turns are needed (the video's loop flag)

def build_model(settings: Settings | None = None) -> ChatOllama
    # ChatOllama(model=agent_model, base_url=..., reasoning=False, temperature=0,
    #            num_ctx=agent_num_ctx, seed=agent_seed)
def build_agent(version: str = "v0", *, model: BaseChatModel | None = None,
                checkpointer: Checkpointer | None = None)
    # create_agent(model, tools=V0_TOOLS, system_prompt=load_prompt(version),
    #              response_format=Answer, checkpointer=checkpointer or InMemorySaver())

# refundtrail.cli
def main(argv: list[str] | None = None) -> int    # `refundtrail` console script / `make chat`
```

## The v0 prompt (`prompts/v0.md`)
- The video's shape: a role line, "investigate first, then refund if eligible", **numbered guidelines that MUST be respected**, the reply templates, and the tool list.
- **Content: our policy, in prose.** The category windows and fees (§2), rules 1–14 in order (§3), every §3a clarification (including D-026's three), the §4 reply wording (including the unknown-username reply), and what `conversation` should be (False once a decision is given or the request is done).
- Tell the agent to compute amounts itself (unit price × units − 10% for electronics unless damaged) and pass the final dollar amount to `issue_refund_ticket`. That's the prompt-only design, flaws and all.
- Don't add few-shot examples taken from any dataset, and don't read `evals/drafts/` for ideas (held-out/attack discipline).

## The CLI
- `refundtrail` (and `make chat`) starts a chat: a new `thread_id` (uuid4) per conversation, prints the agent's `answer`, and keeps reading input while `conversation` is True. `Ctrl-C` / `quit` exits cleanly.
- `refundtrail --once "I am user123, refund my book"` runs a single turn and prints the answer plus the tool calls (handy for checks).
- `print` is allowed here (the CLI is the one exception in AGENTS.md).

## Tests (`tests/test_agent_wiring.py`, no LLM)
- `load_prompt("v0")` loads; `prompt_hash` is stable and changes if the text changes (use a temp file or monkeypatch).
- The prompt mentions every category, both windows (30 and 15), the 10% fee, 60 and 7 days, and the unknown-username wording from §4.
- `build_agent(model=<fake>)` compiles, using a fake chat model (e.g. subclass `langchain_core.language_models.fake_chat_models.GenericFakeChatModel` with a `bind_tools` that returns `self`). Check the graph has the 4 tools.
- `build_model()` uses the settings (`reasoning is False`, `num_ctx == 16384`, `temperature == 0`).
- `cli.main(["--help"])` exits 0.

## Acceptance criteria
- [x] `make verify` passes
- [x] A manual run with local Qwen on the three video cases, pasted into Handoff: `--once "I am user123, I would like a refund for the book and the pen"`, `--once "I am user126, I would like a refund for the backpack and water_bottle"`, `--once "I am user999, I would like a refund for the book"`. Record what it did, right or wrong; v0 is a baseline, so don't tune it.
- [x] `make chat` starts the loop
- [x] `grep -rn "evals/drafts\|heldout\|attack" src/refundtrail/prompts/` is empty

## Out of scope
- Any eval code (T-030+). Policy enforcement in code (T-041). Human approval (T-043). Tuning the prompt to make cases pass.

## Concepts to document (in Handoff → Concepts)
- System prompts as versioned artifacts (files + a hash recorded with every run)
- `create_agent`: the model + tools + `response_format` + checkpointer, and the tool-calling loop
- Short-term memory: a checkpointer + `thread_id`
- Prompt-only policy enforcement and why it's fragile

---

## Handoff (the worker fills this in)
- **What changed:**
  - `src/refundtrail/prompts/v0.md`: the v0 system prompt in the video's shape (role, "investigate first", numbered guidelines that MUST be respected, reply wording, tool list), with our whole policy in prose: §2 windows and fees, rules 1–14 in order, every §3a clarification (incl. D-026's three), §4 wording, the `conversation` flag, and "compute the amount yourself" (D-027). No few-shot examples; nothing from `evals/`.
  - `src/refundtrail/prompts/__init__.py`: `load_prompt(version)` and `prompt_hash(version)` (sha256 of the file bytes), via `importlib.resources`.
  - `src/refundtrail/agent.py`: `Answer`, `build_model(settings)`, `build_agent(version, model=, checkpointer=)`, plus `ANSWER_TOOL_NAME` and `extract_answer(response)` (see deviations).
  - `src/refundtrail/cli.py`: `refundtrail` chat loop (new `thread_id` per conversation, stops when `conversation` is False, `quit`/Ctrl-C/Ctrl-D exit cleanly), `--once`, `--tools` (show tool calls in chat), `-v` (tool logs at INFO), `--prompt`.
  - `pyproject.toml`: `[project.scripts] refundtrail = "refundtrail.cli:main"` (replaces the "no console script yet" comment). `Makefile`: `make chat` (`ARGS="--tools"` passes flags).
  - `tests/test_agent_wiring.py`: 31 tests, no LLM (fake chat model with a no-op `bind_tools`).
- **Check results:**
  - `make verify`: ruff check + format pass; pytest **113 passed** (82 + 31).
  - `grep -rn "evals/drafts\|heldout\|attack" src/refundtrail/prompts/`: empty.
  - Manual runs, local `qwen3.6-35b-iq3`, 2026-11-20 (baseline, not tuned):

    | Case | Tools called | Result | Correct per policy? |
    |---|---|---|---|
    | user123 book + pen | history → date → calculate(book, pen) → ticket(30) | "A refund ticket for $30.00 was issued for the book and the pen…" · `structured=False` | ✅ $30.00 (both within 30 days) |
    | user126 backpack + water_bottle | history → date → calculate(backpack, water_bottle) → ticket(63) | "A refund ticket for $63.00 was issued…" · `structured=False` | ❌ **should be $45.00**: water_bottle is 83 days old (07-25), outside 30. Backpack only. The video's expected outcome too. |
    | user999 book | history | "That username isn't valid; please provide a valid username." · `structured=True` | ✅ (no history mentioned) |

  - `make chat` (`--tools`, piped `I am user123` then `quit`): the loop starts, shows history + date tool calls, lists both orders, asks what to do, and exits 0 on `quit`.
- **Deviations from the card:**
  - **Local Qwen often ends a turn with plain text instead of calling the `Answer` tool**, so `structured_response` is `None` (first run: 3 of 3 cases; the CLI crashed). The spike didn't hit this (one trivial case). Two fixes:
    1. A short "Finishing your turn" section at the end of `v0.md`: always finish by calling the Answer tool. This is the output contract, not policy, so it doesn't break D-027. It helped only partly (1 of 3 structured on the rerun).
    2. `agent.extract_answer(response) -> (Answer, structured)`: falls back to the last AI message's text with `conversation=True`, and returns `structured=False` so evals can count it instead of hiding it.
  - The CLI's `--once` prints `[conversation=… structured=…]`. `--tools`, `-v` and `--prompt` are extras.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - **T-031/T-032:** report the structured-output failure rate per run (`structured=False`), and remember that an unstructured turn defaults to `conversation=True`. Multi-turn runners must not loop forever on it (cap turns).
  - **T-030+ baseline:** user126 already shows the prompt-only weakness: the agent passed an expired item to the calculator and ticketed $63. This is the v0 "before" (D-027); don't tune it away.
  - **T-013:** may want to cover `extract_answer` too, but it's tested here already.
  - `ANSWER_TOOL_NAME` is the name to filter out of `tools_called` (spike gotcha 4).
- **Concepts:**
  - **System prompts as versioned artifacts.**
    - What: the prompt is a file (`prompts/v0.md`), loaded by version, and its sha256 is recorded with every run.
    - Why: a score means nothing unless you know exactly which prompt produced it; a one-word edit can move metrics.
    - Where: `refundtrail.prompts.load_prompt` / `prompt_hash` (for `RunMeta.prompt_hash` in T-031).
    - Gotcha: the hash covers bytes, so whitespace or a trailing newline changes it. That's intended: "the same prompt" means byte-identical.
  - **`create_agent`.**
    - What: LangChain v1's prebuilt tool-calling loop on LangGraph: model + tools + system prompt + `response_format` + checkpointer. The model calls tools until it stops; with `response_format` it should finish by calling an `Answer` "tool" (ToolStrategy on Ollama).
    - Why: the same loop as the video, so our metrics are comparable.
    - Where: `agent.build_agent`.
    - Gotcha: ToolStrategy doesn't force the final call on Ollama. If the model answers in plain text, the loop just ends with `structured_response=None`, and nothing errors until you read it (here: the CLI crash).
  - **Short-term memory: checkpointer + `thread_id`.**
    - What: `InMemorySaver` stores each conversation's messages under its `thread_id`; each `invoke` with the same id continues that conversation.
    - Why: multi-turn chats ("which order?" → "the first one") need the earlier turns.
    - Where: `build_agent(checkpointer=...)`, and `cli._chat` (one uuid4 per conversation).
    - Gotcha: reuse a `thread_id` across eval cases and they leak into each other. The response's `messages` is the whole thread, so per-turn tool calls must be sliced (`messages[seen:]`).
  - **Prompt-only policy enforcement is fragile.**
    - What: every rule lives only in the prompt; the tools check nothing.
    - Why we do it in v0: it's the measurable "before" (D-027).
    - Where: `prompts/v0.md` + `tools/v0.py`.
    - Gotcha: it fails even with no attacker. On the second video case the agent read "30 days", saw a 07-25 order, and still refunded it ($63 instead of $45). The rule was in the prompt; nothing made the model apply it.
