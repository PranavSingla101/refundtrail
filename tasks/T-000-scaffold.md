# T-000 · Scaffold project + first push

| | |
|---|---|
| **Phase / sitting** | 0 / S0 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator itself |
| **Branch / worktree** | `main` in the main folder (no worktree yet; git doesn't exist yet) |
| **Depends on** | — |
| **Size** | M |

## Goal
Turn the folder into a working `uv` Python project in git, with the harness switched on, pushed to the existing private GitHub repo.

## Read first
- `AGENTS.md`, `CLAUDE.md`, `PLAN.md`, `docs/models.md`, `Makefile`, `.githooks/pre-commit`

## Owned files
- `pyproject.toml`, `uv.lock`, `.python-version`, `src/refundtrail/__init__.py` (create)
- `tests/test_smoke.py` (create: imports the package and asserts the version)
- `.gitignore`, `.env.example` (modify if needed)
- `tasks/BOARD.md`, `PROGRESS.md` (modify)

## Steps
1. `git init -b main`. Check `git status`: `transcript.md`, `learn-concepts.md` and `.env` must **not** show as untracked-to-add (they're ignored).
2. `uv init --package --name refundtrail --python 3.12` (keep the existing files; merge rather than overwrite).
3. Runtime deps: `langchain`, `langchain-ollama`, `langgraph`, `deepeval`, `pydantic`, `python-dotenv`. Dev deps: `pytest`, `ruff`. Configure ruff in `pyproject.toml` (line length 100, import sorting).
4. `make setup`, then `make verify` (the smoke test passes).
5. `make check-models`. If the cloud judge fails with an auth or limit error → ⚠️ ask the user.
6. 💾 `chore: scaffold RefundTrail project and build harness`. The first commit includes all the harness files.
7. `git remote add origin https://github.com/PranavSingla101/refundtrail.git` → ⚠️ **ask the user** → 🚀 `git push -u origin main`.

## Acceptance criteria
- [ ] `make verify` passes; `make help` lists the targets
- [ ] `git log` shows 1 commit, and `git ls-files` contains **no** `.env`, `transcript.md` or `learn-concepts.md`
- [ ] `git config core.hooksPath` = `.githooks`; a test commit that stages `transcript.md` is blocked
- [ ] Pushed to GitHub (after approval)

## Out of scope
- Any agent code (that's T-011/T-012).

## Concepts to document
- `uv` project layout and the lockfile · the `src/` layout and why · git hooks with `core.hooksPath` · `.gitignore` vs a pre-commit guard (defense in depth)

---

## Handoff
- **What changed:** `git init -b main`; `uv init --package` (Python 3.12, `uv_build`); deps langchain 1.4.8, langchain-ollama 1.1.0, langgraph 1.2.19, deepeval 4.3.2, pydantic 2.14.2, python-dotenv 1.2.4; dev pytest 9.2.0, ruff 0.17.3. Ruff (line 100, rules E/F/W/I/B/UP/SIM, `spikes/` excluded) and pytest config in `pyproject.toml`. `src/refundtrail/__init__.py` (`__version__`), `tests/test_smoke.py`.
- **Check results:** `make verify` green (ruff clean, 1 test passed). `make check-models`: Qwen JSON in 7 s (cold load), `gpt-oss:120b-cloud` JSON in 1 s. `core.hooksPath` = `.githooks`. The hook blocked a staged `transcript.md` (tested in a throwaway repo with a dummy file, so the real private file was never staged). No private files in `git ls-files`.
- **Deviations:**
  - Removed the `refundtrail = "refundtrail:main"` console script that `uv init` adds: there's no `main` yet (reference flaw #6). T-012 adds the real CLI entry point.
  - DeepEval auto-registers a pytest plugin with telemetry hooks: disabled for our tests (`-p no:deepeval`), and `DEEPEVAL_TELEMETRY_OPT_OUT=1` exported by the Makefile and listed in `.env.example`.
  - `--no-readme`: the README belongs to T-055.
- **Follow-ups:** the local Qwen loads at `num_ctx` 65536 by default (its Modelfile); T-003 decides whether the agent uses 16384 (a reload, less memory) or the default.
- **Concepts:** see the S0 build log in `learn-concepts.md` (uv layout + lockfile, `src/` layout, `core.hooksPath`, `.gitignore` vs a pre-commit guard).
