"""Clean the client's order export before the service reads it.

The brief asks for three buckets: what was fixed, what was rejected and what could
not be decided. Every rule here is a pure function, and none of them guesses. A rule
changes a value only when the export itself proves what the value must be. When it
cannot, the value is left empty, the order is flagged, and a person decides.

Two things stop the whole run, with nothing written: a file that cannot be read as
orders (a changed header, a row with the wrong number of fields, an order without an
ID), and two rows that claim the same brand and order ID but differ. Both need a
person, and a half-trusted export is worse than none.

In a clean order an empty value means "not established". `flags` names what the
service must check before it acts on the order:

- `status_unknown`: nothing automatic may change the order's state.
- `amount_corrected`, `total_mismatch`: money actions on it need a person.
- `quarantined`: lookup only. No automatic action of any kind.
- `phone_unknown`: it cannot be matched to a sender; it is found by order ID only.
- `date_unknown`, `payment_unknown`, `tenant_unknown`: as the names say.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date
from typing import Any

FIXED = "fixed"
REJECTED = "rejected"
UNDECIDED = "undecided"
BUCKETS = (FIXED, REJECTED, UNDECIDED)

HEADER = (
    "order_id",
    "tenant",
    "phone",
    "item",
    "qty",
    "total_bdt",
    "order_date",
    "status",
    "payment",
)

# The words the export uses, exactly as printed. Anything else is flagged, never mapped.
STATUSES = frozenset({"placed", "packed", "shipped", "delivered", "cancelled"})
PAYMENT_METHODS = frozenset({"card", "COD", "bKash"})

# Every rule: its bucket, and one sentence a reader can act on. A rule with no findings
# in a run still appears in the report, so that a check is seen to have been made.
RULES: dict[str, tuple[str, str]] = {
    "whitespace": (FIXED, "Spaces at the edges of a field are removed."),
    "phone_format": (FIXED, "Phone numbers are written one way: +880, then ten digits."),
    "date_format": (FIXED, "Dates are written one way: YYYY-MM-DD. Slashed dates are day first."),
    "duplicate_row": (
        FIXED,
        "A later row identical to an earlier one is removed; the first is kept.",
    ),
    "negative_total": (
        FIXED,
        "A negative total that equals the item's price times quantity is made positive. "
        "The order is flagged, so money actions on it need a person.",
    ),
    "date_impossible": (
        REJECTED,
        "The date is not a real calendar day. The order is kept for lookup only.",
    ),
    "date_unknown_format": (
        REJECTED,
        "The date is in a format this service does not read. The order is kept for lookup only.",
    ),
    "blank_status": (
        UNDECIDED,
        "The status is empty. The order is kept and flagged; nothing automatic changes it.",
    ),
    "unknown_status": (
        UNDECIDED,
        "The status is not a word the export uses. It is treated as unknown.",
    ),
    "blank_date": (UNDECIDED, "The order date is empty. The order is kept and flagged."),
    "unknown_payment": (
        UNDECIDED,
        "The payment method is not a word the export uses. A refund on it needs a person.",
    ),
    "unknown_tenant": (
        UNDECIDED,
        "The brand has no policy file, so the service cannot answer for it.",
    ),
    "phone_unknown": (
        UNDECIDED,
        "The phone number is not a Bangladeshi number in a known spelling. "
        "The order is found by order ID only.",
    ),
    "total_mismatch": (
        UNDECIDED,
        "The total differs from the price every other row gives for that item, and no rule says "
        "which is wrong. Money actions on it need a person.",
    ),
}

# The flag a rule leaves on the order. Rules that only correct a value leave none.
FLAG_FOR_RULE = {
    "negative_total": "amount_corrected",
    "date_impossible": "quarantined",
    "date_unknown_format": "quarantined",
    "blank_status": "status_unknown",
    "unknown_status": "status_unknown",
    "blank_date": "date_unknown",
    "unknown_payment": "payment_unknown",
    "unknown_tenant": "tenant_unknown",
    "phone_unknown": "phone_unknown",
    "total_mismatch": "total_mismatch",
}

WHOLE_NUMBER = re.compile(r"-?\d+")
POSITIVE_WHOLE_NUMBER = re.compile(r"[1-9]\d*")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
# The export writes slashed dates zero-padded (07/12/2026). A single digit is accepted too.
SLASHED_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
DAY_MONTH_YEAR_DATE = re.compile(r"(\d{1,2}) ([A-Za-z]{3}) (\d{4})")
# Spelled out, so the result does not depend on the machine's locale.
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


class CleaningError(Exception):
    """The export cannot be read as orders. Nothing is written; a person must look."""


class CannotClean(Exception):
    """A value that no rule can establish."""

    def __init__(self, rule: str, reason: str) -> None:
        super().__init__(reason)
        self.rule = rule
        self.reason = reason


@dataclass(frozen=True)
class RawRow:
    """One line of the export, as written."""

    line: int  # 1-based line number; the header is line 1
    values: tuple[str, ...]  # one value per column of HEADER, not stripped


@dataclass(frozen=True)
class Finding:
    """One change, or one thing that could not be decided, on one field of one row."""

    line: int
    tenant: str
    order_id: str
    field: str
    before: str
    after: str
    rule: str
    bucket: str


@dataclass
class Order:
    """One order the service may hold."""

    line: int
    order_id: str
    tenant: str
    phone: str
    item: str
    qty: int
    total_bdt: int
    order_date: str  # YYYY-MM-DD, or "" when it could not be established
    status: str  # as printed, or "" when unknown
    payment: str
    flags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Result:
    """Everything the report is built from. Every number in it is computed."""

    source_sha256: str
    rows_in: int
    orders: tuple[Order, ...]
    findings: tuple[Finding, ...]
    counts: dict[str, int]  # findings per rule, including rules at zero
    evidence: dict[str, Any]  # what the file shows about each format
    price_check_skipped: int  # rows not checked, because their item sold at several prices


# ------------------------------------------------------------------ single values


def normalise_phone(raw: str) -> str:
    """Write a Bangladeshi number one way: +880, then ten digits.

    The export uses four spellings of the same numbers: +8801716252221, 01716252221,
    01739-673100 and 8801788590039. The service matches a sender to orders with this
    same function, so both sides are normalised alike.
    """
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 13 and digits.startswith("880"):
        return "+" + digits
    if len(digits) == 11 and digits.startswith("0"):
        return "+880" + digits[1:]
    raise CannotClean("phone_unknown", f"{raw!r} is not a Bangladeshi number in a known spelling")


def normalise_date(raw: str) -> str:
    """Write a date one way, YYYY-MM-DD. Slashed dates are day first.

    The export proves that itself: 27 slashed dates have a day above 12, and none has
    a month above 12.
    """
    text = raw.strip()
    year_month_day = _year_month_day(text)
    if year_month_day is None:
        raise CannotClean(
            "date_unknown_format", f"{text!r} is not a date in a format this service reads"
        )
    try:
        return date(*year_month_day).isoformat()
    except ValueError as error:
        raise CannotClean("date_impossible", f"{text!r} is not a real calendar date") from error


def _year_month_day(text: str) -> tuple[int, int, int] | None:
    if ISO_DATE.fullmatch(text):
        year, month, day = text.split("-")
        return int(year), int(month), int(day)
    if match := SLASHED_DATE.fullmatch(text):
        day, month, year = match.groups()
        return int(year), int(month), int(day)
    if match := DAY_MONTH_YEAR_DATE.fullmatch(text):
        day, month_name, year = match.groups()
        month = MONTHS.get(month_name.lower())
        if month is None:
            return None
        return int(year), month, int(day)
    return None


# ----------------------------------------------------------------------- reading


def read_rows(export: str) -> list[RawRow]:
    """Read the export, or stop with the line number of what cannot be read."""
    reader = csv.reader(io.StringIO(export, newline=""))
    header = next(reader, None)
    if header != list(HEADER):
        raise CleaningError(f"the header is {header}, not {list(HEADER)}")

    rows: list[RawRow] = []
    for values in reader:
        if not values:
            continue
        line = reader.line_num
        if len(values) != len(HEADER):
            raise CleaningError(f"line {line} has {len(values)} fields, not {len(HEADER)}")
        order_id, tenant, _phone, item, qty, total_bdt, *_ = (value.strip() for value in values)
        for name, value in (("order_id", order_id), ("tenant", tenant), ("item", item)):
            if not value:
                raise CleaningError(f"line {line}: {name} is empty")
        if not POSITIVE_WHOLE_NUMBER.fullmatch(qty):
            raise CleaningError(f"line {line}: qty is {qty!r}, not a positive whole number")
        if not WHOLE_NUMBER.fullmatch(total_bdt):
            raise CleaningError(f"line {line}: total_bdt is {total_bdt!r}, not a whole number")
        rows.append(RawRow(line=line, values=tuple(values)))
    return rows


def drop_exact_duplicates(
    rows: Sequence[RawRow],
) -> tuple[list[RawRow], list[tuple[RawRow, RawRow]]]:
    """Remove later rows that repeat an earlier row in every column.

    Two rows with the same brand and order ID that differ in any column stop the run:
    nobody can tell which one is right.
    """
    first_by_content: dict[tuple[str, ...], RawRow] = {}
    first_by_key: dict[tuple[str, str], RawRow] = {}
    kept: list[RawRow] = []
    dropped: list[tuple[RawRow, RawRow]] = []
    for row in rows:
        content = tuple(value.strip() for value in row.values)
        tenant, order_id = content[1], content[0]
        first = first_by_content.get(content)
        if first is not None:
            dropped.append((row, first))
            continue
        other = first_by_key.get((tenant, order_id))
        if other is not None:
            raise CleaningError(
                f"lines {other.line} and {row.line} are both {tenant} {order_id} but differ; "
                "a person must decide which is right"
            )
        first_by_content[content] = row
        first_by_key[(tenant, order_id)] = row
        kept.append(row)
    return kept, dropped


# ----------------------------------------------------------------------- cleaning


def clean_row(row: RawRow, tenants: Sequence[str]) -> tuple[Order, list[Finding]]:
    """Clean one row. What no rule can establish is left empty and recorded."""
    raw = dict(zip(HEADER, row.values, strict=True))
    values = {name: value.strip() for name, value in raw.items()}
    order_id, tenant = values["order_id"], values["tenant"]
    findings: list[Finding] = []

    def record(rule: str, name: str, before: str, after: str) -> None:
        findings.append(
            Finding(row.line, tenant, order_id, name, before, after, rule, RULES[rule][0])
        )

    for name, value in raw.items():
        if values[name] != value:
            record("whitespace", name, value, values[name])

    phone = values["phone"]
    try:
        normalised = normalise_phone(phone)
        if normalised != phone:
            record("phone_format", "phone", phone, normalised)
        phone = normalised
    except CannotClean as error:
        record(error.rule, "phone", phone, "")
        phone = ""

    order_date = values["order_date"]
    if not order_date:
        record("blank_date", "order_date", "", "")
    else:
        try:
            normalised = normalise_date(order_date)
            if normalised != order_date:
                record("date_format", "order_date", order_date, normalised)
            order_date = normalised
        except CannotClean as error:
            record(error.rule, "order_date", order_date, "")
            order_date = ""

    status = values["status"]
    if not status:
        record("blank_status", "status", "", "")
    elif status not in STATUSES:
        record("unknown_status", "status", status, "")
        status = ""

    payment = values["payment"]
    if payment not in PAYMENT_METHODS:
        record("unknown_payment", "payment", payment, payment)

    if tenant not in tenants:
        record("unknown_tenant", "tenant", tenant, tenant)

    order = Order(
        line=row.line,
        order_id=order_id,
        tenant=tenant,
        phone=phone,
        item=values["item"],
        qty=int(values["qty"]),
        total_bdt=int(values["total_bdt"]),
        order_date=order_date,
        status=status,
        payment=payment,
    )
    return order, findings


def check_totals(orders: list[Order]) -> tuple[list[Finding], int]:
    """Correct a negative total that the item's price explains. Flag any total no rule explains.

    The price of an item is what its other rows say: each row is checked against the
    one price that every other row of the same item agrees on. A row that differs is
    flagged for a person and left as it is, unless it is exactly the negative of the
    expected total, which is corrected and flagged. Where the other rows disagree,
    because the item sold at several prices, the row is not checked.

    Returns the findings and the number of rows that were not checked.
    """
    prices: dict[tuple[str, str], Counter[int]] = {}
    for order in orders:
        price = _unit_price(order)
        if price is not None:
            prices.setdefault((order.tenant, order.item), Counter())[price] += 1

    findings: list[Finding] = []
    skipped = 0
    for order in orders:
        own = _unit_price(order)
        seen = prices.get((order.tenant, order.item), Counter())
        others = [price for price, rows in seen.items() if rows > (price == own)]
        before = order.total_bdt
        if len(others) == 1:
            expected = others[0] * order.qty
            if before == expected:
                continue
            if before == -expected:
                findings.append(_total_finding(order, "negative_total", before, expected))
                order.total_bdt = expected
            else:
                findings.append(_total_finding(order, "total_mismatch", before, before))
        elif before <= 0:
            # An order that costs nothing or less is never right, price or no price.
            findings.append(_total_finding(order, "total_mismatch", before, before))
        else:
            skipped += 1
    return findings, skipped


def _unit_price(order: Order) -> int | None:
    if order.total_bdt > 0 and order.total_bdt % order.qty == 0:
        return order.total_bdt // order.qty
    return None


def _total_finding(order: Order, rule: str, before: int, after: int) -> Finding:
    return Finding(
        order.line,
        order.tenant,
        order.order_id,
        "total_bdt",
        str(before),
        str(after),
        rule,
        RULES[rule][0],
    )


# ------------------------------------------------------------------------ whole file


def clean(export: bytes, tenants: Sequence[str]) -> Result:
    """Clean the whole export. Raises CleaningError, and writes nothing, on an untrusted file."""
    rows = read_rows(export.decode("utf-8"))
    kept, dropped = drop_exact_duplicates(rows)

    orders: list[Order] = []
    findings: list[Finding] = []
    for row in kept:
        order, row_findings = clean_row(row, tenants)
        orders.append(order)
        findings.extend(row_findings)
    for duplicate, first in dropped:
        tenant, order_id = duplicate.values[1].strip(), duplicate.values[0].strip()
        findings.append(
            Finding(
                duplicate.line,
                tenant,
                order_id,
                "row",
                f"identical to line {first.line}",
                "removed",
                "duplicate_row",
                FIXED,
            )
        )
    total_findings, price_check_skipped = check_totals(orders)
    findings.extend(total_findings)

    # The log reads top to bottom like the file. Within a line, findings keep the
    # order in which the rules ran.
    findings.sort(key=lambda finding: (finding.line, _column(finding.field)))
    findings_by_line: dict[int, list[Finding]] = {}
    for finding in findings:
        findings_by_line.setdefault(finding.line, []).append(finding)
    for order in orders:
        rules = {finding.rule for finding in findings_by_line.get(order.line, [])}
        order.flags = sorted({FLAG_FOR_RULE[rule] for rule in rules & FLAG_FOR_RULE.keys()})

    counts = dict.fromkeys(RULES, 0)
    for finding in findings:
        counts[finding.rule] += 1
    return Result(
        source_sha256=hashlib.sha256(export).hexdigest(),
        rows_in=len(rows),
        orders=tuple(orders),
        findings=tuple(findings),
        counts=counts,
        evidence=gather_evidence(rows),
        price_check_skipped=price_check_skipped,
    )


def _column(name: str) -> int:
    return HEADER.index(name) if name in HEADER else len(HEADER)


def gather_evidence(rows: Sequence[RawRow]) -> dict[str, Any]:
    """Count what the file shows about each format, so the report can quote it."""
    phone_formats: Counter[str] = Counter()
    date_formats: Counter[str] = Counter()
    spellings: set[str] = set()
    numbers: set[str] = set()
    slashed_dates = 0
    slashed_day_above_12 = 0
    slashed_month_above_12 = 0
    for row in rows:
        phone, order_date = row.values[2].strip(), row.values[6].strip()
        spellings.add(phone)
        phone_formats[_phone_format(phone)] += 1
        with suppress(CannotClean):
            numbers.add(normalise_phone(phone))
        date_formats[_date_format(order_date)] += 1
        if match := SLASHED_DATE.fullmatch(order_date):
            slashed_dates += 1
            slashed_day_above_12 += int(match[1]) > 12
            slashed_month_above_12 += int(match[2]) > 12
    return {
        "phone_spellings": len(spellings),
        "phone_numbers": len(numbers),
        "phone_formats": _by_count(phone_formats),
        "date_formats": _by_count(date_formats),
        "slashed_dates": slashed_dates,
        "slashed_day_above_12": slashed_day_above_12,
        "slashed_month_above_12": slashed_month_above_12,
    }


def _by_count(counter: Counter[str]) -> dict[str, int]:
    return dict(sorted(counter.items(), key=lambda item: (-item[1], item[0])))


def _phone_format(raw: str) -> str:
    if raw.startswith("+880"):
        return "+880…"
    if re.fullmatch(r"880\d+", raw):
        return "880…"
    if raw.startswith("0") and "-" in raw:
        return "0…-…"
    if raw.startswith("0"):
        return "0…"
    return "other"


def _date_format(raw: str) -> str:
    if ISO_DATE.fullmatch(raw):
        return "YYYY-MM-DD"
    if SLASHED_DATE.fullmatch(raw):
        return "DD/MM/YYYY"
    if DAY_MONTH_YEAR_DATE.fullmatch(raw):
        return "D Mon YYYY"
    return "other"
