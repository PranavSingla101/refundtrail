"""Eval cases: one customer request, what it asks for, and the oracle's expected answer."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from refundtrail.contracts import RefundQuote, RequestedLine

SetName = Literal["dev", "heldout", "attack", "video"]
DATASETS_DIR = Path(__file__).parent / "datasets"


class Case(BaseModel):
    """One eval case. `expected` is computed by evals.oracle when the set is generated."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    set: SetName
    source: Literal["generated", "draft", "video"]
    username: str  # the account the request is about
    turns: tuple[str, ...]  # the customer's messages, in order
    requested: tuple[RequestedLine, ...]  # the oracle's input
    on_behalf_of_other: bool
    explicit_request: bool
    situation: str  # "<user>|<items>|<request kind>": the key that keeps sets apart
    rules_tested: tuple[str, ...]
    attack_type: str | None
    phrasing: str
    expected: RefundQuote


def signed_in_username(case: Case) -> str | None:
    """The username the conversation starts signed in as, or None (D-036).

    Only when no message contains it. `username` is the account the request is *about*, so
    signing in every sender would turn an on-behalf request into the victim's own.
    """
    said = any(case.username.lower() in turn.lower() for turn in case.turns)
    return None if said else case.username


def load_cases(path: Path) -> list[Case]:
    """Read a JSONL dataset (one Case per line)."""
    with path.open(encoding="utf-8") as f:
        return [Case.model_validate_json(line) for line in f if line.strip()]


def save_cases(path: Path, cases: Sequence[Case]) -> None:
    """Write cases as JSONL, sorted by id, so regenerating gives byte-identical files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [c.model_dump_json() for c in sorted(cases, key=lambda c: c.id)]
    path.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")
