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
- [x] `make verify` passes
- [x] `grep -rn "date.today\|datetime.now" src/refundtrail` is empty
- [x] Tests never read the developer's `.env` (they call `load_settings({...})` with explicit mappings, or use the conftest fixture)
- [x] `uv run python -c "from refundtrail.clock import today; print(today())"` prints `2026-10-16` with no `.env`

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
  - `src/refundtrail/config.py`: a frozen `Settings` model (all defaults on the model). `load_settings(env)` is pure and table-driven: one row per env var, each with its own parser. Blank or whitespace-only values count as unset, values are stripped, and every bad value raises a `ValueError` that names the variable. `get_settings()` is `@cache`d; it calls `load_dotenv(override=False)`, then `load_settings(os.environ)`.
  - `src/refundtrail/clock.py`: `today()` returns `get_settings().today`. `age_days(order_date, *, on=None)` is a plain day difference and is never clamped, because negative ages feed rule 4.
  - `tests/conftest.py`: an autouse `pinned_settings` fixture. It pins `REFUNDTRAIL_TODAY=2026-10-16`, replaces `config.load_dotenv` with a no-op (so no test can read a developer's `.env`), and clears the settings cache before and after each test.
  - `tests/test_config_clock.py`: 29 tests covering defaults, every override, the comma list, blank-as-unset, 10 bad-value cases, frozen settings, `today()` pinned and following the env, the cache behaviour, and the 4 policy boundary ages.
- **Check results:**
  - `make verify`: ruff check passed, ruff format check passed (50 files), pytest **82 passed** (53 before + 29 new).
  - `grep -rn "date.today\|datetime.now" src/refundtrail`: empty (exit 1).
  - `uv run python -c "from refundtrail.clock import today; print(today())"`, with `REFUNDTRAIL_TODAY` unset and no `.env` in the worktree: `2026-10-16`.
- **Deviations from the card:**
  - Beyond the card, some validation was added:
    - `AGENT_NUM_CTX` must be >= 1 and `EVAL_MAX_CLOUD_TOKENS_PER_RUN` >= 0.
    - A `JUDGE_FALLBACKS` made only of commas (`" , , "`) raises an error rather than giving an empty tuple.
    - Fully blank values still give the default, as the card says.
  - The conftest also stubs `load_dotenv`, which the card didn't ask for. It is the only way to meet "tests never read `.env`" once a test calls `get_settings()`.
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - `REVIEW_MODEL` and `DEEPEVAL_TELEMETRY_OPT_OUT` in `.env.example` are not in `Settings`, because the card's interface leaves them out. Add them if a later card needs them.
  - The `REVIEW_MODEL` comment still says "Antigravity CLI", which is stale after D-030.
- **Concepts:**
  - **12-factor config.**
    - What: settings live in the environment, not in code, and one module owns the names and defaults.
    - Why: the same code runs in a worker, the coordinator and CI with different values, and no secrets are hardcoded.
    - Where: `config.py`, in `Settings` (the defaults) and `_FIELDS` (env var → field → parser).
    - Gotcha: `load_dotenv(override=False)` means a real shell variable wins over `.env`, so an `export` left over in your shell silently beats the file.
  - **Injecting time (a pinned clock).**
    - What: code asks one function for "today" instead of reading the wall clock, so time becomes an input you can control.
    - Why: refund windows depend on the date. With the real clock, the same eval gives different answers on different days (reference flaw #1).
    - Where: `clock.today()` and `age_days(..., on=...)`. The `on=` keyword lets pure code and tests pass a date explicitly.
    - Gotcha: a single stray `date.today()` brings the drift back. The card's grep check exists to catch exactly that.
  - **`functools.cache`.**
    - What: it memoises a function, so `get_settings()` parses the env once per process and then returns the same object.
    - Why: settings are read everywhere and must stay consistent within a run.
    - Where: `@cache` on `get_settings`, which exposes `get_settings.cache_clear()`.
    - Gotcha: after a test changes an env var, the cached value is stale until you call `cache_clear()`. `test_get_settings_is_cached` shows this. Also, `monkeypatch` must run before the clear.
  - **pytest fixtures, `autouse` and `monkeypatch`.**
    - What: a fixture is setup and teardown code that tests receive. `autouse=True` applies it to every test without being asked for. `monkeypatch` sets env vars and attributes and undoes them after each test.
    - Why: every test, including ones written later, gets the pinned date and no `.env`, even if your shell sets other values.
    - Where: `tests/conftest.py::pinned_settings`.
    - Gotcha: patch the name where it is *looked up* (`refundtrail.config.load_dotenv`), not `dotenv.load_dotenv`. `config.py` imported the function into its own namespace, so patching `dotenv` would have no effect.
