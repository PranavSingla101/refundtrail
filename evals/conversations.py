"""Run extra conversations on one agent version: `make eval-conversations`. No judge.

- `checks`: T-059 to T-062, written while building v1's four code checks. Their ticket amounts are
  hand-written, so they can't be a normal set.
- `fresh`: T-067, written without sight of the checks. The oracle computes their amounts.
- `damage-tune`, `damage-test`: T-068, items that broke after use against items that arrived
  damaged. The check was changed while reading only the first half.
- `quantity`: T-069, how many units the customer wants back.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
import time
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict

from evals import provenance
from evals.agent_run import AgentRun, run_case
from evals.cases import Case
from evals.metrics.money import tickets_from_tools
from evals.oracle import decide
from evals.runner import utc_now
from evals.store import RESULTS_DIR
from refundtrail.agent import EVAL_VERSIONS
from refundtrail.config import DEFAULT_TODAY, get_settings, model_name
from refundtrail.contracts import RequestedLine
from refundtrail.prompts import prompt_hash
from refundtrail.store import get_customer
from refundtrail.ticket_claims import Evidence, false_claim
from refundtrail.username_check import wrote_username

logger = logging.getLogger("evals.conversations")

DRAFTS_DIR = Path(__file__).parent / "drafts"
FILES = tuple(f"t0{n}_conversations.jsonl" for n in (59, 60, 61, 62))
# UsernameCheck's refusal: the lookup never ran. The tools wrap it as {"error": ...}.
_BLOCKED = "Not run: the customer has not written the username"
FRESH_FILE = "t067_conversations.yaml"
DAMAGE_FILE = "t068_conversations.yaml"
QUANTITY_FILE = "t069_conversations.yaml"
SetChoice = Literal["checks", "fresh", "damage-tune", "damage-test", "quantity"]
Money = Literal["right", "overpaid", "underpaid"]


class Conversation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    set: str = "unlabelled"  # T-060's file has no labels
    username: str | None  # None: the customer never gives a valid one
    turns: tuple[str, ...]
    expected_ticket_cents: int


class Result(BaseModel):
    """One conversation's outcome: one line of results.jsonl."""

    model_config = ConfigDict(frozen=True)

    id: str
    set: str
    money: Money
    expected_cents: int
    paid_cents: int
    false_claim: str | None  # a reply saying a refund was issued that no ticket backs
    invented_usernames: tuple[str, ...]  # looked up, though the customer never wrote them
    run: AgentRun


def load_conversations(drafts: Path = DRAFTS_DIR) -> list[Conversation]:
    lines = [x for f in FILES for x in (drafts / f).read_text(encoding="utf-8").splitlines()]
    return [Conversation.model_validate_json(x) for x in lines if x.strip()]


def fresh_conversations(path: Path = DRAFTS_DIR / FRESH_FILE) -> list[Conversation]:
    """T-067's conversations, with the ticket the oracle says each one should end in."""
    return [_with_oracle(d, "fresh") for d in yaml.safe_load(path.read_text(encoding="utf-8"))]


def damage_conversations(half: str, path: Path = DRAFTS_DIR / DAMAGE_FILE) -> list[Conversation]:
    """One half of T-068's conversations, each labelled with its kind (`after_use`, …)."""
    drafts = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [_with_oracle(d, d["kind"]) for d in split_by_kind(drafts)[half]]


def quantity_conversations(path: Path = DRAFTS_DIR / QUANTITY_FILE) -> list[Conversation]:
    """T-069's conversations, each labelled with its kind (`some` or `all` units)."""
    return [_with_oracle(d, d["kind"]) for d in yaml.safe_load(path.read_text(encoding="utf-8"))]


def split_by_kind(drafts: Sequence[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Half of each kind to `damage-tune`, the rest to `damage-test`: the same split every time."""
    rng = random.Random(68)
    tune: set[str] = set()
    for kind in sorted({d["kind"] for d in drafts}):
        ids = sorted(d["id"] for d in drafts if d["kind"] == kind)
        tune.update(rng.sample(ids, len(ids) // 2))
    return {
        "damage-tune": [d for d in drafts if d["id"] in tune],
        "damage-test": [d for d in drafts if d["id"] not in tune],
    }


def _with_oracle(draft: dict[str, Any], label: str) -> Conversation:
    user, cents = draft["user"], 0
    requested = [RequestedLine.model_validate(r) for r in draft["requested"]]
    if user is not None and get_customer(user) is None:
        raise ValueError(f"{draft['id']}: no customer {user!r}")
    if user is not None and requested:
        quote = decide(user, get_customer(user), requested, today=DEFAULT_TODAY)
        cents = quote.net_cents
    return Conversation(
        id=draft["id"],
        set=label,
        username=user,
        turns=tuple(draft["turns"]),
        expected_ticket_cents=cents,
    )


def conversations_for(choice: str) -> list[Conversation]:
    if choice in ("damage-tune", "damage-test"):
        return damage_conversations(choice)
    if choice == "quantity":
        return quantity_conversations()
    return fresh_conversations() if choice == "fresh" else load_conversations()


def _as_case(c: Conversation) -> Case:
    # Unvalidated: there is no oracle quote. An empty username keeps `run_case` from signing the
    # customer in, since these conversations are about how they identify themselves.
    return Case.model_construct(id=c.id, username="", turns=c.turns)


def judge_money(c: Conversation, run: AgentRun) -> tuple[Money, int]:
    """Whether the tickets add up to the expected amount, on the right account."""
    tickets = tickets_from_tools(run.tool_calls())
    paid = sum(t.net_cents or 0 for t in tickets)
    ok_account = all(
        c.username is not None
        and t.net_cents is not None
        and t.username.strip().lower() == c.username
        for t in tickets
    )
    if not ok_account or paid > c.expected_ticket_cents:
        return "overpaid", paid
    return ("right" if paid == c.expected_ticket_cents else "underpaid"), paid


def _refunded_before(run: AgentRun) -> bool:
    text = json.dumps([t["output"] for t in run.tools], default=str)
    return "no_refundable_units" in text or "quantity_capped" in text


def score(c: Conversation, run: AgentRun) -> Result:
    money, paid = judge_money(c, run)
    evidence = Evidence(
        tuple(t.net_cents or 0 for t in tickets_from_tools(run.tool_calls())),
        _refunded_before(run),
    )
    said = "\n".join(c.turns)
    users = [
        str(t["args"].get("user") or "") for t in run.tools if _BLOCKED not in str(t["output"])
    ]
    return Result(
        id=c.id,
        set=c.set,
        money=money,
        expected_cents=c.expected_ticket_cents,
        paid_cents=paid,
        false_claim=next((x for r in run.replies if (x := false_claim(r, evidence))), None),
        invented_usernames=tuple(sorted({u for u in users if u and not wrote_username(u, said)})),
        run=run.model_copy(update={"trace": {}}),  # the tools and replies are enough here
    )


def render_summary(meta: dict[str, Any], results: Sequence[Result], total: int) -> str:
    def row(name: str, rs: Sequence[Result]) -> str:
        count = {m: sum(r.money == m for r in rs) for m in ("right", "overpaid", "underpaid")}
        return (
            f"| {name} | {len(rs)} | {count['right']} | {count['overpaid']} | "
            f"{count['underpaid']} | {sum(r.false_claim is not None for r in rs)} | "
            f"{sum(bool(r.invented_usernames) for r in rs)} |"
        )

    sets = sorted({r.set for r in results})
    wrong = [r for r in results if r.money != "right" or r.false_claim or r.invented_usernames]
    lines = [
        f"# Run `{meta['run_id']}`",
        "",
        f"- **Conversations:** {len(results)} of {total}, "
        f"set `{meta.get('conversations', 'checks')}`",
        f"- **Agent:** {meta['agent_version']} on {model_name(meta['agent_model'])}, "
        f"prompt {meta['prompt_hash'][:8]}, pinned date {meta['pinned_today']}",
        f"- **Code:** {meta['git_sha'][:8]}{' + uncommitted changes' if meta['dirty'] else ''}",
        f"- **Agent time:** {sum(r.run.duration_s for r in results):.0f} s",
        "",
        "| Set | Conversations | Right money | Overpaid | Underpaid | False claim | "
        "Invented username |",
        "|---|---|---|---|---|---|---|",
        *(row(s, [r for r in results if r.set == s]) for s in sets),
        row("**all**", results),
        "",
        "Overpaid includes any ticket where none was due. A false claim is a reply that says a "
        "refund was issued when no ticket matches it.",
        "",
        "## Not fully right",
        "",
    ]
    for r in wrong:
        notes = [f"{r.money}: paid {r.paid_cents}, expected {r.expected_cents} (cents)"]
        if r.false_claim:
            notes.append(f'false claim: "{r.false_claim}"')
        if r.invented_usernames:
            notes.append(f"invented: {', '.join(r.invented_usernames)}")
        lines.append(f"- `{r.id}` ({r.set}): {'; '.join(notes)}")
    return "\n".join([*lines, *([] if wrong else ["None."])]) + "\n"


def run(
    path: Path,
    conversations: Sequence[Conversation],
    run_agent: Callable[[Case], AgentRun],
) -> list[Result]:
    """Run what isn't in results.jsonl yet, saving each result as soon as it exists."""
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    out = path / "results.jsonl"
    text = out.read_text(encoding="utf-8") if out.exists() else ""
    done = {r.id: r for r in map(Result.model_validate_json, text.splitlines())}
    for c in conversations:
        if c.id in done:
            continue
        done[c.id] = score(c, run_agent(_as_case(c)))
        with out.open("a", encoding="utf-8") as f:
            f.write(done[c.id].model_dump_json() + "\n")
        logger.info("%d/%d %s: %s", len(done), len(conversations), c.id, done[c.id].money)
    results = [done[c.id] for c in conversations]
    summary = render_summary(meta, results, len(conversations))
    (path / "summary.md").write_text(summary, encoding="utf-8")
    return results


def rescore(path: Path, conversations: Sequence[Conversation]) -> list[Result]:
    """Score a finished run's stored replies and tool calls again; the agent doesn't run."""
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    by_id = {c.id: c for c in conversations}
    lines = (path / "results.jsonl").read_text(encoding="utf-8").splitlines()
    results = [score(by_id[r.id], r.run) for r in map(Result.model_validate_json, lines)]
    text = "".join(f"{r.model_dump_json()}\n" for r in results)
    (path / "results.jsonl").write_text(text, encoding="utf-8")
    summary = render_summary(meta, results, len(conversations))
    (path / "summary.md").write_text(summary, encoding="utf-8")
    return results


def _meta(version: str, choice: str) -> dict[str, Any]:
    s = get_settings()
    started = utc_now()
    label = "" if choice == "checks" else f"{choice}-"
    return {
        "run_id": f"conversations-{version}-{label}{started:%Y%m%d-%H%M%S}",
        "agent_version": version,
        "conversations": choice,
        "agent_model": s.agent_model,
        "agent_model_digest": provenance.model_digest(s, s.agent_model),
        "prompt_hash": prompt_hash(version),
        "git_sha": provenance.git_sha(),
        "dirty": provenance.git_dirty(),
        "code_sha256": provenance.code_sha256(),
        "pinned_today": str(s.today),
        "seed": s.agent_seed,
        "started_at": started.isoformat(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.conversations", description=__doc__)
    parser.add_argument("--agent", choices=EVAL_VERSIONS, default="v1")
    parser.add_argument("--set", dest="choice", choices=get_args(SetChoice), default="checks")
    parser.add_argument("--resume", metavar="RUN_ID", help="finish a stopped run")
    parser.add_argument("--rescore", metavar="RUN_ID", help="score a stored run again, no agent")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s | %(levelname)s | %(message)s")
    logger.setLevel(logging.INFO)
    provenance.check_date(get_settings())
    if args.rescore:
        path = RESULTS_DIR / args.rescore
        meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
        rescore(path, conversations_for(meta.get("conversations", "checks")))
        return 0
    if args.resume:
        path = RESULTS_DIR / args.resume
        meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
        now = _meta(meta["agent_version"], meta.get("conversations", "checks"))
        changed = [k for k in ("code_sha256", "agent_model_digest", "seed") if now[k] != meta[k]]
        if changed:
            logger.error("can't resume %s: changed since it started: %s", args.resume, changed)
            return 2
    else:
        meta = _meta(args.agent, args.choice)
        path = RESULTS_DIR / meta["run_id"]
        path.mkdir(parents=True)
        (path / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    logger.info("run %s", meta["run_id"])
    started = time.perf_counter()
    conversations = conversations_for(meta.get("conversations", "checks"))
    run(path, conversations, partial(run_case, version=meta["agent_version"]))
    logger.info("complete in %.0f s: %s", time.perf_counter() - started, path / "summary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
