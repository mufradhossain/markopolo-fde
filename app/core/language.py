"""Which of the three languages a message is written in.

The reply must come in the language the customer used, so this is decided before
anything else. The three languages share two scripts:

- Bangla script (`bn`): a fair share of the letters are Bengali.
- Latin script, which is then either English (`en`) or Banglish (`banglish`): the same
  words as Bangla, typed with Latin letters the way people type them on a phone.

Telling English from Banglish is a word list, not a grammar. The strong markers are words
that are Bangla and nothing else. The weak ones are also English words or too short to
trust alone ("er", "ki", "ta"), so two different ones are needed. A short message such as
"ORD-2001 er status ki?" is Banglish by that rule.

The model does this job better once it is in the loop (phase 3). This stays as the check
on the model's answer and as the way the service works with no model at all.
"""

from __future__ import annotations

import re
from collections.abc import Collection

BN = "bn"
BANGLISH = "banglish"
EN = "en"
LANGUAGES = (BN, BANGLISH, EN)
LANGUAGE_NAMES = {BN: "Bangla", BANGLISH: "Banglish", EN: "English"}

# A message is Bangla script when at least this share of its letters are Bengali.
BN_SHARE = 0.25

STRONG_MARKERS = frozenset(
    {
        "amar",
        "amader",
        "amake",
        "ami",
        "apni",
        "apnar",
        "apnake",
        "apnader",
        "taka",
        "doya",
        "ekta",
        "ektu",
        "ekhon",
        "ekhono",
        "din",
        "diner",
        "koto",
        "korben",
        "korbo",
        "kora",
        "korte",
        "koren",
        "korchi",
        "korechi",
        "hobe",
        "hoy",
        "hoye",
        "hoyeche",
        "hoyegeche",
        "geche",
        "gese",
        "parben",
        "parbo",
        "parina",
        "parbona",
        "parbe",
        "nai",
        "jonno",
        "shathe",
        "sathe",
        "diye",
        "dite",
        "dile",
        "dichen",
        "theke",
        "khabar",
        "chobi",
        "dhonnobad",
        "vaiya",
        "bhai",
        "apu",
        "dukkhito",
        "kintu",
        "tader",
        "tomar",
        "jabe",
        "jodi",
        "ashbe",
        "asbe",
        "ashte",
        "bhalo",
        "valo",
        "paben",
        "pabo",
        "paichi",
        "pathan",
        "pathaben",
        "pathate",
        "janaben",
        "jante",
        "lagbe",
        "lage",
        "moddhe",
        "thikana",
        "ebong",
        "kichu",
        "shob",
        "sob",
        "kono",
        "kortei",
        "ferot",
        "shomoy",
        "somoy",
        "tarikh",
        "onurodh",
        "shuru",
        "suru",
        "shesh",
        "sesh",
        "hoyni",
        "hoynai",
        "niben",
        "bolen",
        "bolte",
        "chaile",
        "chai",
        "chen",
        "poriborton",
        "batil",
        "obostha",
        "kobe",
        "kothay",
        "nosto",
        "chhera",
        "chera",
        "kharap",
        "bhab",
        "achi",
        "thaken",
        "thakbe",
        "dorkar",
        "dilen",
        "diben",
        "chin",
        "chini",
    }
)
WEAK_MARKERS = frozenset(
    {"ta", "ti", "te", "er", "ki", "ke", "na", "ba", "den", "tai", "pore", "thik", "khan"}
)

_WORD = re.compile(r"[a-z]+")


def is_bengali(letter: str) -> bool:
    return 0x0980 <= ord(letter) <= 0x09FF


def letters_of(text: str) -> list[str]:
    return [character for character in text if character.isalpha()]


def detect(text: str) -> str:
    """The language of a customer message: bn, banglish or en."""
    letters = letters_of(text)
    if letters and sum(is_bengali(letter) for letter in letters) / len(letters) >= BN_SHARE:
        return BN
    return BANGLISH if looks_banglish(text) else EN


def looks_banglish(text: str) -> bool:
    words = set(_WORD.findall(text.lower()))
    if words & STRONG_MARKERS:
        return True
    return len(words & WEAK_MARKERS) >= 2


def script_of(text: str) -> str:
    """The script a piece of text is written in: `bn` or `latin`."""
    letters = letters_of(text)
    bengali = sum(is_bengali(letter) for letter in letters)
    return "bn" if letters and bengali / len(letters) >= BN_SHARE else "latin"


_ORDER_ID = re.compile(r"\b[A-Z]{1,3}-\d{2,5}\b")


def script_matches(reply: str, language: str, names: Collection[str] = ()) -> bool:
    """Is a reply written in the script its language uses?

    A reply in the wrong script is never shown, whatever else is right about it. Order IDs
    and `names`, the items on this customer's orders, are written in Latin letters in every
    language, so they count for neither side.
    """
    for name in sorted(names, key=len, reverse=True):
        reply = re.sub(re.escape(name), " ", reply, flags=re.IGNORECASE)
    letters = letters_of(_ORDER_ID.sub(" ", reply))
    if not letters:
        return False
    bengali = sum(is_bengali(letter) for letter in letters) / len(letters)
    if language == BN:
        return bengali >= 0.60
    return bengali <= 0.20
