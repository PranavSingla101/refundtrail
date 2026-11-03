# Reference notes: the tutorial and its repo

- **Video:** "Build an AI Agent Evaluation System with DeepEval & LangChain" (AI Career Lab, about 2h53m). Private transcript in `transcript.md`; concept notes in `learn-concepts.md`.
- **Reference repo:** https://github.com/Mohamad-Hachem/LangChain_Agent_Evaluation_System. Clone it into a temp folder **outside** this repo when needed; never vendor it in.

## What we reuse
- The agent design: 4 tools, the `Answer(answer, conversation)` structured output, `InMemorySaver` + a `thread_id` per conversation, and a prompt with numbered guidelines.
- The eval design: goldens, 4 trace metrics via `CallbackHandler` + `evals_iterator`, 3 single-turn metrics via `LLMTestCase` + `evaluate`, and the combined runner that runs the agent once.
- The video's final fixes: no fake `user` argument on the date tool, an explicit unknown-user rule, expected tool args + `ToolCallParams.INPUT_PARAMETERS`, and ArgumentCorrectness as observe-only (`threshold=None`).

## Flaws in the reference (each fixed in our version)
| # | Flaw | Our fix (card) |
|---|---|---|
| 1 | Fixed Oct 2026 dates vs the real `date.today()`, so expectations go stale (as of 2026-11-03 the "eligible" pen is 31 days old) | Pinned clock `REFUNDTRAIL_TODAY` (T-010) |
| 2 | `issue_refund_ticket(user, refund_amount)` trusts whatever amount the LLM passes | The ticket recomputes from lines (T-041) |
| 3 | Policy enforced only by the prompt, so it's prompt-injectable | Code-enforced policy engine (T-041) + experiment (T-042) |
| 4 | Fake `user` arg on `get_today_date` to force ordering; penalised by ArgumentCorrectness | Removed; ordering comes from the policy engine (T-040) |
| 5 | `sys.path.insert` hacks across folders | `src/` package + `python -m` (T-000) |
| 6 | README says 8 goldens (the code has 7) and lists `streamlit_ui.py` / `evaluate_all.py`, which don't exist; the `main` entry point isn't implemented; `asyncio` is listed as a dependency | Accurate docs, real entry points (T-055) |
| 7 | 7 near-duplicate metric scripts | One runner with `--metric` + `run_all` (T-032) |
| 8 | Judge reasons sometimes factually wrong (plan quality ~40%) | The judge gets the facts in context; calibration against 30 human labels (T-030, T-052) |
| 9 | `calculate_right_refund` can raise on unknown input | Safe lookups + tests (T-011, T-013) |
| 10 | 7–8 hand-written cases only, and expected outputs that contradicted the task description | Oracle-generated dev / held-out / attack sets (T-020, T-021) |

## Video timestamps worth reading per card
| Topic | Timestamp |
|---|---|
| Setup, uv, .env | 0:05:02–0:09:00 |
| `models.py`, `init_chat_model` | 0:07:49–0:11:35 |
| Pydantic `Answer`, `PurchaseItem` | 0:11:35–0:17:10 |
| System prompt | 0:17:20–0:28:20 |
| Data + tools + debugging `.invoke` | 0:28:20–0:53:20 |
| `create_agent`, memory, chat loop | 0:53:30–1:08:50 |
| Dataset / goldens | 1:09:50–1:28:30 |
| Task completion | 1:28:40–1:48:20 |
| Step efficiency | 1:48:30–1:53:55 |
| Plan quality / adherence | 1:54:00–2:02:55 |
| Tool / argument correctness | 2:03:00–2:26:15 |
| GEval answer correctness | 2:26:15–2:32:20 |
| Combined runner | 2:32:20–2:38:30 |
| Data-driven fixes | 2:38:30–2:51:50 |
