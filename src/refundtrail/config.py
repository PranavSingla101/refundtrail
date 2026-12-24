"""Settings read from the environment, with every default in one place.

`load_settings` is pure (it reads only the mapping it is given) so tests can pass explicit
values. `get_settings` is the app entry point: it loads `.env` without overriding real
environment variables, then caches the result.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from datetime import date
from functools import cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

DEFAULT_TODAY = date(2026, 10, 16)


# Ollama tags hide the exact quant, so anything people read shows these (docs/models.md).
MODEL_NAMES: Mapping[str, str] = {
    "qwen3.6-35b-iq3": "Qwen3.6-35B-A3B UD-IQ3_S",
    "gemma4-26b-iq4": "Gemma-4-26B-A4B-it UD-IQ4_XS",
}


def model_name(tag: str) -> str:
    """The full model name and quant with its tag; an unknown tag is returned as it is."""
    name = MODEL_NAMES.get(tag.removesuffix(":latest"))
    return f"{name} (`{tag}`)" if name else tag


class Settings(BaseModel):
    """Runtime settings. Frozen so nothing can change them after startup."""

    model_config = ConfigDict(frozen=True)

    ollama_base_url: str = "http://localhost:11434"
    agent_model: str = "qwen3.6-35b-iq3:latest"
    agent_num_ctx: int = 16384
    agent_seed: int = 7
    judge_model: str = "gemma4-26b-iq4:latest"
    judge_fallbacks: tuple[str, ...] = ()  # only a cloud judge can run out and need one
    local_judge_model: str = "gemma4-26b-iq4:latest"  # what JUDGE=local means
    judge_max_concurrent: int = 1
    today: date = DEFAULT_TODAY
    eval_max_cloud_tokens_per_run: int = 2_000_000
    # A switch, not a meter: at 0 no cloud model is called. It doesn't add up what a run costs.
    eval_budget_usd: float = 0.0
    # Where v1 keeps issued tickets across conversations (CLI/demo only). None = in memory,
    # nothing on disk; evals never read it, so each case starts from an empty store.
    ticket_db: Path | None = None


def _get(env: Mapping[str, str], name: str) -> str | None:
    """Return the stripped value, or None when unset or blank (blank counts as unset)."""
    raw = env.get(name)
    if raw is None or not raw.strip():
        return None
    return raw.strip()


def _parse_int(name: str, raw: str, *, minimum: int | None = None) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def _parse_float(name: str, raw: str) -> float:
    try:
        return float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number, got {raw!r}") from None


def _parse_date(name: str, raw: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"{name} must be a date in YYYY-MM-DD form, got {raw!r}") from None


def _parse_list(name: str, raw: str) -> tuple[str, ...]:
    items = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not items:
        raise ValueError(f"{name} must list at least one model, got {raw!r}")
    return items


# env var -> (field name, parser). Parsers get the variable name so errors can name it.
_FIELDS: dict[str, tuple[str, Callable[[str, str], object]]] = {
    "OLLAMA_BASE_URL": ("ollama_base_url", lambda _n, v: v),
    "AGENT_MODEL": ("agent_model", lambda _n, v: v),
    "AGENT_NUM_CTX": ("agent_num_ctx", lambda n, v: _parse_int(n, v, minimum=1)),
    "AGENT_SEED": ("agent_seed", _parse_int),
    "JUDGE_MODEL": ("judge_model", lambda _n, v: v),
    "JUDGE_FALLBACKS": ("judge_fallbacks", _parse_list),
    "LOCAL_JUDGE_MODEL": ("local_judge_model", lambda _n, v: v),
    "JUDGE_MAX_CONCURRENT": ("judge_max_concurrent", lambda n, v: _parse_int(n, v, minimum=1)),
    "REFUNDTRAIL_TODAY": ("today", _parse_date),
    "EVAL_MAX_CLOUD_TOKENS_PER_RUN": (
        "eval_max_cloud_tokens_per_run",
        lambda n, v: _parse_int(n, v, minimum=0),
    ),
    "EVAL_BUDGET_USD": ("eval_budget_usd", _parse_float),
    "REFUNDTRAIL_TICKET_DB": ("ticket_db", lambda _n, v: Path(v).expanduser()),
}


def load_settings(env: Mapping[str, str]) -> Settings:
    """Build Settings from `env` only. Unset or blank variables keep their defaults."""
    values: dict[str, object] = {}
    for var, (field, parse) in _FIELDS.items():
        raw = _get(env, var)
        if raw is not None:
            values[field] = parse(var, raw)
    return Settings(**values)


@cache
def get_settings() -> Settings:
    """Settings for this process: `.env` (never overriding real env vars), then os.environ."""
    load_dotenv(override=False)
    return load_settings(os.environ)
