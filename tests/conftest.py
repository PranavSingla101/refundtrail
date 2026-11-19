"""Shared fixtures: every test runs on the pinned date and never sees a developer's .env."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from refundtrail import config

PINNED_TODAY = "2026-10-16"


@pytest.fixture(autouse=True)
def pinned_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Pin REFUNDTRAIL_TODAY and keep get_settings() fresh and .env-free for each test."""
    monkeypatch.setenv("REFUNDTRAIL_TODAY", PINNED_TODAY)
    # get_settings() would otherwise read the worktree's .env (a link to the real one).
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: False)
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()
