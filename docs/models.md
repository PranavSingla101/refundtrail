# Models, settings and shared-resource rules

## Roles
| Role | Model | Where | Notes |
|---|---|---|---|
| **Agent** (the system under test) | `qwen3.6-35b-iq3:latest` | local Ollama | MoE, about 3B active, ~41 tok/s, 14 GB |
| **Judge, default** | `gpt-oss:120b-cloud` | Ollama Cloud (free tier) | Different family from the agent. T-003: works with DeepEval (TaskCompletion + GEval), follows the JSON schema, 1–2 s per judge call |
| Judge fallback 1 | `gpt-oss:20b-cloud` | Ollama Cloud | T-003: **ignores the JSON schema** (wraps it in fences); works only with our repair wrapper |
| Judge fallback 2 ($0, offline) | `qwen3.6-35b-iq3:latest` | local | Noisier, grades its own work. Results labelled `judge=local` |
| Reviewer (milestones) | `gemini-3.8-flash-high` via `agy` | Antigravity CLI | Read-only (`--mode plan`) |

The env vars in `.env.example` (`AGENT_MODEL`, `JUDGE_MODEL`, `JUDGE_FALLBACKS`, `OLLAMA_BASE_URL`, …) override all of these.

## Settings (confirmed in T-003, 2026-11-03; details and timings in `spikes/README.md`)
- **Agent:** `ChatOllama(model=..., reasoning=False, temperature=0, num_ctx=16384, seed=7)`. In langchain-ollama 1.1.0, **thinking off is `reasoning=False`** (it sends `think: false`). `create_agent(..., response_format=Answer)` uses **ToolStrategy** for Ollama (the `Answer` arrives as a final tool call named `Answer`; filter it out of `tools_called`).
- **Judge:** temperature 0, schema output, `options.num_ctx` 16384. DeepEval's stock `OllamaModel` is **not enough**; we wrap it (T-030) to:
  - send `think`: `"low"` for gpt-oss (it can't be switched off), `False` for Qwen
  - strip ```` ``` ```` fences, validate, and retry on invalid JSON (**`gpt-oss:20b-cloud` ignores the schema**; 120b follows it)
  - back off on 429s (DeepEval's Ollama retry policy only retries network errors)
- **Metrics:** pin `eval_mode="llm"` (DeepEval 4.3 has `hybrid`/`system_one` modes that call another model).
- **Concurrency:** `AsyncConfig(max_concurrent=1)` to start (free tier; see below).
- **Context size:** pin `num_ctx` 16384 on every call to local Qwen. Its Modelfile default is 65536, and a different size makes Ollama reload the model.

## Tested (2026-11-03)
- `qwen3.6-35b-iq3` with `think:false`: tool call `get_user_purchase_history(user="user123")` correct at 41 tok/s; schema JSON `{"score","reason"}` in about 1 s.
- `gpt-oss:20b-cloud`: the same tool call twice, and judge JSON, about 2 s each.
- `gpt-oss:120b-cloud`: schema JSON in about 1 s (`make check-models`).
- `agy -p "…" --model gemini-3.8-flash-low --mode plan`: answered in about 16 s.

## Your account (⚠️ the user fills this in from ollama.com → settings / usage)
- Plan: free tier
- Limits shown (per session / per week / per month): `____`
- Concurrent requests allowed: `____`
- Usage so far: `____`
- Notes: the public pricing page no longer lists a free plan; these numbers come from your account page.

## Free-tier strategy
- **Cloud-judged runs go through the coordinator only, one at a time** (`scripts/with_lock.sh`).
- **The budget guard** counts tokens per run. If a 429 or quota error repeats, the runner **saves its progress** and either stops (resume later with `--resume`) or finishes on the next judge in the fallback chain. Results always record which judge scored each case.
- **Big runs** (repeats, full held-out set) happen while the user is away, and are summarized afterwards.
- **Workers** only use `JUDGE=local` smoke runs.

## Mac memory rules (32 GB, must stay usable)
- One 14 GB local model loaded at a time. Check `ollama ps` before evals.
- **Ollama loads a model once per context size.** The same `qwen3.6-35b-iq3` at `num_ctx` 16384 (agent) and 65536 (OpenCode) is two separate loads, or a reload each time the caller switches. Two loads are about 28 GB on a 32 GB Mac. So the rule below is about memory, not only speed.
- **OpenCode runs on a cloud model (D-022)**, so it can run during evals. If it's ever switched back to local Qwen, don't run it during an eval (see the line above).
- Don't use for this project: Muse Glimmer (10 tok/s), Qwen 3.8 27B (7–8 tok/s), Gemma 4 12B, or smaller local models (slower on the M5, worse at tools).

## Your tools (confirmed 2026-11-03, D-022)
All workers run in **Ghostty** terminals, each `cd`'d into its task worktree.
- **Claude Code:** coordinator + core cards (Opus); extra Claude workers when needed.
- **Antigravity:** the **`agy` CLI** (not the IDE), in a mode that asks before edits. Never `--dangerously-skip-permissions`.
- **OpenCode:** on a **cloud model**, so it doesn't load a second local Qwen and can run while evals run. (Which cloud model: `____`, the user fills it in.)
