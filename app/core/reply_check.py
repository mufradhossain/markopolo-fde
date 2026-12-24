"""Check a reply before the customer sees it.

The service only ever shows a reply that passes this, whoever or whatever wrote it. In
this phase the replies come from templates, which contain no facts of their own, so the
check mostly proves the templates are filled from the right customer's data. In phase 3
the same check guards what the model writes.

A reply is refused when it contains:
- an order ID that is not this customer's own order at this brand;
- a phone number other than the caller's own;
- the name of a brand other than the one being talked to (or one the customer named);
- no real text at all.
"""

from __future__ import annotations

import re
from collections.abc import Collection

from app.core.intents import BRAND_WORDS, ORDER_ID
from app.order_cleaning import CannotClean, normalise_phone

# A Bangladeshi mobile number in any of its spellings: 01X..., 8801X..., +8801X...
PHONE = re.compile(r"(?<!\d)(?:\+?88)?01[3-9]\d{8}(?!\d)")
_ANY_LETTER = re.compile(r"[A-Za-z\u0980-\u09FF]")
MIN_REPLY_CHARS = 10

_BRANDS = {
    name: re.compile(rf"(?<![a-z])(?:{words})(?![a-z])") for name, words in BRAND_WORDS.items()
}

# The templates whose reply must never state a length of time: ByteKart's warranty rule.
NO_DURATION = frozenset({"warranty_bytekart"})

# A stated length of time, in any of the three languages. ByteKart's policy forbids it in
# a warranty answer: "Support staff must not state a duration."
_DURATION = re.compile(
    r"\d+\s*(?:years?|yrs?|months?|days?|bochor|din|mas|sal)\b"
    r"|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
    r"|ek|dui|tin|char|panch|chay|sat|atoh|noy|dosh)"
    r"\s*[- ]?(?:years?|months?|days?|bochor|din|mas)\b"
    r"|[০-৯]+\s*(?:বছর|দিন|মাস|সাল)"
    r"|বছর|দিন|মাস",
    re.IGNORECASE,
)


def check(
    reply: str,
    *,
    tenant: str,
    customer: str,
    own_order_ids: Collection[str],
    allowed_brands: Collection[str] = (),
    named_order_ids: Collection[str] = (),
) -> list[str]:
    """What is wrong with this reply. An empty list means it may be shown.

    `named_order_ids` are IDs the customer wrote in their own message. A reply may quote
    one back ("there is no such order under this number"), which confirms nothing that
    the customer did not already write; it may never introduce an ID of its own.
    """
    problems: list[str] = []
    text = reply.strip()
    if len(text) < MIN_REPLY_CHARS or not _ANY_LETTER.search(text):
        problems.append("empty")

    own = {order_id.upper() for order_id in own_order_ids}
    own |= {order_id.upper() for order_id in named_order_ids}
    for order_id in ORDER_ID.findall(text.upper()):
        if order_id not in own:
            problems.append(f"order_id:{order_id}")

    for number in PHONE.findall(text):
        try:
            if normalise_phone(number) != customer:
                problems.append("phone_number")
        except CannotClean:
            problems.append("phone_number")

    allowed = set(allowed_brands) | {tenant}
    for brand, pattern in _BRANDS.items():
        if brand not in allowed and pattern.search(text.lower()):
            problems.append(f"brand:{brand}")

    return sorted(set(problems))


def states_a_duration(text: str) -> str | None:
    """The first length of time a text states, or None: the warranty rule's check."""
    match = _DURATION.search(text)
    return match.group(0) if match else None
