"""Tests for refundtrail.config and refundtrail.clock. Pure: explicit mappings or the fixture."""

from __future__ import annotations

from datetime import date

import pytest

from refundtrail.clock import age_days, today
from refundtrail.config import Settings, get_settings, load_settings, model_name


def test_defaults_from_empty_mapping() -> None:
    s = load_settings({})
    assert s == Settings()
    assert s.ollama_base_url == "http://localhost:11434"
    assert s.agent_model == "qwen3.6-35b-iq3:latest"
    assert s.agent_num_ctx == 16384
    assert s.agent_seed == 7
    assert s.judge_model == s.local_judge_model == "gemma4-26b-iq4:latest"
    assert s.judge_fallbacks == ()
    assert s.judge_max_concurrent == 1
    assert s.today == date(2026, 10, 16)
    assert s.eval_max_cloud_tokens_per_run == 2_000_000
    assert s.eval_budget_usd == 0


def test_every_override() -> None:
    s = load_settings(
        {
            "OLLAMA_BASE_URL": "http://other:1234",
            "AGENT_MODEL": "m1",
            "AGENT_NUM_CTX": "8192",
            "AGENT_SEED": "42",
            "JUDGE_MODEL": "j1",
            "JUDGE_FALLBACKS": "a,b,c",
            "LOCAL_JUDGE_MODEL": "j2",
            "JUDGE_MAX_CONCURRENT": "3",
            "REFUNDTRAIL_TODAY": "2027-01-02",
            "EVAL_MAX_CLOUD_TOKENS_PER_RUN": "500",
            "EVAL_BUDGET_USD": "1.5",
        }
    )
    assert s.ollama_base_url == "http://other:1234"
    assert s.agent_model == "m1"
    assert s.agent_num_ctx == 8192
    assert s.agent_seed == 42
    assert s.judge_model == "j1"
    assert s.judge_fallbacks == ("a", "b", "c")
    assert s.local_judge_model == "j2"
    assert s.judge_max_concurrent == 3
    assert s.today == date(2027, 1, 2)
    assert s.eval_max_cloud_tokens_per_run == 500
    assert s.eval_budget_usd == 1.5


def test_fallbacks_strip_spaces_and_skip_blanks() -> None:
    s = load_settings({"JUDGE_FALLBACKS": " a , ,b ,, c "})
    assert s.judge_fallbacks == ("a", "b", "c")


@pytest.mark.parametrize("var", ["JUDGE_FALLBACKS", "AGENT_MODEL", "REFUNDTRAIL_TODAY"])
@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_counts_as_unset(var: str, blank: str) -> None:
    assert load_settings({var: blank}) == Settings()


def test_values_are_stripped() -> None:
    assert load_settings({"AGENT_NUM_CTX": " 4096 "}).agent_num_ctx == 4096


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("REFUNDTRAIL_TODAY", "not-a-date"),
        ("REFUNDTRAIL_TODAY", "16/10/2026"),
        ("AGENT_NUM_CTX", "lots"),
        ("AGENT_NUM_CTX", "0"),
        ("AGENT_SEED", "7.5"),
        ("JUDGE_MAX_CONCURRENT", "0"),
        ("JUDGE_MAX_CONCURRENT", "-1"),
        ("EVAL_MAX_CLOUD_TOKENS_PER_RUN", "many"),
        ("EVAL_BUDGET_USD", "free"),
        ("JUDGE_FALLBACKS", " , , "),
    ],
)
def test_bad_values_name_the_variable(var: str, value: str) -> None:
    with pytest.raises(ValueError, match=var):
        load_settings({var: value})


def test_settings_are_frozen() -> None:
    s = load_settings({})
    with pytest.raises(ValueError):
        s.agent_seed = 1  # type: ignore[misc]


def test_today_is_pinned_under_fixture() -> None:
    assert today() == date(2026, 10, 16)


def test_today_follows_env_not_real_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REFUNDTRAIL_TODAY", "2001-02-03")
    get_settings.cache_clear()
    assert today() == date(2001, 2, 3)


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    first = get_settings()
    monkeypatch.setenv("AGENT_SEED", "99")
    assert get_settings() is first  # cached: env changes are ignored until cache_clear
    get_settings.cache_clear()
    assert get_settings().agent_seed == 99


@pytest.mark.parametrize(
    ("order_date", "expected"),
    [
        (date(2026, 10, 1), 15),  # electronics window edge: still in
        (date(2026, 9, 15), 31),  # one past the 30-day window
        (date(2026, 10, 16), 0),  # bought today: within window
        (date(2026, 10, 25), -9),  # future-dated: a data error, never clamped
    ],
)
def test_age_days_policy_boundaries(order_date: date, expected: int) -> None:
    assert age_days(order_date) == expected


def test_age_days_explicit_on() -> None:
    assert age_days(date(2026, 1, 1), on=date(2026, 1, 31)) == 30


def test_model_name_shows_the_exact_quant() -> None:
    assert model_name("qwen3.6-35b-iq3:latest") == (
        "Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`)"
    )
    assert model_name("other:7b") == "other:7b"
