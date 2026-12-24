"""Read the rules code may act on out of a brand's policy text.

A brand changes its policy by adding a version with a date (app/api/policies.py), with no
redeploy, so the numbers cannot live in the code. Each rule below is one sentence shape
the policies use. A sentence that is not recognised leaves its rule unset, and an unset
rule means a person decides: the service never guesses what a policy meant. The upload
page shows what was understood before anything is saved.

A section headed "Notice (YYYY-MM-DD)" replaces the rules it restates from that day on.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace
from datetime import date
from functools import lru_cache

MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_NOTICE = re.compile(r"^#+\s*Notice\s*\((\d{4}-\d{2}-\d{2})\)\s*$", re.IGNORECASE | re.MULTILINE)
# A line that takes something back must not be read as granting it.
_NEGATIVE = re.compile(r"\b(?:not|no longer|never|cannot|can't|isn't|suspended)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Rules:
    return_days: int | None = None
    sale_return_days: int | None = None  # shorter window for sale items, when there is one
    sale_item: str = ""  # the kind of item on sale, singular
    sale_month: int | None = None
    returns_sealed_only: bool = False
    cancel_before: str = ""  # "shipped", "delivered", or "" when the policy is silent
    cancel_cod_only: bool = False
    address_before: str = ""
    damage_photo_required: bool = False
    damage_report_hours: int | None = None
    food_not_returnable: bool = False
    warranty_no_duration: bool = False
    delivery_dhaka: tuple[int, int] | None = None
    delivery_outside: tuple[int, int] | None = None

    def understood(self) -> dict[str, object]:
        return {
            name: value for name, value in asdict(self).items() if value not in (None, "", False)
        }


def rules_on(text: str, today: date) -> Rules:
    """The rules in effect on a day: the policy, then each notice already in force."""
    base, notices = _sections(text)
    rules = _read(base, Rules())
    for starts, section in notices:
        if starts <= today:
            rules = _read(section, rules)
    return rules


@lru_cache(maxsize=256)
def _sections(text: str) -> tuple[str, tuple[tuple[date, str], ...]]:
    pieces = _NOTICE.split(text)
    notices = [(date.fromisoformat(pieces[i]), pieces[i + 1]) for i in range(1, len(pieces) - 1, 2)]
    return pieces[0], tuple(sorted(notices))


def _read(section: str, rules: Rules) -> Rules:
    for raw in section.splitlines():
        line = raw.strip().lstrip("-* ").strip()
        low = line.lower()
        negative = _NEGATIVE.search(low) is not None

        if "return" in low and "food" not in low and not negative:
            if m := re.search(r"(\d+) days[^.]*for sale items and (\d+) days", low):
                rules = replace(rules, sale_return_days=int(m[1]), return_days=int(m[2]))
            elif low.startswith("return") and (m := re.search(r"(\d+) days", low)):
                # A new single window replaces both of the old ones.
                rules = replace(rules, return_days=int(m[1]), sale_return_days=None)
            if low.startswith("return"):
                rules = replace(rules, returns_sealed_only="sealed" in low)
        elif low.startswith("return") and negative:
            rules = replace(rules, return_days=None, sale_return_days=None)
        if (m := re.match(r"(\w+?)s? are sale items during (\w+)", low)) and m[2] in MONTHS:
            rules = replace(rules, sale_item=m[1], sale_month=MONTHS.index(m[2]) + 1)
        if "food" in low and re.search(r"cannot be returned|not returnable", low):
            rules = replace(rules, food_not_returnable=True)
        if "damaged" in low and "refund" in low:
            if m := re.search(r"within (\d+) hours", low):
                rules = replace(rules, damage_report_hours=int(m[1]))
            if "photo required" in low:
                rules = replace(rules, damage_photo_required=True)
        if low.startswith("cancel") or "can be cancelled" in low:
            before = ""
            if not negative:
                if re.search(r"until (?:the order is )?shipped|before shipping", low):
                    before = "shipped"
                elif re.search(r"before delivery|until (?:the order is )?delivered", low):
                    before = "delivered"
            rules = replace(rules, cancel_before=before, cancel_cod_only=low.startswith("cod "))
        if low.startswith("address change"):
            allowed = re.search(r"only before shipping|until (?:the order is )?shipped", low)
            rules = replace(rules, address_before="shipped" if allowed and not negative else "")
        if low.startswith("warranty"):
            rules = replace(rules, warranty_no_duration="must not state a duration" in low)
        if low.startswith("delivery"):
            inside = re.search(r"(\d+)\s*-\s*(\d+) days in dhaka", low)
            outside = re.search(r"(\d+)\s*-\s*(\d+) days outside dhaka", low)
            rules = replace(
                rules,
                delivery_dhaka=(int(inside[1]), int(inside[2])) if inside else None,
                delivery_outside=(int(outside[1]), int(outside[2])) if outside else None,
            )
    return rules
