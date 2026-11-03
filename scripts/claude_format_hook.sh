#!/usr/bin/env bash
# Claude Code PostToolUse hook: format + lint-fix the edited Python file. Never blocks.
f=$(jq -r '.tool_input.file_path // empty' 2>/dev/null)
[[ "$f" == *.py && -f "$f" ]] || exit 0
cd "$(dirname "$0")/.." || exit 0
[[ -f pyproject.toml ]] || exit 0
uv run --quiet ruff format "$f" >/dev/null 2>&1
uv run --quiet ruff check --fix --quiet "$f" >/dev/null 2>&1
exit 0
