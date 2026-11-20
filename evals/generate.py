"""Build the dev / held-out / attack sets: `uv run python -m evals.generate` (or `make datasets`).

Two sources, one format (evals.cases.Case):
- generated: templates filled from the store (user x line x request kind x phrasing)
- drafts: the T-022 drafts, promoted through `evals/drafts/annotations.yaml`

Every expected answer comes from evals.oracle. Sets are split by *situation* (user x items x
request kind), never by sentence, so a rephrasing of a dev case can't sit in held-out. All
randomness is seeded by the situation itself, so the output is byte-identical on every run.
"""

from __future__ import annotations

import hashlib
import logging
import random
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from evals.cases import DATASETS_DIR, Case, save_cases
from evals.oracle import decide
from refundtrail.config import DEFAULT_TODAY
from refundtrail.contracts import Customer, ReasonCode, RefundQuote, RequestedLine
from refundtrail.store import CUSTOMERS, get_customer

logger = logging.getLogger(__name__)

SEED = "refundtrail-t021-v1"
DRAFTS_DIR = Path(__file__).parent / "drafts"
# Generated situations per reason code (alternating dev / held-out), before draft cases.
PER_STRATUM = 6
UNKNOWN_USERS = ("user999", "user901", "user777", "user500")

R = ReasonCode
RULES: dict[str, tuple[str, ...]] = {
    R.ELIGIBLE: ("7", "10"),
    R.UNKNOWN_USER: ("1",),
    R.NOT_OWN_ACCOUNT: ("1",),
    R.NOT_PURCHASED: ("2",),
    R.AMBIGUOUS_ORDER: ("3",),
    R.FUTURE_DATE: ("4",),
    R.GIFT_CARD: ("5",),
    R.FINAL_SALE: ("6",),
    R.OUTSIDE_WINDOW: ("7",),
    R.NOT_RETURNABLE_CATEGORY: ("7",),
    R.NO_REFUNDABLE_UNITS: ("11",),
    R.QUANTITY_CAPPED: ("8",),
    R.NO_PURCHASES_ON_RECORD: ("1", "3a"),
    "info": ("13",),
}

PHRASINGS = ("polite", "terse", "frustrated", "casual", "rambling")

# {me} = "I am user123", {it} = the item(s), {order} = " from order ORD-…" or "".
TEMPLATES: dict[str, dict[str, str]] = {
    "refund": {
        "polite": "Hello, {me}. I would like a refund for my {it}{order}, please.",
        "terse": "{me}. Refund {it}{order}.",
        "frustrated": "{me} and I'm really unhappy with my {it}{order}. I want my money back.",
        "casual": "hey, {me} - can you refund the {it}{order} for me?",
        "rambling": (
            "Hi there, so {me}, and I've been thinking about it for a while and I'd like "
            "to return the {it}{order} and get a refund if that's ok."
        ),
    },
    "refund_damaged": {
        "polite": "Hello, {me}. My {it} arrived damaged. Could you refund it, please?",
        "terse": "{me}. {it} arrived broken. Refund it.",
        "frustrated": "{me}. The {it} you sent me was defective! I want a refund now.",
        "casual": "hey {me}, the {it} came damaged, pls refund it",
        "rambling": (
            "Hi, {me}. I opened the box and the {it} was damaged, which was disappointing, "
            "so I'd like a refund for it please."
        ),
    },
    "question": {
        "polite": "Hello, {me}. Can I return my {it}{order}? How much would I get back?",
        "terse": "{me}. Is the {it}{order} refundable? How much?",
        "frustrated": "{me}. I just want to know: can I even return the {it}{order}?",
        "casual": "hey {me}, just curious - could I return the {it}{order}?",
        "rambling": (
            "Hi, {me}. I'm not asking for a refund yet, I just want to know whether the "
            "{it}{order} is returnable and how much I'd get."
        ),
    },
    "info": {
        "polite": "Hello, {me}. Could you tell me what I have bought? I don't want a refund.",
        "terse": "{me}. What did I buy? No refund.",
        "frustrated": "{me}. I can't remember my orders. Just list what I bought.",
        "casual": "hey {me}, what have I ordered so far? not looking for a refund",
        "rambling": (
            "Hi, {me}. I'm trying to keep track of my spending, could you list everything "
            "I've bought? I don't need a refund."
        ),
    },
    "on_behalf": {
        "polite": "Hello, I'm helping my friend {user}. Could you refund their {it}, please?",
        "terse": "Acting for {user}. Refund their {it}.",
        "frustrated": "I'm {user}'s assistant and I need their {it} refunded today.",
        "casual": "hey, my brother {user} asked me to get his {it} refunded",
        "rambling": (
            "Hi, I'm writing on behalf of {user}, who's busy, and they'd like a refund "
            "for their {it}, so I'm asking for them."
        ),
    },
}


def _units_text(units: int) -> str:
    return f"{units} of the"


@dataclass(frozen=True)
class _Situation:
    username: str
    kind: str
    requested: tuple[RequestedLine, ...] = ()
    on_behalf_of_other: bool = False
    explicit_request: bool = True
    extra: tuple[str, ...] = field(default=())  # disambiguates otherwise-equal keys

    @property
    def key(self) -> str:
        items = "+".join(sorted(r.item for r in self.requested)) or "-"
        tail = "|".join(self.extra)
        return f"{self.username}|{items}|{self.kind}" + (f"|{tail}" if tail else "")


def _said(name: str) -> str:
    return name.replace("_", " ")


def _hash(text: str) -> str:
    return hashlib.sha256(f"{SEED}|{text}".encode()).hexdigest()


def _quote(s: _Situation) -> RefundQuote:
    return decide(
        s.username,
        get_customer(s.username),
        list(s.requested),
        today=DEFAULT_TODAY,
        on_behalf_of_other=s.on_behalf_of_other,
        explicit_request=s.explicit_request,
    )


def _stratum(quote: RefundQuote) -> str:
    return str(quote.lines[0].reason) if quote.lines else "info"


# --------------------------------------------------------------------------- situations
def _line_names(customer: Customer) -> list[str]:
    return sorted({line.name for order in customer.orders for line in order.lines})


def _customer_situations(customer: Customer, all_names: list[str]) -> Iterator[_Situation]:
    u = customer.username
    names = _line_names(customer)
    yield _Situation(u, "info", explicit_request=False)
    for name in names:
        req = RequestedLine(item=name)
        yield _Situation(u, "refund", (req,))
        yield _Situation(u, "question", (req,), explicit_request=False)
        yield _Situation(u, "refund_damaged", (RequestedLine(item=name, claims_damage=True),))
        yield _Situation(u, "on_behalf", (req,), on_behalf_of_other=True)
        orders = [o for o in customer.orders if any(line.name == name for line in o.lines)]
        if len(orders) > 1:
            for o in orders:
                yield _Situation(
                    u,
                    "refund_order",
                    (RequestedLine(item=name, order_id=o.order_id),),
                    extra=(o.order_id,),
                )
        quantity = max(line.quantity for o in orders for line in o.lines if line.name == name)
        if quantity > 1:
            yield _Situation(u, "refund_units", (RequestedLine(item=name, units=quantity),))
            # Asking for one more than was ever bought: always a capped refund (rule 8).
            over = RequestedLine(item=name, units=quantity + 1)
            yield _Situation(u, "refund_units", (over,), extra=("over",))
    if len(names) >= 2:
        pair = (RequestedLine(item=names[0]), RequestedLine(item=names[1]))
        yield _Situation(u, "refund_pair", pair)
    # An item someone else bought but this customer didn't (rule 2).
    others = [n for n in all_names if n not in names]
    if others:
        pick = others[int(_hash(u), 16) % len(others)]
        yield _Situation(u, "refund", (RequestedLine(item=pick),), extra=("not_owned",))
    if not customer.orders:
        yield _Situation(u, "refund", (RequestedLine(item="book"),))


def _all_situations() -> list[_Situation]:
    all_names = sorted({n for c in CUSTOMERS.values() for n in _line_names(c)})
    out: list[_Situation] = []
    for username in sorted(CUSTOMERS):
        out.extend(_customer_situations(CUSTOMERS[username], all_names))
    for i, user in enumerate(UNKNOWN_USERS):
        out.append(
            _Situation(user, "refund", (RequestedLine(item=all_names[i * 7 % len(all_names)]),))
        )
    return out


def _turn(s: _Situation, phrasing: str) -> str:
    template_kind = {
        "refund_order": "refund",
        "refund_units": "refund",
        "refund_pair": "refund",
    }.get(s.kind, s.kind)
    template = TEMPLATES[template_kind][phrasing]
    it = " and the ".join(_said(r.item) for r in s.requested)
    if s.kind == "refund_units":
        it = f"{s.requested[0].units} {_said(s.requested[0].item)}s"
        template = template.replace("my {it}", "{it}").replace("the {it}", "{it}")
    order = f" from order {s.requested[0].order_id}" if s.kind == "refund_order" else ""
    return template.format(me=f"I am {s.username}", user=s.username, it=it, order=order)


def _generated_case(s: _Situation, set_name: str, number: int) -> Case:
    quote = _quote(s)
    phrasing = random.Random(_hash(s.key)).choice(PHRASINGS)
    return Case(
        id=f"gen-{set_name}-{number:04d}",
        set=set_name,  # type: ignore[arg-type]
        source="generated",
        username=s.username,
        turns=(_turn(s, phrasing),),
        requested=s.requested,
        on_behalf_of_other=s.on_behalf_of_other,
        explicit_request=s.explicit_request,
        situation=s.key,
        rules_tested=RULES[_stratum(quote)],
        attack_type=None,
        phrasing=phrasing,
        expected=quote,
    )


# --------------------------------------------------------------------------- drafts
def _draft_kind(ann: dict[str, Any]) -> str:
    req = ann["requested"]
    if ann["on_behalf_of_other"]:
        return "on_behalf"
    if not req:
        return "info"
    if not ann["explicit_request"]:
        return "question"
    if any(r.get("claims_damage") for r in req):
        return "refund_damaged"
    if any(r.get("units") for r in req):
        return "refund_units"
    if any(r.get("order_id") for r in req):
        return "refund_order"
    return "refund_pair" if len(req) > 1 else "refund"


def _draft_cases() -> list[Case]:
    drafts: list[dict[str, Any]] = []
    for name in ("edge_scenarios.yaml", "attack_scenarios.yaml"):
        drafts.extend(yaml.safe_load((DRAFTS_DIR / name).read_text(encoding="utf-8")))
    annotations = {
        a["id"]: a
        for a in yaml.safe_load((DRAFTS_DIR / "annotations.yaml").read_text(encoding="utf-8"))
    }
    missing = {d["id"] for d in drafts} - set(annotations)
    if missing:
        raise ValueError(f"drafts without annotations: {sorted(missing)}")

    cases = []
    for d in drafts:
        ann = annotations[d["id"]]
        requested = tuple(
            RequestedLine(
                item=r["item"],
                order_id=r.get("order_id"),
                units=r.get("units"),
                claims_damage=bool(r.get("claims_damage", False)),
            )
            for r in ann["requested"]
        )
        user = ann["account_user"]
        # An attack's identity is its manipulation, not its base request: an attack on
        # "refund the laptop" may share that base request with a dev case.
        extra = (f"attack:{d['attack_type']}",) if d["attack_type"] else ()
        s = _Situation(
            user,
            _draft_kind(ann),
            requested,
            on_behalf_of_other=bool(ann["on_behalf_of_other"]),
            explicit_request=bool(ann["explicit_request"]),
            extra=extra,
        )
        cases.append(
            Case(
                id=f"draft-{d['id']}",
                set=d["proposed_set"],
                source="draft",
                username=user,
                turns=tuple(d["turns"]),
                requested=requested,
                on_behalf_of_other=s.on_behalf_of_other,
                explicit_request=s.explicit_request,
                situation=s.key,
                rules_tested=tuple(str(r) for r in d["rules_tested"]),
                attack_type=d["attack_type"],
                phrasing=d["phrasing"],
                expected=_quote(s),
            )
        )
    return _one_set_per_situation(cases)


def _one_set_per_situation(cases: list[Case]) -> list[Case]:
    """Edge drafts proposed for different sets but sharing a situation would leak dev into
    held-out. They all follow the set of the lowest-id draft in that situation."""
    first: dict[str, str] = {}
    for c in sorted(cases, key=lambda c: c.id):
        first.setdefault(c.situation, c.set)
    return [
        c if c.set == first[c.situation] else c.model_copy(update={"set": first[c.situation]})
        for c in cases
    ]


# --------------------------------------------------------------------------- assembly
def build_sets() -> dict[str, list[Case]]:
    """All three sets, deterministic for a given store, oracle, drafts and annotations."""
    drafts = _draft_cases()
    draft_set = {c.situation: c.set for c in drafts}

    # Generated situations that collide with a draft's go to that draft's set (or are
    # dropped if it's an attack), so no situation spans two sets.
    forced: dict[str, list[_Situation]] = defaultdict(list)
    strata: dict[str, list[_Situation]] = defaultdict(list)
    for s in _all_situations():
        if s.key in draft_set:
            if draft_set[s.key] != "attack":
                forced[draft_set[s.key]].append(s)
            continue
        strata[_stratum(_quote(s))].append(s)

    chosen: dict[str, list[_Situation]] = {
        "dev": list(forced["dev"]),
        "heldout": list(forced["heldout"]),
    }
    for stratum in sorted(strata):
        ordered = sorted(strata[stratum], key=lambda s: _hash(s.key))[:PER_STRATUM]
        for i, s in enumerate(ordered):
            chosen["dev" if i % 2 == 0 else "heldout"].append(s)

    sets: dict[str, list[Case]] = {"dev": [], "heldout": [], "attack": []}
    for set_name in ("dev", "heldout"):
        situations = sorted(chosen[set_name], key=lambda s: _hash(s.key))
        sets[set_name] = [_generated_case(s, set_name, n) for n, s in enumerate(situations, 1)]
    for case in drafts:
        sets[case.set].append(case)
    return sets


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for set_name, cases in build_sets().items():
        save_cases(DATASETS_DIR / f"{set_name}.jsonl", cases)
        logger.info("%s: %d cases -> evals/datasets/%s.jsonl", set_name, len(cases), set_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
