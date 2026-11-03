# T-010 · Config + pinned clock + tests

| | |
|---|---|
| **Phase / sitting** | 1 / S2 |
| **Suggested tool + model** | Claude Code (Sonnet or Opus), a worker session in Ghostty |
| **Branch / worktree** | `task/T-010` · `../refundtrail-wt/T-010` (made by `make task T=T-010`) |
| **Depends on** | T-000, T-002 merged |
| **Size** | S (under 30 min) |

## Goal
One place that reads settings from the environment (`config.py`) and one place that knows what "today" is (`clock.py`), always the pinned eval date, never the real clock. Every later card gets model names, the base URL and today's date from here.

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `.env.example` (every variable and its default)
- `docs/models.md` → "Settings" (the agent's `num_ctx`, seed, thinking off)
- `docs/store-policy.md` §1 (Today, Age of a line)
- `docs/reference-notes.md` flaw #1 (why the real clock is banned)

## Owned files (edit ONLY these)
- `src/refundtrail/config.py` (create)
- `src/refundtrail/clock.py` (create)
- `tests/conftest.py` (create)
- `tests/test_config_clock.py` (create)

## Interfaces to provide (later cards depend on these exact names)
```python
# refundtrail.config
class Settings(BaseModel):            # pydantic, frozen
    ollama_base_url: str              # OLLAMA_BASE_URL, default "http://localhost:11434"
    agent_model: str                  # AGENT_MODEL, default "qwen3.6-35b-iq3:latest"
    agent_num_ctx: int                # AGENT_NUM_CTX, default 16384
    agent_seed: int                   # AGENT_SEED, default 7
    judge_model: str                  # JUDGE_MODEL, default "gpt-oss:120b-cloud"
    judge_fallbacks: tuple[str, ...]  # JUDGE_FALLBACKS, comma-separated, default ("gpt-oss:20b-cloud", "qwen3.6-35b-iq3:latest")
    judge_max_concurrent: int         # JUDGE_MAX_CONCURRENT, default 1 (>= 1)
    today: date                       # REFUNDTRAIL_TODAY (YYYY-MM-DD), default 2026-10-16
    eval_max_cloud_tokens_per_run: int  # EVAL_MAX_CLOUD_TOKENS_PER_RUN, default 2_000_000
    eval_budget_usd: float            # EVAL_BUDGET_USD, default 0

def load_settings(env: Mapping[str, str]) -> Settings   # pure: reads only `env`
def get_settings() -> Settings  # load_dotenv(override=False), then load_settings(os.environ); cached

# refundtrail.clock
def today() -> date                                       # get_settings().today, never date.today()
def age_days(order_date: date, *, on: date | None = None) -> int   # (on or today()) - order_date, in days; may be negative
```
- `get_settings()` is cached (`functools.cache`). Expose `get_settings.cache_clear` for tests.
- Bad values (a non-date `REFUNDTRAIL_TODAY`, a non-integer `AGENT_NUM_CTX`, `JUDGE_MAX_CONCURRENT=0`) raise a clear `ValueError` naming the variable.
- Blank strings count as unset (so `JUDGE_FALLBACKS=` gives the default, not an empty tuple; strip spaces around commas).

## Steps (suggested)
1. `config.py`: the `Settings` model, `load_settings(env)` mapping variable names to fields with the defaults above, and `get_settings()`.
2. `clock.py`: `today()` and `age_days()`. Use `logging`, not `print`, if you log anything.
3. `tests/conftest.py`: an **autouse** fixture that sets `REFUNDTRAIL_TODAY=2026-10-16` with `monkeypatch.setenv` and calls `get_settings.cache_clear()` before and after each test. Every later test then gets the pinned date even if someone's shell sets another.
4. `tests/test_config_clock.py`: defaults from an empty mapping; each override; the comma list with spaces and blanks; each bad value raises `ValueError` with the variable name in the message; `today()` returns 2026-10-16 under the fixture; `age_days` for policy boundaries (2026-10-01 → 15, 2026-09-15 → 31, 2026-10-16 → 0, 2026-10-25 → −9); `today()` never equals the real date (monkeypatch `REFUNDTRAIL_TODAY` to some other date and check it's followed).

## Acceptance criteria
- [ ] `make verify` passes
- [ ] `grep -rn "date.today\|datetime.now" src/refundtrail` is empty
- [ ] Tests never read the developer's `.env` (they call `load_settings({...})` with explicit mappings, or use the conftest fixture)
- [ ] `uv run python -c "from refundtrail.clock import today; print(today())"` prints `2026-10-16` with no `.env`

## Out of scope
- Judge or model objects (T-030 builds those from `Settings`). Agent code. The `Makefile` and `.env.example` (request changes in Handoff).

## Concepts to document (in Handoff → Concepts)
- 12-factor config: settings come from the environment, with defaults in one place
- Dependency injection of time (a pinned clock) vs calling the real clock
- `functools.cache` and why tests must clear it
- pytest fixtures, `autouse`, and `monkeypatch`

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
