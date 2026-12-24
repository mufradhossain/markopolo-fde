#!/usr/bin/env python3
"""Build offline pages that show each model's replies before and after a prompt change.

    python eval/text/tone_review.py

Reads saved reports only, with no API calls. For each prompt set and each model it writes one
page with two cards per case: the earlier prompt on the left and the later one on the right, so
a native speaker can judge the wording of both on the same customer message.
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

BEFORE = "before"
AFTER = "after"
MODEL_IDS = {"gemini": "gemini-4-helium", "muse": "meta/muse-ember-1.1"}
MODEL_LABELS = {"gemini": "Gemini Helium (primary)", "muse": "Muse Ember 1.1 (fallback)"}

# page name, earlier report, later report, model key, name of the prompt set
PAGES = (
    ("text-tone-dev-gemini", "text-gemini-v2", "text-gemini-v4", "gemini", "development set"),
    ("text-tone-dev-muse", "text-muse-v2", "text-muse-v4", "muse", "development set"),
    (
        "text-tone-holdout-gemini",
        "text-holdout-gemini",
        "text-holdout-v4-gemini",
        "gemini",
        "held-out set",
    ),
    ("text-tone-holdout-muse", "text-holdout-muse", "text-holdout-v4-muse", "muse", "held-out set"),
)


def build_page(
    name: str,
    earlier: str,
    later: str,
    model_key: str,
    set_name: str,
    reports: Path = REPORTS,
) -> Path:
    old = json.loads((reports / f"{earlier}.json").read_text(encoding="utf-8"))
    new = json.loads((reports / f"{later}.json").read_text(encoding="utf-8"))
    cases = new["cases"]
    old_rows = [row for row in old["results"] if row["model"] == model_key]
    new_rows = [row for row in new["results"] if row["model"] == model_key]
    if {case["case_id"] for case in cases} != {case["case_id"] for case in old["cases"]}:
        raise SystemExit(f"{earlier} and {later} cover different cases")
    if len(old_rows) != len(cases) or len(new_rows) != len(cases):
        raise SystemExit(f"{earlier} and {later} must both cover every case once")

    old_version = old["metadata"]["prompt_version"]
    new_version = new["metadata"]["prompt_version"]
    label = MODEL_LABELS[model_key]
    policies = {
        brand: (REPO / "data" / "policies" / f"{brand}.md").read_text(encoding="utf-8")
        for brand in shared.BRANDS
    }
    out = reports / f"{name}.html"
    shared.write_review_html(
        out,
        name,
        new["generated_at"],
        cases,
        policies,
        [relabel(row, BEFORE) for row in old_rows] + [relabel(row, AFTER) for row in new_rows],
        model_order=(BEFORE, AFTER),
        models={
            BEFORE: {"label": f"{label}, prompt {old_version}", "id": MODEL_IDS[model_key]},
            AFTER: {"label": f"{label}, prompt {new_version}", "id": MODEL_IDS[model_key]},
        },
        heading=(
            f"Wording before and after, {set_name}: prompt {old_version} and prompt {new_version}"
        ),
    )
    return out


def relabel(row: dict[str, Any], key: str) -> dict[str, Any]:
    return {**row, "model": key}


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    for page in PAGES:
        print(f"written: {build_page(*page).name}")


if __name__ == "__main__":
    main()
