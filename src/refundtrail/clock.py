"""The only place that knows what "today" is: the pinned eval date, never the real clock.

The reference repo read the wall clock, so its results drifted as days passed
(docs/reference-notes.md, flaw #1). Policy windows depend on "today", so it must be fixed.
"""

from __future__ import annotations

from datetime import date

from refundtrail.config import get_settings


def today() -> date:
    """The pinned date from REFUNDTRAIL_TODAY (default 2026-10-16)."""
    return get_settings().today


def age_days(order_date: date, *, on: date | None = None) -> int:
    """Whole calendar days from `order_date` to `on` (default: today()).

    Negative means the order is dated in the future, which policy rule 4 treats as a
    data error, so callers must not clamp it.
    """
    return ((on or today()) - order_date).days
