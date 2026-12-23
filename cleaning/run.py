"""Write the cleaning report and the cleaned files from the client's order export.

    python -m cleaning.run

Reads `data/orders.csv` and the list of brands (one policy file per brand under
`data/policies/`), applies the rules in `app/order_cleaning.py`, and writes:

- `reports/cleaning-report.md`
- `reports/cleaning/orders_clean.csv`
- `reports/cleaning/cleaning_log.csv`

Nothing under `data/` is modified. If the export cannot be trusted, the command
exits with an error and writes nothing.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from app import order_cleaning as rules

from . import report

REPO = Path(__file__).resolve().parents[1]
ORDERS_CSV = REPO / "data" / "orders.csv"
POLICIES_DIR = REPO / "data" / "policies"
REPORTS = REPO / "reports"


def brands_with_policies(policies_dir: Path) -> tuple[str, ...]:
    """A brand the service can answer for is one that has a policy file."""
    return tuple(sorted(path.stem for path in policies_dir.glob("*.md")))


def write(
    orders_csv: Path = ORDERS_CSV,
    policies_dir: Path = POLICIES_DIR,
    reports_dir: Path = REPORTS,
) -> rules.Result:
    brands = brands_with_policies(policies_dir)
    if not brands:
        raise rules.CleaningError(f"no policy files under {policies_dir}")

    result = rules.clean(orders_csv.read_bytes(), brands)
    name = (
        orders_csv.relative_to(REPO).as_posix()
        if orders_csv.is_relative_to(REPO)
        else orders_csv.name
    )
    files = {
        reports_dir / "cleaning-report.md": report.render_report(result, name),
        reports_dir / "cleaning" / "orders_clean.csv": report.render_clean_csv(result),
        reports_dir / "cleaning" / "cleaning_log.csv": report.render_log_csv(result),
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return result


def main() -> int:
    try:
        result = write(ORDERS_CSV, POLICIES_DIR, REPORTS)
    except rules.CleaningError as error:
        print(f"Stopped, nothing written: {error}", file=sys.stderr)
        return 1

    buckets = Counter(finding.bucket for finding in result.findings)
    print(f"{result.rows_in} rows in, {len(result.orders)} orders held.")
    print(
        f"{buckets[rules.FIXED]} findings fixed, {buckets[rules.REJECTED]} rejected, "
        f"{buckets[rules.UNDECIDED]} could not be decided."
    )
    print("Wrote reports/cleaning-report.md and reports/cleaning/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
