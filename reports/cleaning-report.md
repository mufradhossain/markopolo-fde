# Cleaning report: `orders.csv`

Source: `data/orders.csv`, 185 rows, SHA-256 `c837693c7eb55627c6b276bdef9ec067dae492e3d49731292a332a7b933b672d`. The file is read and never modified. Every number on this page is computed by `python -m cleaning.run`; none is typed in.

## Summary

| Step | Rows |
|---|---|
| Rows in the export | 185 |
| Exact duplicates removed | 1 |
| Orders the service holds | 184 |
| of which quarantined, for lookup only | 1 |
| of which usable, each with its flags | 183 |

By brand: Aurora 62, ByteKart 61, GreenLeaf 61.

| Bucket | Findings | Rows | What happens to the row |
|---|---|---|---|
| Fixed | 243 | 161 | The corrected value is used. |
| Rejected | 1 | 1 | Kept for lookup only. Nothing automatic happens to it. |
| Could not decide | 26 | 26 | Kept and flagged. Nothing automatic changes it. |

A row can be in more than one bucket, because one of its values can be fixed while another still needs a person. 23 rows are. The first is line 14, which is in Fixed and Could not decide.

## Fixed

| Rule | What it does | Rows | Evidence in this file | Example |
|---|---|---|---|---|
| `phone_format` | Phone numbers are written one way: +880, then ten digits. | 134 | 116 spellings for 43 numbers: `+880…` 51, `0…` 51, `0…-…` 48, `880…` 35 | line 3, Aurora ORD-1001: `01716252221` becomes `+8801716252221` |
| `date_format` | Dates are written one way: YYYY-MM-DD. Slashed dates are day first. | 107 | 77 rows were already ISO and 46 are written like `4 Dec 2026`. Of 62 slashed dates, 27 have a day above 12 and 0 a month above 12, so the day comes first. | line 2, Aurora ORD-1000: `4 Dec 2026` becomes `2026-12-04` |
| `duplicate_row` | A later row identical to an earlier one is removed; the first is kept. | 1 |  | line 182, Aurora ORD-1010: identical to line 12, removed |
| `negative_total` | A negative total that equals the item's price times quantity is made positive. The order is flagged, so money actions on it need a person. | 1 | that item has one price in every other row | line 7, Aurora ORD-1005: `-13600` becomes `13600` |

## Rejected

| Rule | What it does | Rows | Evidence in this file | Example |
|---|---|---|---|---|
| `date_impossible` | The date is not a real calendar day. The order is kept for lookup only. | 1 |  | line 72, ByteKart ORD-1010: `31/11/2026` is not used |

## Could not decide

| Rule | What it does | Rows | Evidence in this file | Example |
|---|---|---|---|---|
| `blank_status` | The status is empty. The order is kept and flagged; nothing automatic changes it. | 26 | by brand: Aurora 9, ByteKart 9, GreenLeaf 8 | line 12, Aurora ORD-1010: status is empty |

## Checks that found nothing

- `whitespace` (0 rows): Spaces at the edges of a field are removed.
- `date_unknown_format` (0 rows): The date is in a format this service does not read. The order is kept for lookup only.
- `unknown_status` (0 rows): The status is not a word the export uses. It is treated as unknown.
- `blank_date` (0 rows): The order date is empty. The order is kept and flagged.
- `unknown_payment` (0 rows): The payment method is not a word the export uses. A refund on it needs a person.
- `unknown_tenant` (0 rows): The brand has no policy file, so the service cannot answer for it.
- `phone_unknown` (0 rows): The phone number is not a Bangladeshi number in a known spelling. The order is found by order ID only.
- `total_mismatch` (0 rows): The total differs from the price every other row gives for that item, and no rule says which is wrong. Money actions on it need a person.
- Every total equals the quantity times the price the order's other rows give for that item, except the rows listed above (184 of 184 rows checked).
- Every brand in the export has a policy file, so the service can answer for each of them.

## What stops the run

Nothing is written and the command exits with an error when:

- the header is not the nine columns the service reads; a row has the wrong number of fields; an order has no ID, brand or item; or the quantity or total is not a whole number. The message gives the line.
- two rows claim the same brand and order ID but differ. Nobody can tell which is right.

## What this file forces on the design

1. An order is keyed by brand and order ID, never by order ID alone. 61 of 63 order IDs are used by more than one brand and 60 by every brand. For example, `ORD-1000` is Cotton kurti at Aurora, Power bank at ByteKart and Chinigura rice 5kg at GreenLeaf.
2. A sender is matched by normalised phone number, never by the text as typed: the export writes 116 spellings for 43 numbers.
3. "That customer's orders" means that customer's orders at one brand. Of 43 customers, 19 at 3, 16 at 2 and 8 at 1 brands.
4. "Cancel my order" without an order ID needs a follow-up question: one customer has 5 orders at one brand.
5. Rules that count days from delivery cannot be evaluated. 54 orders are marked delivered, but the export has only an order date. Those decisions go to a person.
6. A delivery estimate cannot become a date, because the export has no address.
7. A refund before payment is meaningless. 43 cash-on-delivery orders are not marked delivered (7 of them have no status at all), so for them nothing has been paid. The right action there is a cancellation.
8. A refund needs somewhere to go. 17 delivered cash-on-delivery orders have no original payment method, so those go to a person.
9. An unknown status answers "not automatically". 26 orders have no status, so no rule that depends on the status may act on them.

## Gaps to raise with the client

- A delivery date for each order. 54 are marked delivered and none has one.
- A delivery address or district, without which no delivery date can be promised.
- The original payment method for the 17 delivered cash-on-delivery orders (Aurora 3, ByteKart 5, GreenLeaf 9), or a rule for refunding them.
- The status of 26 orders that have none.
- Why the export held a negative total, and whether the corrected amount is right.
- The correct order date for ByteKart ORD-1010.

## Files

- `reports/cleaning/orders_clean.csv`: 184 rows, one per order, in the export's column order plus `source_line` and `flags`. An empty value means not established.
- `reports/cleaning/cleaning_log.csv`: 270 rows, one per finding: line, brand, order, field, before, after, rule, bucket.
