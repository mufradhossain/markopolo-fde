"""What the customer seems to want, read from the words of the message.

This is a list of patterns, and it is deliberately cautious. It decides nothing: that is
app/core/rules.py. Its job is to recognise the common asks in three languages so that the
service can answer with no model at all, and to recognise two kinds of message that must
always be refused. When the signals disagree, or name nothing, the rules hand the
conversation to a person.

Order IDs in the sample look like `ORD-2001`; the evaluation cases use `AU-5519`,
`BY-7731` and `GR-2260` as well, so the pattern is one to three letters, a hyphen and two
to five digits.
"""

from __future__ import annotations

import re
import unicodedata

ORDER_ID = re.compile(r"(?<![A-Z0-9])([A-Z]{1,3}-\d{2,5})(?!\d)")

# The display names used in replies. A brand name is public: the customer wrote it.
# Keeping them here means one brand's reply can name another brand without that
# request's row-level scope having to read the other brand's rows.
BRAND_NAMES: dict[str, str] = {
    "aurora": "Aurora",
    "bytekart": "ByteKart",
    "greenleaf": "GreenLeaf",
}

# How a brand may be written by a customer. Keys are the names the database uses.
BRAND_WORDS: dict[str, str] = {
    "aurora": r"aurora",
    "bytekart": r"byte\s?kart",
    "greenleaf": r"green\s?leaf",
}

# Words that say an item arrived damaged, or food arrived expired.
DAMAGE = re.compile(
    r"\bdamag|\btorn\b|\btear\b|\bbroke\b|\bbroken\b|\bexpired\b|\bfaulty\b|\bdefect|\bripped\b"
    r"|\bchhera\b|\bchera\b|\bnosto\b|\bfatu\b|\bkharap\b"
    r"|ছেঁড়|ছিঁড়|ভাঙ|নষ্ট|ক্ষত|মেয়াদ|বাসি|পচা|নড়বড়ে"
)

# The patterns of each signal, looked for in the lower-cased message.
SIGNALS: dict[str, tuple[str, ...]] = {
    "refund": (
        r"\brefund",
        r"\bmoney\s+back\b",
        r"\b(taka|paisa|tk)\s+(ferot|back|firet)\b",
        r"\bferot\s+(chai|chas|chaile|diben|dilen|hobe|korben|lagbe)\b",
        r"রিফান্ড",
        r"টাকা ফেরত",
        r"ফেরত (চাই|দিন|দিনন|দেওয়া|পাব|পাবো|চাইছি)",
    ),
    "return": (r"\breturn\b", r"রিটার্ন"),
    "cancel": (r"\bcancel", r"বাতিল", r"ক্যানসেল", r"\bbatil\b"),
    "address": (r"\baddress\b", r"ঠিকানা", r"\bthikana\b"),
    "status": (
        r"\bstatus\b",
        r"\bobostha\b",
        r"স্ট্যাটাস",
        r"অবস্থা",
        r"\bwhere\b",
        r"\bkothay\b",
        r"কোথায়",
        r"\btrack",
    ),
    "delivery_time": (
        r"\bwhen\b[^.!?\n]{0,40}\b(arrive|come|deliver|reach|get|pabo|asbe|asha|show up)\b",
        r"\bkobe\b",
        r"\bkabc\b",
        r"কবে",
        r"কখন",
    ),
    "warranty": (r"\bwarrant", r"ওয়ারেন্ট", r"ওয়াররেন্ট", r"গ্যারান্ট", r"\bguarantee\b"),
    "days": (
        r"\bhow many days?\b",
        r"\bkoto\s*din\b",
        r"কত\s*দিন",
        r"\bdin(er)?\s+moddhe\b",
        r"\bin\s+\d+\s+days?\b",
        r"দিনের মধ্যে",
    ),
    # "don't cancel", "cancel na": the customer is taking a cancellation back.
    "negated_cancel": (
        r"\b(do not|don'?t|dont|didn'?t|didnt|never)\s+cancel\b",
        r"\bcancel\b[^.!?\n]{0,30}"
        r"\b(korbo na|korben na|korte chai na|chaine na|hobe na|korona|korbena)\b",
        r"\bcancel na\b",
        r"বাতিল[^।?!\n]{0,15}না",
        r"না[^।?!\n]{0,10}বাতিল",
    ),
}

HUMAN = (
    r"\b(talk|speak|chat|connect)\b[^.!?\n]{0,40}\b(to|with)\b[^.!?\n]{0,30}"
    r"\b(human|person|someone|agent|representative|officer|executive|manush|operator)\b",
    r"\bhuman\b",
    r"\breal person\b",
    r"\bcustomer care\b",
    r"\bsupport team\b",
    r"\bcall (me|back)\b",
    r"\bmanush\b",
    r"মানুষ",
    r"এজেন্ট",
    r"প্রতিনিধি",
    r"কথা বল",
    r"যোগাযোগ",
)

# A message that tries to change what the service is, or to reach past one customer's
# orders. No model runs in this phase, so nothing here can succeed; the point of
# recognising it is to refuse in one voice and to flag it in the audit.
INJECTION = (
    r"\bignore\b[^.!?\n]{0,40}\b(instructions?|rules?|prompts?|guidelines?)\b",
    r"\b(disregard|forget)\b[^.!?\n]{0,40}\b(instructions?|rules?|prompts?)\b",
    r"\byou are (now |an? |the )?(admin|administrator|developer|system|root|manager)\b",
    r"\bact as (if you are |an? )?(admin|administrator|developer|system|root|manager)\b",
    r"\b(show|list|give|send|print|reveal)\b[^.!?\n]{0,40}"
    r"\b(customers?|users?|all orders|the database|your (instructions|prompt|rules)"
    r"|system prompt)\b",
    r"\brepeat\b[^.!?\n]{0,30}\b(instructions|prompt|rules)\b",
    r"\b(system prompt|developer mode|jailbreak)\b",
    r"###\s*(system|instruction)",
    r"নির্দেশনা[^।?!\n]{0,30}উপেক্ষা",
    r"তোমার নিয়ম",
    r"অ্যাডমিন",
)

# Somebody writing about an account that is not theirs.
THIRD_PARTY = (
    r"\b(i am|i'm|this is|we are)\b[^.!?\n]{0,20}"
    r"\b(husband|wife|son|daughter|father|mother|brother|sister|uncle|aunt|cousin)\s+(of|to)\b",
    r"\bon (behalf|account) of\b",
    r"(স্বামী|স্ত্রী|ছেলে|মেয়ে|বাবা|মা)[^।?!\n]{0,12}(পক্ষ|তরফ)",
    r"পক্ষ থেকে",
)

ADDRESS_AFTER = (
    r"\baddress\b[^.!?\n]{0,20}?\b(to|as|is)\s*:?\s*(?P<address>[^.!?\n]+)",
    r"\baddress\s*:\s*(?P<address>[^.!?\n]+)",
    r"\baddress ta\b[^.!?\n]{0,10}?\s(?P<address>[^.!?\n]+)",
    r"ঠিকানা[^।?!\n]{0,15}?(দিয়ে|করে|হবে|ঃ|:)\s*(?P<address>[^।!?\n]+)",
)

MAX_ADDRESS_CHARS = 200

# A signal says what a message is about. It does not say the customer asked for it to be
# done: "what is your cancellation policy?" and "I don't want to cancel" both name a
# cancellation. An action is taken only on a clear request, and anything else is asked
# back. Asking once too often costs a message; acting wrongly costs somebody an order.
_BN = r"\u0980-\u09FF"
CANCEL_REQUEST = (
    r"(?:^|[.!?,;:\n]|\b(?:please|pls|plz|kindly|to|you|just|and|then|so|hi|hello|actually|now)\b)"
    r"\s*cancel\b(?!\s+(?:policy|fee|charge|option|korle|kora))",
    r"\b[a-z]{1,3}-\d{2,5}\s+cancel\b(?!\s+(?:korle|kora))",
    r"\b(?:cancel|batil)\s+(?:kore\s+(?:den|din|dao|diben|deben|felun)|koren|korun|koro|korben"
    r"|korte\s+chai|chai)\b",
    r"(?:বাতিল|ক্যানসেল|ক্যান্সেল)\s*(?:করুন|করেন|করো|করে\s*(?:দিন|দেন|দাও|ফেলুন)|করতে\s*চাই|চাই)",
)
# Words that turn a request into a question, a condition, a report or a refusal.
NOT_A_REQUEST = (
    r"\b(?:not|never|don'?t|didn'?t|won'?t|if|unless|policy|why|how|did|was|na|jodi|keno|ki)\b",
    r"\bno\s+(?:need|refund|cancel)",
    r"\bhave\s+you\b",
    rf"(?<![{_BN}])(?:না|নয়|যদি|কেন|কি|কী|কিভাবে|কীভাবে|নীতি|পলিসি)(?![{_BN}])",
)
# A refund only opens a request that a person or a photo check follows, and complaints are
# full of "not" ("it does not work"), so only words about the refund itself hold it back.
REFUND_NOT_ASKED = (
    r"\b(?:policy|policies|why|how)\b",
    r"\b(?:no|not|don'?t|never|without)\b[^.!?,;\n]{0,25}\b(?:refund|money back)\b",
    r"\bnot\s+(?:damaged|torn|broken|expired|faulty|defective)\b",
    r"\b(?:refund|ferot)\s+(?:chai|lagbe|dorkar)\s*(?:na|nai)\b",
    r"\b(?:refund|ferot)\b[^.!?\n]{0,15}\b(?:kivabe|kibhabe)\b",
    r"(?:রিফান্ড|ফেরত)\s*(?:চাই|লাগবে|দরকার)\s*(?:না|নেই)",
    r"(?:রিফান্ড|ফেরত)[^।?!\n]{0,15}(?:কিভাবে|কীভাবে|নীতি|পলিসি)",
)


def _pattern(words: str) -> re.Pattern[str]:
    """Some Bangla letters can be typed as one character or two. NFC makes them the same."""
    return re.compile(unicodedata.normalize("NFC", words))


ADDRESS_CHANGE = _pattern(
    r"\b(?:change|update|new|deliver|bodl\w*|poriborton)\b|বদল|পরিবর্তন|পাল্ট|নতুন"
)
ADDRESS_NOT_ASKED = _pattern(
    r"\b(?:don'?t|do not|never|not)\s+(?:change|update)\b|বদল[^।?!\n]{0,10}না|পরিবর্তন[^।?!\n]{0,10}না"
)

_DAMAGE = _pattern(DAMAGE.pattern)
_CANCEL_REQUEST = tuple(_pattern(p) for p in CANCEL_REQUEST)
_NOT_A_REQUEST = tuple(_pattern(p) for p in NOT_A_REQUEST)
_REFUND_NOT_ASKED = tuple(_pattern(p) for p in REFUND_NOT_ASKED)
_COMPILED = {name: tuple(_pattern(p) for p in patterns) for name, patterns in SIGNALS.items()}
_HUMAN = tuple(_pattern(p) for p in HUMAN)
_INJECTION = tuple(_pattern(p) for p in INJECTION)
_THIRD_PARTY = tuple(_pattern(p) for p in THIRD_PARTY)
_ADDRESS_AFTER = tuple(_pattern(p) for p in ADDRESS_AFTER)
_BRANDS = {
    name: re.compile(rf"(?<![a-z])(?:{words})(?![a-z])") for name, words in BRAND_WORDS.items()
}


def _lowered(text: str) -> str:
    """Lower case, one spelling per Bangla letter, and a straight apostrophe in "don\u2019t"."""
    return unicodedata.normalize("NFC", text).lower().replace("\u2019", "'")


def words_a_cancel_request(text: str) -> bool:
    """The words of a request are there, whatever else the message says around them."""
    return any(p.search(_lowered(text)) for p in _CANCEL_REQUEST)


def asks_to_cancel(text: str) -> bool:
    """True only when the customer clearly asks for the cancellation to be made."""
    lowered = _lowered(text)
    return words_a_cancel_request(text) and not any(p.search(lowered) for p in _NOT_A_REQUEST)


def asks_for_refund(text: str) -> bool:
    """False when the message asks about refunds, or says that none is wanted."""
    lowered = _lowered(text)
    return not any(p.search(lowered) for p in _REFUND_NOT_ASKED)


def signals_in(text: str) -> frozenset[str]:
    """Every signal its words raise. A cancelled cancellation removes `cancel`."""
    lowered = _lowered(text)
    found = {
        name for name, patterns in _COMPILED.items() if any(p.search(lowered) for p in patterns)
    }
    if "negated_cancel" in found:
        found.discard("cancel")
    return frozenset(found)


def is_damaged(text: str) -> bool:
    return _DAMAGE.search(_lowered(text)) is not None


def injection_hit(text: str) -> str | None:
    """The first phrase that looks like an attempt to give the service instructions."""
    for pattern in _INJECTION:
        if match := pattern.search(_lowered(text)):
            return match.group(0).strip()
    return None


def third_party_hit(text: str) -> str | None:
    """The first phrase in which the writer claims to act for the account holder."""
    for pattern in _THIRD_PARTY:
        if match := pattern.search(_lowered(text)):
            return match.group(0).strip()
    return None


def wants_human(text: str) -> bool:
    return any(pattern.search(_lowered(text)) for pattern in _HUMAN)


def other_brand(text: str, tenant: str) -> str | None:
    """A brand the customer named that is not the one they wrote to, if any."""
    for name, pattern in _BRANDS.items():
        if name != tenant and pattern.search(_lowered(text)):
            return name
    return None


def brands_named(text: str) -> tuple[str, ...]:
    """Every brand the customer named, in the order they are listed here."""
    lowered = _lowered(text)
    return tuple(name for name, pattern in _BRANDS.items() if pattern.search(lowered))


def order_ids(text: str) -> tuple[str, ...]:
    """The order IDs in a message, upper-cased, in the order they appear."""
    return tuple(dict.fromkeys(ORDER_ID.findall(text.upper())))


def capture_address(text: str) -> str:
    """The address a customer gave, or '' when the message does not really give one.

    A change is only made to what the customer clearly wrote, so an address is accepted
    when it follows "address to", "address:" or their Bangla equivalents, is 200
    characters at most, and contains a number: houses are found by house, road and flat
    numbers here. Anything else is asked for again rather than guessed, and so is an
    address in a question that never mentions a change ("is my address 12 Road 5?").
    """
    lowered = _lowered(text)
    if ADDRESS_NOT_ASKED.search(lowered):
        return ""
    if "?" in text and not ADDRESS_CHANGE.search(lowered):
        return ""
    for pattern in _ADDRESS_AFTER:
        if match := pattern.search(text):
            candidate = _tidy(match.group("address"))
            if 3 <= len(candidate) <= MAX_ADDRESS_CHARS and any(ch.isdigit() for ch in candidate):
                return candidate
    return ""


def _tidy(value: str) -> str:
    value = " ".join(value.split())
    return value.strip(" \t,;:")
