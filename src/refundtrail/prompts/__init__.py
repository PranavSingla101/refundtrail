"""Versioned system prompts. Each version is a file; its hash is recorded with every run."""

from __future__ import annotations

import hashlib
from importlib.resources import files

# Versions that use another version's prompt unchanged (T-066).
_SAME_PROMPT_AS = {"v1-nochecks": "v1"}


def _prompt_bytes(version: str) -> bytes:
    name = _SAME_PROMPT_AS.get(version, version)
    return files(__name__).joinpath(f"{name}.md").read_bytes()


def load_prompt(version: str = "v0") -> str:
    """Return the system prompt text for `version` (prompts/<version>.md)."""
    return _prompt_bytes(version).decode("utf-8")


def prompt_hash(version: str = "v0") -> str:
    """sha256 hex of the prompt file's bytes, so a run records exactly which prompt it used."""
    return hashlib.sha256(_prompt_bytes(version)).hexdigest()
