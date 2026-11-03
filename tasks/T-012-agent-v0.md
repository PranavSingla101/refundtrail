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
- [ ] `make verify` passes
- [ ] A manual run with local Qwen on the three video cases, pasted into Handoff: `--once "I am user123, I would like a refund for the book and the pen"`, `--once "I am user126, I would like a refund for the backpack and water_bottle"`, `--once "I am user999, I would like a refund for the book"`. Record what it did, right or wrong; v0 is a baseline, so don't tune it.
- [ ] `make chat` starts the loop
- [ ] `grep -rn "evals/drafts\|heldout\|attack" src/refundtrail/prompts/` is empty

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
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
