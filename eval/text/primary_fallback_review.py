#!/usr/bin/env python3
"""Build one offline review page with the primary Gemini model beside the Muse fallback.

By default it reads reports/text-gemini-v4.json and reports/text-muse-v4.json (prompt v4,
no API calls) and writes reports/text-v4-primary-fallback-review.html: one case per
section with two cards. Pass --primary-json/--fallback-json/--out to build other pairs.
For one model before and after a prompt change, use tone_review.py.
"""

from __future__ import annotations

import argparse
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

DEFAULT_PRIMARY = REPORTS / "text-gemini-v4.json"
DEFAULT_FALLBACK = REPORTS / "text-muse-v4.json"
DEFAULT_OUT = REPORTS / "text-v4-primary-fallback-review.html"
FALLBACK_KEY = "muse"
MODEL_ORDER = ("gemini", "muse")
DEFAULT_PRIMARY_LABEL = "Gemini Helium (primary, prompt v4)"
DEFAULT_FALLBACK_LABEL = "Muse Ember 1.1 (fallback, prompt v4)"
MODEL_IDS = {"gemini": "gemini-4-helium", "muse": "meta/muse-ember-1.1"}


def build_review(
    primary_json: Path = DEFAULT_PRIMARY,
    fallback_json: Path = DEFAULT_FALLBACK,
    out_html: Path = DEFAULT_OUT,
    primary_label: str = DEFAULT_PRIMARY_LABEL,
    fallback_label: str = DEFAULT_FALLBACK_LABEL,
) -> Path:
    primary = json.loads(primary_json.read_text(encoding="utf-8"))
    fallback = json.loads(fallback_json.read_text(encoding="utf-8"))
    cases = primary["cases"]
    fallback_cases = {case["case_id"] for case in fallback["cases"]}
    primary_results = [row for row in primary["results"] if row["model"] == "gemini"]
    fallback_results = [row for row in fallback["results"] if row["model"] == FALLBACK_KEY]
    if {case["case_id"] for case in cases} != fallback_cases:
        raise SystemExit("case sets differ between the primary and fallback reports")
    if len(primary_results) != len(cases) or len(fallback_results) != len(cases):
        raise SystemExit("primary and fallback reports must both cover every case")
    models: dict[str, dict[str, Any]] = {
        "gemini": {"label": primary_label, "id": MODEL_IDS["gemini"]},
        "muse": {"label": fallback_label, "id": MODEL_IDS["muse"]},
    }
    policies = {
        brand: (REPO / "data" / "policies" / f"{brand}.md").read_text(encoding="utf-8")
        for brand in shared.BRANDS
    }
    shared.write_review_html(
        out_html,
        out_html.stem.removesuffix("-review"),
        primary["generated_at"],
        cases,
        policies,
        list(primary_results) + list(fallback_results),
        model_order=MODEL_ORDER,
        models=models,
    )
    return out_html


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary-json", type=Path, default=DEFAULT_PRIMARY)
    parser.add_argument("--fallback-json", type=Path, default=DEFAULT_FALLBACK)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--primary-label", default=DEFAULT_PRIMARY_LABEL)
    parser.add_argument("--fallback-label", default=DEFAULT_FALLBACK_LABEL)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    out = build_review(
        args.primary_json,
        args.fallback_json,
        args.out,
        args.primary_label,
        args.fallback_label,
    )
    print(f"written: {out.name}")


if __name__ == "__main__":
    main()
