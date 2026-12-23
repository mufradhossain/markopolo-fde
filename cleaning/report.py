"""Turn one cleaning result into the report, the clean file and the change log.

Every number in the report is computed from the result. None is typed in by hand, so
the report cannot drift from the file it describes. Run it with `python -m cleaning.run`.
"""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any

from app import order_cleaning as rules
from app.order_cleaning import FIXED, REJECTED, UNDECIDED, Finding, Order, Result

BRAND_NAMES = {"aurora": "Aurora", "bytekart": "ByteKart", "greenleaf": "GreenLeaf"}
BUCKET_TITLES = {FIXED: "Fixed", REJECTED: "Rejected", UNDECIDED: "Could not decide"}
WHAT_HAPPENS = {
    FIXED: "The corrected value is used.",
    REJECTED: "Kept for lookup only. Nothing automatic happens to it.",
    UNDECIDED: "Kept and flagged. Nothing automatic changes it.",
}
# Rules whose finding is "this value is not recognised", so the example reads well.
NOT_RECOGNISED = ("unknown_status", "unknown_payment", "unknown_tenant", "phone_unknown")
CLEAN_HEADER = (*rules.HEADER, "source_line", "flags")
LOG_HEADER = ("source_line", "tenant", "order_id", "field", "before", "after", "rule", "bucket")


def describe(result: Result) -> dict[str, Any]:
    """Facts about the clean orders that the design has to live with."""
    orders = result.orders
    brands_by_order_id: dict[str, set[str]] = defaultdict(set)
    orders_by_customer: dict[str, Counter[str]] = defaultdict(Counter)
    for order in orders:
        brands_by_order_id[order.order_id].add(order.tenant)
        if order.phone:
            orders_by_customer[order.phone][order.tenant] += 1
    customers = list(orders_by_customer.values())
    brand_count = len({order.tenant for order in orders})
    delivered_cod = [o for o in orders if o.payment == "COD" and o.status == "delivered"]
    brands_shopped = Counter(len(brands) for brands in orders_by_customer.values())
    return {
        "orders_per_brand": _count_by_brand(orders),
        "order_ids": len(brands_by_order_id),
        "order_ids_shared": sum(len(brands) > 1 for brands in brands_by_order_id.values()),
        "order_ids_in_every_brand": sum(
            len(brands) == brand_count for brands in brands_by_order_id.values()
        ),
        "customers": len(customers),
        # number of brands -> number of customers, most brands first
        "customers_by_number_of_brands": dict(sorted(brands_shopped.items(), reverse=True)),
        "max_orders_per_customer": max((sum(c.values()) for c in customers), default=0),
        "max_orders_at_one_brand": max((n for c in customers for n in c.values()), default=0),
        "delivered": sum(order.status == "delivered" for order in orders),
        "cod_not_delivered": sum(
            order.payment == "COD" and order.status != "delivered" for order in orders
        ),
        "cod_status_unknown": sum(order.payment == "COD" and not order.status for order in orders),
        "delivered_cod": _count_by_brand(delivered_cod),
        "status_unknown": sum(not order.status for order in orders),
    }


# ----------------------------------------------------------------------- report


def render_report(result: Result, source_name: str = "data/orders.csv") -> str:
    facts = describe(result)
    quarantined = [order for order in result.orders if "quarantined" in order.flags]
    found = {rule: [f for f in result.findings if f.rule == rule] for rule in rules.RULES}
    lines: list[str] = []
    add = lines.append

    add("# Cleaning report: `orders.csv`")
    add("")
    add(
        f"Source: `{source_name}`, {result.rows_in} rows, SHA-256 `{result.source_sha256}`. "
        "The file is read and never modified. Every number on this page is computed by "
        "`python -m cleaning.run`; none is typed in."
    )
    add("")
    add("## Summary")
    add("")
    add("| Step | Rows |")
    add("|---|---|")
    add(f"| Rows in the export | {result.rows_in} |")
    add(f"| Exact duplicates removed | {result.counts['duplicate_row']} |")
    add(f"| Orders the service holds | {len(result.orders)} |")
    add(f"| of which quarantined, for lookup only | {len(quarantined)} |")
    add(f"| of which usable, each with its flags | {len(result.orders) - len(quarantined)} |")
    add("")
    add(f"By brand: {_brands(facts['orders_per_brand'])}.")
    add("")
    add("| Bucket | Findings | Rows | What happens to the row |")
    add("|---|---|---|---|")
    for bucket in rules.BUCKETS:
        in_bucket = [f for f in result.findings if f.bucket == bucket]
        rows = len({finding.line for finding in in_bucket})
        add(f"| {BUCKET_TITLES[bucket]} | {len(in_bucket)} | {rows} | {WHAT_HAPPENS[bucket]} |")
    mixed = _lines_in_several_buckets(result.findings)
    if mixed:
        first_line, first_buckets = mixed[0]
        names = " and ".join(BUCKET_TITLES[bucket] for bucket in first_buckets)
        add("")
        add(
            "A row can be in more than one bucket, because one of its values can be fixed "
            f"while another still needs a person. {len(mixed)} rows are. The first is line "
            f"{first_line}, which is in {names}."
        )

    for bucket in rules.BUCKETS:
        add("")
        add(f"## {BUCKET_TITLES[bucket]}")
        add("")
        with_findings = [
            rule for rule in rules.RULES if rules.RULES[rule][0] == bucket and found[rule]
        ]
        if not with_findings:
            add("Nothing in this export.")
            continue
        add(
            _table(
                ["Rule", "What it does", "Rows", "Evidence in this file", "Example"],
                [
                    [
                        f"`{rule}`",
                        rules.RULES[rule][1],
                        str(len({finding.line for finding in found[rule]})),
                        _evidence(result, found[rule], rule),
                        _example(found[rule][0]),
                    ]
                    for rule in with_findings
                ],
            )
        )

    add("")
    add("## Checks that found nothing")
    add("")
    for rule in rules.RULES:
        if not found[rule]:
            add(f"- `{rule}` (0 rows): {rules.RULES[rule][1]}")
    add(_price_check(result))
    if not found["unknown_tenant"]:
        add(
            "- Every brand in the export has a policy file, so the service can answer for "
            "each of them."
        )
    add("")
    add("## What stops the run")
    add("")
    add("Nothing is written and the command exits with an error when:")
    add("")
    add(
        "- the header is not the nine columns the service reads; a row has the wrong number of "
        "fields; an order has no ID, brand or item; or the quantity or total is not a whole "
        "number. The message gives the line."
    )
    add("- two rows claim the same brand and order ID but differ. Nobody can tell which is right.")
    add("")
    add(_design_forces(result, facts))
    add("")
    add(_client_gaps(facts, quarantined, found))
    add("")
    add("## Files")
    add("")
    add(
        f"- `reports/cleaning/orders_clean.csv`: {len(result.orders)} rows, one per order, in the "
        "export's column order plus `source_line` and `flags`. An empty value means not "
        "established."
    )
    add(
        f"- `reports/cleaning/cleaning_log.csv`: {len(result.findings)} rows, one per finding: "
        "line, brand, order, field, before, after, rule, bucket."
    )
    add("")
    return "\n".join(lines)


def render_clean_csv(result: Result) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CLEAN_HEADER)
    for order in result.orders:
        writer.writerow(
            [*(getattr(order, name) for name in rules.HEADER), order.line, ";".join(order.flags)]
        )
    return buffer.getvalue()


def render_log_csv(result: Result) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(LOG_HEADER)
    for finding in result.findings:
        writer.writerow(
            [
                finding.line,
                finding.tenant,
                finding.order_id,
                finding.field,
                finding.before,
                finding.after,
                finding.rule,
                finding.bucket,
            ]
        )
    return buffer.getvalue()


# ---------------------------------------------------------------------- sections


def _price_check(result: Result) -> str:
    """One line on the total check. It is not a rule in RULES, because it has no findings here."""
    checked = len(result.orders) - result.price_check_skipped
    text = (
        "- Every total equals the quantity times the price the order's other rows give for that "
        f"item, except the rows listed above ({checked} of {len(result.orders)} rows checked)"
    )
    if result.price_check_skipped:
        text += (
            f". {result.price_check_skipped} rows were not checked, because their item sold at "
            "several prices"
        )
    return text + "."


def _design_forces(result: Result, facts: dict[str, Any]) -> str:
    evidence = result.evidence
    brands_by_id: dict[str, list[Order]] = defaultdict(list)
    for order in result.orders:
        brands_by_id[order.order_id].append(order)
    shared = [
        (order_id, group)
        for order_id, group in sorted(brands_by_id.items())
        if len({order.tenant for order in group}) > 1
    ]
    order_id, group = shared[0]
    everywhere = _join_and(f"{order.item} at {_brand(order.tenant)}" for order in group)
    shopped = _join_and(
        f"{count} at {brands}" for brands, count in facts["customers_by_number_of_brands"].items()
    )
    delivered_cod = sum(facts["delivered_cod"].values())
    return "\n".join(
        [
            "## What this file forces on the design",
            "",
            "1. An order is keyed by brand and order ID, never by order ID alone. "
            f"{facts['order_ids_shared']} of {facts['order_ids']} order IDs are used by more than "
            f"one brand and {facts['order_ids_in_every_brand']} by every brand. For example, "
            f"`{order_id}` is {everywhere}.",
            "2. A sender is matched by normalised phone number, never by the text as typed: "
            f"the export writes {evidence['phone_spellings']} spellings for "
            f"{evidence['phone_numbers']} numbers.",
            "3. \"That customer's orders\" means that customer's orders at one brand. Of "
            f"{facts['customers']} customers, {shopped} brands.",
            '4. "Cancel my order" without an order ID needs a follow-up question: one customer '
            f"has {facts['max_orders_at_one_brand']} orders at one brand.",
            "5. Rules that count days from delivery cannot be evaluated. "
            f"{facts['delivered']} orders are marked delivered, but the export has only an order "
            "date. Those decisions go to a person.",
            "6. A delivery estimate cannot become a date, because the export has no address.",
            "7. A refund before payment is meaningless. "
            f"{facts['cod_not_delivered']} cash-on-delivery orders are not marked delivered "
            f"({facts['cod_status_unknown']} of them have no status at all), so for them nothing "
            "has been paid. The right action there is a cancellation.",
            "8. A refund needs somewhere to go. "
            f"{delivered_cod} delivered cash-on-delivery orders have no original payment method, "
            "so those go to a person.",
            '9. An unknown status answers "not automatically". '
            f"{facts['status_unknown']} orders have no status, so no rule that depends on the "
            "status may act on them.",
        ]
    )


def _client_gaps(
    facts: dict[str, Any], quarantined: list[Order], found: dict[str, list[Finding]]
) -> str:
    delivered_cod = sum(facts["delivered_cod"].values())
    gaps = [
        "## Gaps to raise with the client",
        "",
        "- A delivery date for each order. "
        f"{facts['delivered']} are marked delivered and none has one.",
        "- A delivery address or district, without which no delivery date can be promised.",
        "- The original payment method for the "
        f"{delivered_cod} delivered cash-on-delivery orders ({_brands(facts['delivered_cod'])}), "
        "or a rule for refunding them.",
        f"- The status of {facts['status_unknown']} orders that have none.",
    ]
    if found["negative_total"]:
        gaps.append(
            "- Why the export held a negative total, and whether the corrected amount is right."
        )
    if quarantined:
        which = _join_and(f"{_brand(o.tenant)} {o.order_id}" for o in quarantined)
        gaps.append(f"- The correct order date for {which}.")
    return "\n".join(gaps)


def _evidence(result: Result, found: list[Finding], rule: str) -> str:
    evidence = result.evidence
    if rule == "phone_format":
        formats = ", ".join(
            f"`{label}` {count}" for label, count in evidence["phone_formats"].items()
        )
        spellings = evidence["phone_spellings"]
        return f"{spellings} spellings for {evidence['phone_numbers']} numbers: {formats}"
    if rule == "date_format":
        iso = evidence["date_formats"].get("YYYY-MM-DD", 0)
        named = evidence["date_formats"].get("D Mon YYYY", 0)
        return (
            f"{iso} rows were already ISO and {named} are written like `4 Dec 2026`. "
            f"Of {evidence['slashed_dates']} slashed dates, {evidence['slashed_day_above_12']} "
            f"have a day above 12 and {evidence['slashed_month_above_12']} a month above 12, "
            "so the day comes first."
        )
    if rule == "blank_status":
        return f"by brand: {_brands(_count_by_brand(found))}"
    if rule == "negative_total":
        return "that item has one price in every other row"
    return ""


def _example(finding: Finding) -> str:
    where = f"line {finding.line}, {_brand(finding.tenant)} {finding.order_id}"
    if finding.rule == "duplicate_row":
        return f"{where}: {finding.before}, {finding.after}"
    if finding.rule in ("blank_status", "blank_date"):
        return f"{where}: {finding.field} is empty"
    if finding.bucket == REJECTED:
        return f"{where}: `{finding.before}` is not used"
    if finding.rule in NOT_RECOGNISED:
        return f"{where}: `{finding.before}` is not recognised"
    return f"{where}: `{finding.before}` becomes `{finding.after}`"


def _lines_in_several_buckets(findings: tuple[Finding, ...]) -> list[tuple[int, tuple[str, ...]]]:
    buckets_by_line: dict[int, set[str]] = defaultdict(set)
    for finding in findings:
        buckets_by_line[finding.line].add(finding.bucket)
    order = {bucket: index for index, bucket in enumerate(rules.BUCKETS)}
    mixed = [
        (line, tuple(sorted(buckets, key=order.__getitem__)))
        for line, buckets in buckets_by_line.items()
        if len(buckets) > 1
    ]
    return sorted(mixed)


# ----------------------------------------------------------------------- helpers


def _brand(tenant: str) -> str:
    return BRAND_NAMES.get(tenant, tenant)


def _count_by_brand(orders: Iterable[Order | Finding]) -> dict[str, int]:
    return dict(sorted(Counter(order.tenant for order in orders).items()))


def _brands(counts: dict[str, int]) -> str:
    return ", ".join(f"{_brand(brand)} {count}" for brand, count in counts.items())


def _join_and(parts: Iterable[str]) -> str:
    parts = list(parts)
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)
