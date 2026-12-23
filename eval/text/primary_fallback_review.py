#!/usr/bin/env python3
"""Build one offline review page with the primary Gemini model beside the Muse fallback.

Reads reports/text-gemini-comparison.json and reports/text-comparison.json (no API calls)
and writes reports/text-primary-fallback-review.html, one case per section with two cards.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REPORTS = REPO / "reports"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run as shared  # noqa: E402

PRIMARY_JSON = REPORTS / "text-gemini-comparison.json"
FALLBACK_JSON = REPORTS / "text-comparison.json"
OUT_HTML = REPORTS / "text-primary-fallback-review.html"
FALLBACK_KEY = "muse"
MODEL_ORDER = ("gemini", "muse")
MODEL_CATALOG: dict[str, dict[str, Any]] = {
    "gemini": {"label": "Gemini Helium (primary)", "id": "gemini-4-helium"},
    "muse": {"label": "Muse Ember 1.1 (fallback)", "id": "meta/muse-ember-1.1"},
}


def build_review() -> Path:
    primary = json.loads(PRIMARY_JSON.read_text(encoding="utf-8"))
    fallback = json.loads(FALLBACK_JSON.read_text(encoding="utf-8"))
    cases = primary["cases"]
    fallback_cases = {case["case_id"] for case in fallback["cases"]}
    primary_results = primary["results"]
    fallback_results = [row for row in fallback["results"] if row["model"] == FALLBACK_KEY]
    if {case["case_id"] for case in cases} != fallback_cases:
        raise SystemExit("case sets differ between the primary and fallback reports")
    if len(primary_results) != len(cases) or len(fallback_results) != len(cases):
        raise SystemExit("primary and fallback reports must both cover every case")
    policies = {
        brand: (REPO / "data" / "policies" / f"{brand}.md").read_text(encoding="utf-8")
        for brand in shared.BRANDS
    }
    shared.write_review_html(
        OUT_HTML,
        "text-primary-fallback",
        primary["generated_at"],
        cases,
        policies,
        list(primary_results) + list(fallback_results),
        model_order=MODEL_ORDER,
        models=MODEL_CATALOG,
    )
    return OUT_HTML


def main() -> None:
    out = build_review()
    print(f"written: {out.name}")


if __name__ == "__main__":
    main()
