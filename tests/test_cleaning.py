"""The cleaning rules: one test per rule, and the numbers of the real export, pinned.

Each rule is tested on a small export written for it, because the real export has no
row that triggers several of the rules. The real export is used for the numbers.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pytest

from app import order_cleaning as rules
from app.order_cleaning import FIXED, REJECTED, UNDECIDED, CannotClean, CleaningError

REPO = Path(__file__).resolve().parents[1]
# The report tool is run from the repository root. It is not installed as a package.
sys.path.insert(0, str(REPO))

from cleaning import report, run  # noqa: E402

BRANDS = ("aurora", "bytekart", "greenleaf")
EXPORT = (REPO / "data" / "orders.csv").read_bytes()
RESULT = rules.clean(EXPORT, BRANDS)
COMMITTED = {
    "cleaning-report.md": REPO / "reports" / "cleaning-report.md",
    "orders_clean.csv": REPO / "reports" / "cleaning" / "orders_clean.csv",
    "cleaning_log.csv": REPO / "reports" / "cleaning" / "cleaning_log.csv",
}


def export(*rows: str) -> bytes:
    """A small export: the real header, then one line per argument."""
    return ("\n".join([",".join(rules.HEADER), *rows]) + "\n").encode()


def line(
    order_id: str = "ORD-1",
    tenant: str = "aurora",
    phone: str = "+8801711000001",
    item: str = "Jamdani saree",
    qty: str = "1",
    total: str = "6800",
    order_date: str = "2026-12-01",
    status: str = "placed",
    payment: str = "card",
) -> str:
    return ",".join((order_id, tenant, phone, item, qty, total, order_date, status, payment))


def found(rule: str, result: rules.Result) -> list[rules.Finding]:
    return [finding for finding in result.findings if finding.rule == rule]


# ----------------------------------------------------------------- the real export


def test_the_real_export_and_what_happened_to_it_are_pinned():
    assert (
        RESULT.source_sha256 == "c837693c7eb55627c6b276bdef9ec067dae492e3d49731292a332a7b933b672d"
    )
    assert RESULT.rows_in == 185
    assert len(RESULT.orders) == 184
    assert RESULT.price_check_skipped == 0
    assert RESULT.counts == {
        "whitespace": 0,
        "phone_format": 134,
        "date_format": 107,
        "duplicate_row": 1,
        "negative_total": 1,
        "date_impossible": 1,
        "date_unknown_format": 0,
        "blank_status": 26,
        "unknown_status": 0,
        "blank_date": 0,
        "unknown_payment": 0,
        "unknown_tenant": 0,
        "phone_unknown": 0,
        "total_mismatch": 0,
    }
    buckets = Counter(finding.bucket for finding in RESULT.findings)
    assert buckets == {FIXED: 243, REJECTED: 1, UNDECIDED: 26}


def test_every_order_of_the_real_export_ends_in_a_known_state():
    # The key is brand and order ID, and it is unique.
    assert len({(order.tenant, order.order_id) for order in RESULT.orders}) == 184
    states = Counter(tuple(order.flags) for order in RESULT.orders)
    assert states == {
        (): 156,
        ("status_unknown",): 26,
        ("amount_corrected",): 1,
        ("quarantined",): 1,
    }
    # A flag is only ever one the service knows how to check.
    every_flag = {flag for order in RESULT.orders for flag in order.flags}
    assert every_flag <= set(rules.FLAG_FOR_RULE.values())


def test_the_one_duplicate_rejected_order_and_corrected_total_in_the_real_export():
    (duplicate,) = found("duplicate_row", RESULT)
    assert (duplicate.line, duplicate.tenant, duplicate.order_id) == (182, "aurora", "ORD-1010")
    assert (duplicate.before, duplicate.after) == ("identical to line 12", "removed")

    (quarantined,) = [order for order in RESULT.orders if "quarantined" in order.flags]
    assert (quarantined.line, quarantined.tenant, quarantined.order_id) == (
        72,
        "bytekart",
        "ORD-1010",
    )
    assert quarantined.order_date == ""  # 31/11/2026 is not used
    assert quarantined.status == "delivered"  # the rest is kept for lookup

    (corrected,) = [order for order in RESULT.orders if "amount_corrected" in order.flags]
    assert (corrected.line, corrected.tenant, corrected.order_id, corrected.total_bdt) == (
        7,
        "aurora",
        "ORD-1005",
        13600,
    )


def test_the_facts_the_file_forces_on_the_design_are_pinned():
    facts = report.describe(RESULT)
    assert facts["orders_per_brand"] == {"aurora": 62, "bytekart": 61, "greenleaf": 61}
    assert facts["order_ids"] == 63
    assert facts["order_ids_shared"] == 61
    assert facts["order_ids_in_every_brand"] == 60
    assert facts["customers"] == 43
    assert facts["customers_by_number_of_brands"] == {3: 19, 2: 16, 1: 8}
    assert facts["max_orders_per_customer"] == 12
    assert facts["max_orders_at_one_brand"] == 5
    assert facts["delivered"] == 54
    assert facts["cod_not_delivered"] == 43
    assert facts["cod_status_unknown"] == 7
    assert facts["delivered_cod"] == {"aurora": 3, "bytekart": 5, "greenleaf": 9}
    assert facts["status_unknown"] == 26


# ---------------------------------------------------------------------------- phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+8801716252221", "+8801716252221"),
        ("01716252221", "+8801716252221"),
        ("01739-673100", "+8801739673100"),
        ("8801788590039", "+8801788590039"),
        ("+880 1716-252221", "+8801716252221"),
    ],
)
def test_every_spelling_of_a_number_becomes_the_same_one(raw, expected):
    assert rules.normalise_phone(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "+441234567890", "008801716252221", "hello"])
def test_a_number_no_rule_can_read_is_never_guessed(raw):
    with pytest.raises(CannotClean) as caught:
        rules.normalise_phone(raw)
    assert caught.value.rule == "phone_unknown"


def test_an_unknown_phone_keeps_the_order_and_leaves_it_unmatched():
    result = rules.clean(export(line(phone="hello")), BRANDS)
    assert result.orders[0].phone == ""
    assert result.orders[0].flags == ["phone_unknown"]
    assert found("phone_unknown", result)[0].bucket == UNDECIDED


def test_the_four_spellings_in_the_real_export_all_resolve():
    evidence = RESULT.evidence
    assert evidence["phone_spellings"] == 116
    assert evidence["phone_numbers"] == 43
    assert evidence["phone_formats"] == {"+880…": 51, "0…": 51, "0…-…": 48, "880…": 35}
    # 51 rows were already written the right way; the other 134 were changed.
    assert RESULT.counts["phone_format"] == 185 - 51


# ---------------------------------------------------------------------------- date


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-20", "2026-12-20"),
        ("07/12/2026", "2026-12-07"),  # 7 December: the day comes first
        ("31/12/2026", "2026-12-31"),  # only possible day first
        ("7/12/2026", "2026-12-07"),
        ("4 Dec 2026", "2026-12-04"),
        ("20 Dec 2026", "2026-12-20"),
    ],
)
def test_every_date_format_becomes_iso_with_the_day_first(raw, expected):
    assert rules.normalise_date(raw) == expected


def test_the_export_itself_proves_that_slashed_dates_are_day_first():
    evidence = RESULT.evidence
    assert evidence["slashed_dates"] == 62
    assert evidence["slashed_day_above_12"] == 27  # so the first part is not a month
    assert evidence["slashed_month_above_12"] == 0  # and no row is written month first
    # 108 rows are not ISO. 107 were normalised; the last is the impossible date below.
    assert RESULT.counts["date_format"] == 107


@pytest.mark.parametrize(
    ("raw", "rule"),
    [
        ("31/11/2026", "date_impossible"),  # November has 30 days
        ("2026-02-30", "date_impossible"),
        ("00/00/0000", "date_impossible"),
        ("Dec 7, 2026", "date_unknown_format"),
        ("2026/12/07", "date_unknown_format"),
        ("7 Xyz 2026", "date_unknown_format"),
    ],
)
def test_a_date_that_cannot_be_trusted_is_rejected_never_guessed(raw, rule):
    with pytest.raises(CannotClean) as caught:
        rules.normalise_date(raw)
    assert caught.value.rule == rule
    assert rules.RULES[rule][0] == REJECTED


def test_an_order_with_an_untrustworthy_date_is_kept_for_lookup_only():
    result = rules.clean(export(line(order_date="31/11/2026", status="shipped")), BRANDS)
    order = result.orders[0]
    assert len(result.orders) == 1  # kept ...
    assert order.order_date == ""  # ... but the date is not used
    assert order.status == "shipped"
    assert order.flags == ["quarantined"]
    assert found("date_impossible", result)[0].bucket == REJECTED


def test_an_empty_order_date_is_kept_and_flagged():
    result = rules.clean(export(line(order_date="")), BRANDS)
    assert result.orders[0].order_date == ""
    assert result.orders[0].flags == ["date_unknown"]
    assert result.counts["blank_date"] == 1


# -------------------------------------------------------------------------- duplicate


def test_an_exact_duplicate_is_removed_and_the_first_row_kept():
    rows = [line(order_id="ORD-7"), line(order_id="ORD-8"), line(order_id="ORD-7")]
    result = rules.clean(export(*rows), BRANDS)
    assert [(order.order_id, order.line) for order in result.orders] == [("ORD-7", 2), ("ORD-8", 3)]
    (duplicate,) = found("duplicate_row", result)
    assert (duplicate.line, duplicate.before, duplicate.after) == (
        4,
        "identical to line 2",
        "removed",
    )
    assert duplicate.bucket == FIXED


def test_two_different_rows_for_one_order_stop_the_run():
    with pytest.raises(
        CleaningError, match="lines 2 and 3 are both aurora ORD-1.*a person must decide"
    ):
        rules.clean(export(line(total="6800"), line(total="13600")), BRANDS)


def test_the_same_order_id_at_two_brands_is_two_orders():
    result = rules.clean(export(line(), line(tenant="bytekart", item="Power bank")), BRANDS)
    assert [(order.tenant, order.order_id) for order in result.orders] == [
        ("aurora", "ORD-1"),
        ("bytekart", "ORD-1"),
    ]
    assert result.counts["duplicate_row"] == 0


# ------------------------------------------------------------------------------ total


def test_a_negative_total_the_price_explains_is_corrected_and_flagged():
    rows = [line(order_id=f"ORD-{n}", qty="2", total="13600") for n in range(3)]
    result = rules.clean(export(*rows, line(order_id="ORD-9", qty="2", total="-13600")), BRANDS)
    corrected = next(order for order in result.orders if order.order_id == "ORD-9")
    assert corrected.total_bdt == 13600
    assert corrected.flags == ["amount_corrected"]
    (finding,) = found("negative_total", result)
    assert (finding.before, finding.after, finding.bucket) == ("-13600", "13600", FIXED)


def test_a_total_that_differs_from_the_other_rows_is_left_alone_and_flagged():
    rows = [line(order_id=f"ORD-{n}", total="6800") for n in range(3)]
    result = rules.clean(export(*rows, line(order_id="ORD-9", total="680")), BRANDS)
    suspect = next(order for order in result.orders if order.order_id == "ORD-9")
    assert suspect.total_bdt == 680  # not changed: nobody knows which number is wrong
    assert suspect.flags == ["total_mismatch"]
    assert found("total_mismatch", result)[0].bucket == UNDECIDED
    assert [order.flags for order in result.orders if order.order_id != "ORD-9"] == [[], [], []]


def test_a_negative_total_no_price_explains_is_flagged_and_not_corrected():
    result = rules.clean(export(line(total="-6800")), BRANDS)
    assert result.orders[0].total_bdt == -6800
    assert result.orders[0].flags == ["total_mismatch"]


def test_an_item_sold_at_two_prices_is_not_an_error():
    rows = [line(order_id=f"ORD-{n}", total=str(6800 if n < 3 else 7000)) for n in range(6)]
    result = rules.clean(export(*rows), BRANDS)
    assert all(order.flags == [] for order in result.orders)
    assert result.price_check_skipped == 6


# -------------------------------------------------------------------------- status


def test_an_empty_status_is_kept_and_flagged_and_nothing_decides_it():
    result = rules.clean(export(line(status="")), BRANDS)
    assert result.orders[0].status == ""
    assert result.orders[0].flags == ["status_unknown"]
    (finding,) = found("blank_status", result)
    assert (finding.field, finding.bucket) == ("status", UNDECIDED)


def test_a_status_the_export_does_not_use_is_treated_as_unknown():
    result = rules.clean(export(line(status="Shipped")), BRANDS)
    assert result.orders[0].status == ""
    assert result.orders[0].flags == ["status_unknown"]
    assert result.counts["unknown_status"] == 1


def test_the_blank_statuses_of_the_real_export_by_brand():
    by_brand = Counter(finding.tenant for finding in found("blank_status", RESULT))
    assert by_brand == {"aurora": 9, "bytekart": 9, "greenleaf": 8}


# ------------------------------------------------------------------------ vocabulary


def test_words_the_export_does_not_use_are_flagged_and_never_mapped():
    rows = [
        line(status="Shipped"),
        line(order_id="ORD-2", payment="bkash"),
        line(order_id="ORD-3", tenant="zara"),
    ]
    first, second, third = rules.clean(export(*rows), BRANDS).orders
    assert (first.status, first.flags) == ("", ["status_unknown"])
    assert (second.payment, second.flags) == ("bkash", ["payment_unknown"])
    assert (third.tenant, third.flags) == ("zara", ["tenant_unknown"])


def test_spaces_at_the_edges_of_a_field_are_removed_and_recorded():
    result = rules.clean(export(line(phone=" 01711000001 ", status=" placed ")), BRANDS)
    order = result.orders[0]
    assert (order.phone, order.status, order.flags) == ("+8801711000001", "placed", [])
    trimmed = [
        (finding.field, finding.before, finding.after) for finding in found("whitespace", result)
    ]
    assert trimmed == [("phone", " 01711000001 ", "01711000001"), ("status", " placed ", "placed")]


# ------------------------------------------------------------------- unreadable file


@pytest.mark.parametrize(
    ("export_bytes", "message"),
    [
        (b"order_id,tenant\nORD-1,aurora\n", "the header is"),
        (export(line() + ",extra"), "line 2 has 10 fields, not 9"),
        (export(line(order_id=""), line()), "line 2: order_id is empty"),
        (export(line(qty="0")), "qty is '0'"),
        (export(line(qty="two")), "qty is 'two'"),
        (export(line(total="six thousand")), "total_bdt is 'six thousand'"),
    ],
)
def test_a_file_that_cannot_be_read_as_orders_stops_the_run(export_bytes, message):
    with pytest.raises(CleaningError, match=message):
        rules.clean(export_bytes, BRANDS)


# ---------------------------------------------------------------------- the report


def test_the_committed_report_and_files_are_what_the_command_produces(tmp_path):
    run.write(REPO / "data" / "orders.csv", REPO / "data" / "policies", tmp_path)
    produced = {
        "cleaning-report.md": tmp_path / "cleaning-report.md",
        "orders_clean.csv": tmp_path / "cleaning" / "orders_clean.csv",
        "cleaning_log.csv": tmp_path / "cleaning" / "cleaning_log.csv",
    }
    for name, path in produced.items():
        assert path.read_bytes() == COMMITTED[name].read_bytes(), name
    assert sorted(path.name for path in tmp_path.rglob("*") if path.is_file()) == sorted(COMMITTED)


def test_the_report_shows_each_rule_with_its_computed_count():
    text = report.render_report(RESULT, "data/orders.csv")
    # cells: rule, what it does, rows, evidence, example
    table_rows = {
        cells[0].strip("`"): cells
        for cells in (
            row.strip("| ").split(" | ") for row in text.splitlines() if row.startswith("| `")
        )
    }
    for rule, count in RESULT.counts.items():
        if count:
            rows = len({finding.line for finding in found(rule, RESULT)})
            assert table_rows[rule][2] == str(rows)
        else:
            assert f"- `{rule}` (0 rows):" in text
    assert "| Fixed | 243 | 161 |" in text
    assert "| Rejected | 1 | 1 |" in text
    assert "| Could not decide | 26 | 26 |" in text
    assert RESULT.source_sha256 in text


def test_an_export_that_cannot_be_trusted_writes_nothing(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "orders.csv"
    bad.write_text("order_id,tenant\nORD-1,aurora\n", encoding="utf-8")
    reports = tmp_path / "reports"
    monkeypatch.setattr(run, "ORDERS_CSV", bad)
    monkeypatch.setattr(run, "REPORTS", reports)

    assert run.main() == 1

    assert "Stopped, nothing written: the header is" in capsys.readouterr().err
    assert not reports.exists()
