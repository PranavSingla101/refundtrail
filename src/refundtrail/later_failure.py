"""Which items the customer says worked at first and failed later (T-068).

The damage exception is for items that *arrived* damaged or defective (policy rule 9, D-064).
"The headphones worked fine for a month and now nothing" isn't that, but the model often claimed
damage for it anyway.

Taking a claim off can cost a customer money they are owed, so this needs a sign of time passing
*and* a sign that the item was good before, and gives way to any hint of a fault on arrival.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from refundtrail.item_check import names_item

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_CLAUSE_END = re.compile(
    r"[,;:]\s*|\s+-+\s+|\s*[–—]\s*|\s+(?:but|and|then|so|while)\s+", re.IGNORECASE
)

_UNIT = r"(?:days?|weeks?|months?|years?|evenings?|nights?|mornings?|wash(?:es)?|wears?|uses?)"
_SPAN = rf"(?:\w+\s+){{0,5}}?{_UNIT}"
# "After a week of jogging", "ten days in", "two months later": time passed before the fault.
_AFTER_USE = re.compile(
    rf"\bafter\s+{_SPAN}\b|\b{_UNIT}\s+(?:in|later|on)\b(?!\s+(?:the|a|my)\b)|\bafter\s+(?:\w+\s+)?(?:using|wearing|washing)\b",
    re.IGNORECASE,
)
_TIME = re.compile(
    rf"\b(?:for|over|within|since|past|last|first|every|each)\s+{_SPAN}\b|\bago\b|\buntil\b"
    r"|\btill?\b|\bnow\b|\brecently\b|\blately\b|\bsuddenly\b|\byesterday\b|\btoday\b"
    r"|\bthis\s+(?:morning|afternoon|week|evening)\b|\bdaily\b|\bsince\b|\bat\s+first\b"
    r"|\binitially\b|\boriginally\b|\beventually\b|\bany\s*more\b|\bno\s+longer\b",
    re.IGNORECASE,
)
_GOOD_WORD = (
    r"fine|well|great(?:ly)?|perfect(?:ly)?|nicely|ok(?:ay)?|good|lovely|brilliant(?:ly)?"
    r"|beautifully|flawless(?:ly)?|happily|normal(?:ly)?|spot\s+on|a\s+treat|a\s+charm|a\s+dream"
    r"|reliably|properly|solid|intact|working|alright|all\s+right|undamaged"
)
_WAS_GOOD = re.compile(
    rf"(?<!not\s)(?<!never\s)(?<!n['’]t\s)\b(?:worked|ran|was|were|been|held|looked|tasted|played"
    r"|charged|went|did|arrived|came|started\s+out|used\s+to|behaved|performed|kept)\b"
    rf"(?!\s+(?:not|never))(?:\s+\w+){{0,4}}?\s+(?:{_GOOD_WORD})\b"
    r"|\b(?:it|they|which)\s+(?:worked|used\s+to\s+\w+)\b"
    r"|\bno\s+(?:complaints?|problems?|issues?|trouble)\b",
    re.IGNORECASE,
)
_BEGAN = re.compile(
    r"\b(?:start(?:ed|s)?|began|begun|stopp?(?:ed|s)|quit|died|packed\s+(?:in|up)|gave\s+(?:up|out|way)"
    r"|given\s+(?:up|out|way)|conked\s+out|wor(?:n|e)\s+(?:out|through|thin)|and\s+then|no\s+longer"
    r"|any\s*more)\b",
    re.IGNORECASE,
)
_FAULTY_FROM_START = re.compile(
    r"\bnever\s+(?:\w+\s+)?(?:work|turn|power|switch|ma[dk]e|clos|clip|charg|start|fit|play|connect"
    r"|function|open|seal|lit|light)\w*|\bnot\s+once\b|\balready\b|\blike\s+(?:that|this)\b"
    r"|\b(?:from|since)\s+(?:the\s+)?(?:very\s+)?(?:start|beginning|outset|day\s+one|first|moment)\b"
    r"|\balways\s+been\b|\bto\s+begin\s+with\b|\bbrand\s+new\b|\bstraight\s+(?:out|away)\b"
    r"|\b(?:open|unpack|unwrapp?|unbox|unfold|unzipp?|unroll)(?:ed|ing)\b"
    r"|\b(?:when|as|once|moment|first\s+time)\s+(?:I|we)\s+(?:\w+\s+)?(?:got|pulled|took|lifted"
    r"|plugged|switched|turned|tried|put)\b"
    r"|\b(?:out\s+of|in(?:side)?)\s+(?:the|its|their)\s+(?:\w+\s+)?(?:box|bag|pack(?:et|aging|age)?"
    r"|parcel|foam|wrapp(?:ing|er)|envelope)\b"
    r"|\b(?:arriv(?:ed|es|al)|deliver(?:ed|y)|received|sent\s+me|turned\s+up|showed\s+up)\b"
    # Not "the sole came away".
    r"|\b(?:it|they|that|which|\w+)\s+came\b(?!\s+(?:off|apart|loose|away|undone|unstuck|out|to)\b)",
    re.IGNORECASE,
)


def failed_later(text: str) -> bool:
    """Whether the text says the item was good at first and failed with time or use."""
    clauses = [c for s in _SENTENCE_END.split(text) for c in _CLAUSE_END.split(s)]
    # "It arrived in perfect condition" is a good start, not a fault on arrival.
    if any(_FAULTY_FROM_START.search(c) and not _WAS_GOOD.search(c) for c in clauses):
        return False
    if _AFTER_USE.search(text):
        return True
    return bool(_TIME.search(text) and (_WAS_GOOD.search(text) or _BEGAN.search(text)))


def _about_each(items: Sequence[str], text: str) -> dict[str, list[str]]:
    """What the customer said about each item: a part that names none is about the last one."""
    parts: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        named = sum(names_item(i, sentence) for i in items)
        parts += _CLAUSE_END.split(sentence) if named > 1 else [sentence]
    about: dict[str, list[str]] = {i: [] for i in items}
    current: list[str] = []
    unplaced: list[str] = []
    for part in parts:
        named_here = [i for i in items if names_item(i, part)]
        if len(named_here) > 1:  # still about several: says nothing about one of them
            continue
        if named_here:
            current = named_here
            about[current[0]] += unplaced
            unplaced = []
        if current:
            about[current[0]].append(part)
        else:
            unplaced.append(part)
    return about


def items_failed_later(claimed: Sequence[str], known: Sequence[str], text: str) -> set[str]:
    """The claimed items that failed later. `known`: every item the customer could mean."""
    about = _about_each(list(dict.fromkeys([*claimed, *known])), text)
    if not any(about.values()):  # "it worked for a month": clear only with a single item
        return set(claimed) if len(claimed) == 1 and failed_later(text) else set()
    return {i for i in claimed if about[i] and failed_later("\n".join(about[i]))}
