# AGENTS.md: RefundTrail rulebook (all tools)

Every AI tool working in this repo (Claude Code, Antigravity, OpenCode, anything else) follows this file. `CLAUDE.md` and `GEMINI.md` point here. If something here conflicts with a task card, **this file wins**; ask the coordinator.

## What this project is

**RefundTrail:** *evaluating and hardening a tool-using refund agent with 7 DeepEval metrics.*
- A LangChain v1 refund-support agent (local Ollama model) works on a realistic store's orders.
- It's evaluated with DeepEval (7 metrics, mostly LLM-judged, plus exact money checks from a code **oracle**), then improved based on the data.
- `v0` keeps the policy in the prompt; `v1` enforces it in code (policy engine, quote-only tickets, code checks, human approval). Final results: `README.md` and `docs/eval-card.md`.
- It started from a YouTube tutorial (`transcript.md`, private) and its reference repo. Our version fixes that repo's flaws; see `docs/reference-notes.md`.

## Where things are

| Path | What |
|---|---|
| `PLAN.md` | Phases, sittings, task list, milestones |
| `PROGRESS.md` | Latest state: read it first, always |
| `DECISIONS.md` | Every design, metric or threshold decision, with its reason |
| `tasks/BOARD.md` | Task status and owner. `tasks/T-*.md` = one task card each |
| `docs/store-policy.md` | The refund rules: the source of truth for the oracle |
| `docs/models.md` | Which models, settings, quota rules |
| `docs/runbooks/` | Step-by-step procedures (worker start, merge, evals, compare, review…) |
| `src/refundtrail/` | Agent package (config, clock, contracts, store data, policy, tools, prompts, agent, cli) |
| `evals/` | Datasets, oracle checks, metrics, runners. Results go in `evals/results/<run_id>/` |
| `learn/` | Toy metric examples for learning |
| `tests/` | pytest, **no LLM calls** |
| `app/` | Streamlit demo |

## Roles

- **Coordinator** (one long-lived Claude Code session): writes and assigns cards, owns `src/refundtrail/contracts.py`, merges task branches, runs full evals, and updates `BOARD.md`, `PROGRESS.md`, `DECISIONS.md` and the private `learn-concepts.md`.
- **Worker** (any tool, one card per session): does exactly one card in its own git worktree, then hands back. Start with `docs/runbooks/worker-start.md`.

## Worker protocol (summary)

1. Read: this file → `PROGRESS.md` → your card `tasks/T-XXX-*.md` → the files under the card's "Read first".
2. Work only in your worktree (`../refundtrail-wt/T-XXX`, branch `task/T-XXX`). **Edit only the files the card lists under "Owned files".** If you need another file changed, write that in the card's Handoff section; don't edit it.
3. Code against `contracts.py` as it is. Never change it; ask through the Handoff section.
4. Run the card's checks (at least `make verify`). Fix failures.
5. Fill in the card's **Handoff** section: what changed, check results, deviations, follow-ups, and **Concepts** (notes for learning; see below).
6. Commit on your task branch (conventional messages). **Don't merge, don't push, don't edit `BOARD.md`**; the coordinator does those.

## Commands (the same in every tool)

```
make help          list all commands
make setup         install deps (uv) + enable git hooks
make check-models  Ollama up? local + cloud models answering?
make verify        lint + tests (the gate for merging)
make test          pytest only
make eval-smoke    1 case, all metrics. Workers: JUDGE=local only
make eval          full dev-set run (coordinator only)
make compare A=<run_id> B=<run_id>
make task T=T-XXX  create a worktree + branch for a card (coordinator)
make review        milestone review diff for the Claude reviewer (milestones only)
make demo          Streamlit app
```
Always run Python through `make` or `uv run`, never bare `python`.

## Hard rules

**Secrets and private files**
- Never read, print or commit `.env`. Never ask the user to paste keys into chat.
- Never commit `transcript.md` or `learn-concepts.md` (private, gitignored). The git hook blocks them.

**Git**
- No `git push --force`, no `git reset --hard` on shared branches, and no deleting other people's files.
- Only the coordinator pushes, and only after the user approves.

**Agent tools**
- Never run tools with auto-approve flags (`agy --dangerously-skip-permissions`, OpenCode/Claude "yolo" modes).

**Dates**
- Evals and tests use the pinned date from `REFUNDTRAIL_TODAY` (default `2026-10-16`). Never the real date.

**Evaluation integrity**
- Never tune prompts or code against the **held-out** or **attack** sets; only against **dev**.
- Never loosen a metric or threshold without a dated entry in `DECISIONS.md`.
- Report real numbers, failures included.

**Shared resources** (one Mac, $0 budget)
- Workers run only `make eval-smoke JUDGE=local`, never full runs. Cloud models cost money and are refused while `EVAL_BUDGET_USD` is 0 (D-038); don't raise it without the user's OK.
- Eval runs take a lock (`scripts/with_lock.sh`), so only one runs at a time across all worktrees.
- Don't load extra large local models while an eval runs (check `ollama ps`).
- Long runs (over 2 min) go in the background, at low concurrency, because the user needs the Mac usable.

**Money logic**
- The refund decision must match `docs/store-policy.md` exactly. When in doubt, the policy doc wins, and you flag it in Handoff.

## Code conventions

- **Python and tooling:** Python 3.12, `uv`, `src/` layout (`refundtrail` package), `ruff` (lint + format), `pytest`.
- **Model names:** in docs, reports and replies, name a model in full: model, size and exact quant, e.g. "Qwen3.6-35B-A3B UD-IQ3_S (Unsloth GGUF, llama.cpp via Ollama)", never just "Qwen" or the Ollama tag. Tags are for commands and run IDs. List: `docs/models.md`.
- **Style:** type hints everywhere, small functions, `logging` not `print` (except in the CLI).
- **LangChain tools:** clear docstrings, since the LLM reads them; Pydantic models for arguments.
- **Tests:** pure, fast, deterministic. No network, no LLM. Use the pinned clock.
- **Commits:** `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`, `eval:` (eval results/config), `exp:` (experiments). One logical change per commit.
- **Comments:** explain *why*, not what. Match the surrounding code.

## Learning notes

The user is learning from this build. Every card has a **Concepts to document** list. In your Handoff, write a short note for each:
- what it is
- why we used it
- where it lives in the code
- one gotcha

The coordinator moves these into the private `learn-concepts.md` build log, which has theory, definitions and daily notes.
