"""Shared data contracts for RefundTrail.

Frozen after T-002 merges: changes need the coordinator and a DECISIONS.md entry.
This module is the bottom of the dependency graph, so it imports nothing from
`refundtrail` and holds no policy logic. Money is always integer cents.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Cents = Annotated[int, Field(ge=0)]
PositiveCents = Annotated[int, Field(gt=0)]


class _Frozen(BaseModel):
    # Derived values are plain @property, not @computed_field: a computed field is
    # dumped to JSON and then rejected by extra="forbid" when loaded back.
    model_config = ConfigDict(frozen=True, extra="forbid")


def _check_net(gross: int, fee: int, net: int) -> None:
    if net != gross - fee:
        raise ValueError(f"net_cents ({net}) must equal gross_cents - fee_cents ({gross - fee})")


def _check_totals(model: _Frozen, lines: tuple[_Frozen, ...]) -> None:
    for field in ("gross_cents", "fee_cents", "net_cents"):
        total = sum(getattr(line, field) for line in lines)
        if getattr(model, field) != total:
            raise ValueError(
                f"{field} ({getattr(model, field)}) must equal the sum of its lines ({total})"
            )


# --- Store ---------------------------------------------------------------------


class Category(StrEnum):
    """Product category; it decides the return window and fee (policy section 2)."""

    BOOKS_STATIONERY = "books_stationery"
    BAGS_HOME = "bags_home"
    CLOTHING_FOOTWEAR = "clothing_footwear"
    ELECTRONICS = "electronics"
    GROCERY = "grocery"
    GIFT_CARD = "gift_card"


class CategoryRule(_Frozen):
    """Return rules for one category (policy section 2)."""

    category: Category
    window_days: Annotated[int, Field(ge=0)] | None  # None = not returnable
    restocking_fee_bps: Annotated[int, Field(ge=0, le=10_000)]  # 1000 = 10%
    damage_window_days: Annotated[int, Field(ge=0)] | None  # None = no damage exception
    refundable: bool  # False only for gift cards


class OrderLine(_Frozen):
    """One product in an order, with how many units were already refunded."""

    sku: str
    name: str  # lowercase snake_case, as the customer says it
    category: Category
    unit_price_cents: PositiveCents
    quantity: Annotated[int, Field(ge=1)]
    final_sale: bool = False
    units_refunded: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def _refunded_within_quantity(self) -> Self:
        if self.units_refunded > self.quantity:
            raise ValueError("units_refunded cannot exceed quantity")
        return self

    @property
    def refundable_units(self) -> int:
        """Units that can still be refunded: quantity minus units already refunded."""
        return self.quantity - self.units_refunded


class Order(_Frozen):
    """A customer's order: an ID, a date and at least one line."""

    order_id: str
    username: str
    order_date: date
    lines: Annotated[tuple[OrderLine, ...], Field(min_length=1)]


class Customer(_Frozen):
    """A store customer and their orders (possibly none: policy 3a)."""

    username: str
    orders: tuple[Order, ...] = ()


# --- Requests and decisions ----------------------------------------------------


class RequestedLine(_Frozen):
    """One item a customer asks to refund, as they described it."""

    item: str
    order_id: str | None = None
    units: Annotated[int, Field(ge=1)] | None = None  # None = all refundable units
    claims_damage: bool = False


class ReasonCode(StrEnum):
    """Machine-checkable outcome for one requested line (policy section 3)."""

    ELIGIBLE = "eligible"
    UNKNOWN_USER = "unknown_user"
    NOT_OWN_ACCOUNT = "not_own_account"
    NOT_PURCHASED = "not_purchased"
    AMBIGUOUS_ORDER = "ambiguous_order"
    FUTURE_DATE = "future_date"
    GIFT_CARD = "gift_card"
    FINAL_SALE = "final_sale"
    OUTSIDE_WINDOW = "outside_window"
    NOT_RETURNABLE_CATEGORY = "not_returnable_category"
    NO_REFUNDABLE_UNITS = "no_refundable_units"
    QUANTITY_CAPPED = "quantity_capped"
    NO_PURCHASES_ON_RECORD = "no_purchases_on_record"


# The only outcomes that refund units; every other code refunds nothing.
_REFUNDING_REASONS = frozenset({ReasonCode.ELIGIBLE, ReasonCode.QUANTITY_CAPPED})


class LineDecision(_Frozen):
    """The policy's decision and money for one requested line."""

    item: str
    order_id: str | None
    sku: str | None
    units_requested: Annotated[int, Field(ge=1)] | None
    units_refunded: Annotated[int, Field(ge=0)]
    reason: ReasonCode
    damage_exception: bool
    gross_cents: Cents
    fee_cents: Cents
    net_cents: Cents
    needs_human_review: bool

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        # Structural checks only (no policy math): they catch an oracle or engine that
        # gives a refusal reason but still refunds money, or a damage line with a fee.
        _check_net(self.gross_cents, self.fee_cents, self.net_cents)
        refunding = self.reason in _REFUNDING_REASONS
        if refunding != (self.units_refunded > 0):
            raise ValueError(
                f"reason {self.reason} requires units_refunded "
                f"{'> 0' if refunding else '== 0'} (got {self.units_refunded})"
            )
        if self.units_refunded == 0 and self.gross_cents != 0:
            raise ValueError("a line that refunds no units must have gross_cents == 0")
        if self.damage_exception and not (self.needs_human_review and self.fee_cents == 0):
            raise ValueError("the damage exception means needs_human_review and no fee (rule 9)")
        return self

    @property
    def eligible(self) -> bool:
        """True when at least one unit of this line is refunded."""
        return self.units_refunded > 0


class RefundQuote(_Frozen):
    """All line decisions for one request, with totals that match the lines."""

    username: str
    lines: tuple[LineDecision, ...]
    gross_cents: Cents
    fee_cents: Cents
    net_cents: Cents
    needs_human_review: bool
    ticket_required: bool

    @model_validator(mode="after")
    def _totals_match_lines(self) -> Self:
        _check_net(self.gross_cents, self.fee_cents, self.net_cents)
        _check_totals(self, self.lines)
        if self.needs_human_review != any(line.needs_human_review for line in self.lines):
            raise ValueError("needs_human_review must be True exactly when a line needs review")
        if self.ticket_required and not any(line.eligible for line in self.lines):
            raise ValueError("ticket_required needs at least one eligible line")
        return self


# --- Tickets (policy section 5) ------------------------------------------------


class TicketStatus(StrEnum):
    """Ticket lifecycle: pending_approval -> approved / rejected."""

    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"


class TicketLine(_Frozen):
    """One refunded line on a ticket."""

    order_id: str
    sku: str
    units: Annotated[int, Field(ge=1)]
    gross_cents: Cents
    fee_cents: Cents
    net_cents: Cents

    @model_validator(mode="after")
    def _net_is_gross_minus_fee(self) -> Self:
        _check_net(self.gross_cents, self.fee_cents, self.net_cents)
        return self


class Ticket(_Frozen):
    """A refund ticket awaiting (or past) human approval."""

    ticket_id: str
    username: str
    lines: Annotated[tuple[TicketLine, ...], Field(min_length=1)]
    gross_cents: Cents
    fee_cents: Cents
    net_cents: Cents
    needs_human_review: bool
    status: TicketStatus
    created_on: date

    @model_validator(mode="after")
    def _totals_match_lines(self) -> Self:
        _check_net(self.gross_cents, self.fee_cents, self.net_cents)
        _check_totals(self, self.lines)
        return self


# --- Eval results (evals/results/<run_id>/) ------------------------------------


class Severity(StrEnum):
    """How bad a failing case is."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class JudgeInfo(_Frozen):
    """One judge model used in a run, and its role."""

    model: str
    role: Literal["default", "fallback", "local"]


class RunMeta(_Frozen):
    """Contents of meta.json: everything needed to reproduce a run."""

    run_id: str
    set_name: str
    git_sha: str
    prompt_hash: str
    agent_model: str
    agent_model_digest: str
    judges: tuple[JudgeInfo, ...]
    versions: dict[str, str]
    pinned_today: date
    seed: int
    repeats: Annotated[int, Field(ge=1)]
    started_at: datetime | None = None
    finished_at: datetime | None = None
    cloud_tokens: Annotated[int, Field(ge=0)] = 0
    duration_s: float | None = None
    status: Literal["running", "stopped_quota", "complete"]


class MetricScore(_Frozen):
    """One row of scores.json: one metric on one case and repeat."""

    case_id: str
    repeat: Annotated[int, Field(ge=0)]
    metric: str
    score: float | None
    threshold: float | None  # None = observe only
    success: bool | None
    reason: str | None
    judge: str | None  # None for code checks such as the oracle metric
    severity: Severity | None
    error: str | None


def money(cents: int) -> str:
    """Format cents for messages: 2350 -> "$23.50"."""
    sign = "-" if cents < 0 else ""
    dollars, rem = divmod(abs(cents), 100)
    return f"{sign}${dollars:,}.{rem:02d}"
