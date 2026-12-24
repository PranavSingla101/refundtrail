# Models, settings and shared-resource rules

## Roles
| Role | Model | Where | Notes |
|---|---|---|---|
| **Agent** (the system under test) | Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`) | llama.cpp via local Ollama | MoE, about 3B active, ~41 tok/s, 14 GB |
| **Judge** (default, and `JUDGE=local`) | Gemma-4-26B-A4B-it UD-IQ4_XS (`gemma4-26b-iq4:latest`) | llama.cpp via local Ollama | $0, 14 GB, about 33 s per case. Different family from the agent. Controls and weak spots: D-038 |
| Cloud judges (off) | `gpt-oss:120b-cloud`, `gpt-oss:20b-cloud` | Ollama Cloud | Pay per token; refused while `EVAL_BUDGET_USD` is 0. T-003: 120b followed the JSON schema, 20b **ignores it** (our repair wrapper copes) |
| Reviewer (milestones) | Claude (`reviewer` subagent, Opus) | Claude Code | Read-only (D-030) |

The env vars in `.env.example` (`AGENT_MODEL`, `JUDGE_MODEL`, `JUDGE_FALLBACKS`, `OLLAMA_BASE_URL`, …) override all of these.

## Where the weights come from
| Our name | Hugging Face file | SHA-256 starts with |
|---|---|---|
| `qwen3.6-35b-iq3` | `unsloth/Qwen3.6-35B-A3B-GGUF` · `Qwen3.6-35B-A3B-UD-IQ3_S.gguf` | `66a3ca888ce13482` |
| `gemma4-26b-iq4` | `unsloth/gemma-4-26B-A4B-it-GGUF` · `gemma-4-26B-A4B-it-UD-IQ4_XS.gguf` | `babd1e389d386352` |

The hashes match the local files used in every run (checked 2026-12-25). The names aren't in Ollama's own library, so `ollama pull qwen3.6-35b-iq3` fails: use the README's commands. A copy pulled that way has the same weights but its own Ollama manifest, so its model digest can differ from the one in `meta.json`.

## Settings (confirmed in T-003, 2026-11-03; details and timings in `spikes/README.md`)
- **Agent:** `ChatOllama(model=..., reasoning=False, temperature=0, num_ctx=16384, seed=7)`. In langchain-ollama 1.1.0, **thinking off is `reasoning=False`** (it sends `think: false`). `create_agent(..., response_format=Answer)` uses **ToolStrategy** for Ollama (the `Answer` arrives as a final tool call named `Answer`; filter it out of `tools_called`).
- **Judge:** temperature 0, schema output, `options.num_ctx` 16384. DeepEval's stock `OllamaModel` is **not enough**; we wrap it (T-030) to:
  - send `think`: `"low"` for gpt-oss (it can't be switched off), `False` for Qwen
  - strip ```` ``` ```` fences, validate, and retry on invalid JSON (**`gpt-oss:20b-cloud` ignores the schema**; 120b follows it)
  - back off on 429s (DeepEval's Ollama retry policy only retries network errors)
- **Metrics:** pin `eval_mode="llm"` (DeepEval 4.3 has `hybrid`/`system_one` modes that call another model).
- **Concurrency:** `AsyncConfig(max_concurrent=1)` (one local model at a time).
- **Context size:** pin `num_ctx` 16384 on every call to local Qwen. Its Modelfile default is 65536, and a different size makes Ollama reload the model.

## Tested (2026-11-03)
- `qwen3.6-35b-iq3` with `think:false`: tool call `get_user_purchase_history(user="user123")` correct at 41 tok/s; schema JSON `{"score","reason"}` in about 1 s.
- `gpt-oss:20b-cloud`: the same tool call twice, and judge JSON, about 2 s each.
- `gpt-oss:120b-cloud`: schema JSON in about 1 s (`make check-models`).
- `agy -p "…" --model gemini-3.8-flash-low --mode plan`: answered in about 16 s.

## Cost rules ($0 budget, D-038)
- **Ollama Cloud isn't free** (pricing page read 2026-11-23: pay per token, no included usage). What an account without credits gets, and whether it's ever charged automatically, isn't documented: only the account page shows it.
- **No cloud model is called while `EVAL_BUDGET_USD` is 0**, agent or judge. The setting is a switch, not a meter: add a real dollar cap before any paid run.
- If cloud judges are ever turned on: they fall back only to another cloud judge, then stop (D-037; `make eval-resume`), and `EVAL_MAX_CLOUD_TOKENS_PER_RUN` caps the tokens. Every score records its judge.
- **Full runs go through the coordinator only, one at a time** (`scripts/with_lock.sh`), ideally while the user is away.
- **Workers** only use `JUDGE=local` smoke runs.

## Mac memory rules (32 GB, must stay usable)
- One 14 GB local model loaded at a time. Check `ollama ps` before evals. A run does all the agent work, unloads Qwen, then loads the Gemma judge (D-038).
- **Ollama loads a model once per context size.** The same `qwen3.6-35b-iq3` at `num_ctx` 16384 (agent) and 65536 (its Modelfile default) is two separate loads, or a reload each time the caller switches. Two loads are about 28 GB on a 32 GB Mac. So the rule below is about memory, not only speed.
- Don't use for this project: Muse Glimmer (10 tok/s), Qwen 3.8 27B (7–8 tok/s), Gemma 4 12B, or smaller local models (slower on the M5, worse at tools).

## Your tools (confirmed 2026-11-03, D-022)
All workers run in **Ghostty** terminals, each `cd`'d into its task worktree.
- **Claude Code:** coordinator + **every worker card** (D-029).
- **Antigravity (`agy`):** not used (D-029, D-030).
- **OpenCode:** not used (D-028).
