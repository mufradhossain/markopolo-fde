"""The replies the service writes when no model is involved: fixed wording, filled with facts.

Only wording lives in replies.json. Every fact in a reply arrives through a placeholder
that the rules filled in from the customer's own orders and this brand's policy, so a
template can say "within {days} days" but can never itself contain a number of days, an
order ID, an amount or a date. tests/test_templates.py holds every template to that.

The wording is provisional until a native speaker has read it, and it is written in the
voice the candidate chose for the model's examples: polite, everyday, never stiff.

A missing placeholder is an error, not an empty string: a reply with a hole in it must
never reach a customer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.core.language import LANGUAGES

DATA_FILE = Path(__file__).with_name("replies.json")
DATA: dict = json.loads(DATA_FILE.read_text(encoding="utf-8"))
REPLIES: dict[str, dict[str, str]] = DATA["replies"]
STATUS_PHRASES: dict[str, dict[str, str]] = DATA["status_phrase"]

_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def keys() -> tuple[str, ...]:
    return tuple(REPLIES)


def placeholders_of(text: str) -> frozenset[str]:
    return frozenset(_PLACEHOLDER.findall(text))


def render(key: str, language: str, **context: object) -> str:
    """One template in one language, with every placeholder filled."""
    try:
        text = REPLIES[key][language]
    except KeyError as error:
        raise KeyError(f"no reply text for {key!r} in {language!r}") from error
    filled = " ".join(text.format(**context).split())
    # "the product's", when no item is known: a Bangla word takes the ending without a hyphen.
    return filled.replace("পণ্য-এর", "পণ্যের")


def status_phrase(status: str, language: str) -> str:
    return STATUS_PHRASES[status][language]


def bangla_digits(text: str) -> str:
    """The same number written with Bangla digits, for replies in Bangla script."""
    return text.translate(_DIGITS)


def every_text() -> list[tuple[str, str, str]]:
    """(where, language, text) for every template, for the checks and the review page."""
    rows = [
        ("status_phrase." + status, language, text)
        for status, by_language in STATUS_PHRASES.items()
        for language, text in by_language.items()
    ]
    rows += [
        ("replies." + key, language, text)
        for key, by_language in REPLIES.items()
        for language, text in by_language.items()
    ]
    return rows


def all_languages_present() -> list[str]:
    """What is missing from the file, as strings a test can print."""
    missing = []
    for group, table in (("status_phrase", STATUS_PHRASES), ("replies", REPLIES)):
        for key, by_language in table.items():
            for language in LANGUAGES:
                if language not in by_language:
                    missing.append(f"{group}.{key} has no {language}")
            for language in by_language:
                if language not in LANGUAGES:
                    missing.append(f"{group}.{key} has an unknown language {language}")
    return missing
