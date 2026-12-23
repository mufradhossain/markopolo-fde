#!/usr/bin/env python3
"""Recompute scoring for saved report rows without making any API calls.

Use this after correcting a must_not_contain pattern or another scoring rule:
it reads reports/<out>.jsonl, re-applies score_row to every row, rewrites
reports/<out>.json, and regenerates the Markdown report and offline HTML page.

    python eval/text/rescore.py text-gemini-v2 text-muse-v2
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gemini_check  # noqa: E402
import run as shared  # noqa: E402


def rescore_report(out_name: str) -> None:
    jsonl_path = shared.REPORTS / f"{out_name}.jsonl"
    json_path = shared.REPORTS / f"{out_name}.json"
    md_path = shared.REPORTS / f"{out_name}.md"
    html_path = shared.review_html_path(out_name)
    if not jsonl_path.exists() or not json_path.exists():
        raise FileNotFoundError(f"missing saved report files for {out_name}")

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    metadata = payload["metadata"]
    cases_file = metadata.get("cases_file")
    cases_path = shared.HERE / cases_file if cases_file else shared.CASES_PATH
    scenarios, policies = shared.load_and_validate_cases(cases_path)
    languages = tuple(metadata.get("selected_languages", shared.LANGUAGES))
    cases = shared.build_cases(scenarios, languages)
    by_id = {case["case_id"]: case for case in cases}

    rows = [
        json.loads(line)
        for line in jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    order = {
        (row["model"], row["case_id"]): index
        for index, row in enumerate(payload.get("results", []))
    }
    rows.sort(key=lambda row: order.get((row["model"], row["case_id"]), len(order)))

    for row in rows:
        case = by_id.get(row["case_id"])
        if case is None:
            continue
        parsed = row.get("parsed")
        valid = bool(row.get("ok")) and isinstance(parsed, dict)
        allowed = shared.allowed_order_ids_for_case(case, policies[case["brand"]])
        row.update(shared.score_row(parsed if valid else None, valid, case, allowed))

    jsonl_path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    payload["results"] = rows
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    models = payload.get("models") or {}
    model_keys = list(models.keys())
    if "model_key" in metadata:
        gemini_check.write_markdown_report(
            md_path, metadata, [metadata["model_key"]], rows, list(languages)
        )
    else:
        shared.write_markdown_report(md_path, metadata, model_keys, rows, list(languages))
    shared.write_review_html(
        html_path,
        out_name,
        metadata["generated_at"],
        cases,
        policies,
        rows,
        model_order=tuple(model_keys),
        models=models,
    )
    print(
        f"rescored {len(rows)} rows: {jsonl_path.name}, {json_path.name}, "
        f"{md_path.name}, {html_path.name}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out_names", nargs="+", help="report base names under reports/")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    for out_name in args.out_names:
        rescore_report(out_name)


if __name__ == "__main__":
    main()
