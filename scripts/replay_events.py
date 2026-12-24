#!/usr/bin/env python3
"""Send data/events.jsonl through POST /webhook, in the order the channel received it.

    python scripts/replay_events.py [--url http://127.0.0.1:8765] [--file data/events.jsonl]

Every line is sent by its own worker, staggered by `--stagger` seconds, so line 5 (seq 2)
reaches the service just before line 6 (seq 1). That is the out-of-order pair the grace
period exists for. `--sequential` sends one line at a time and waits for each answer
instead; then seq 2 is decided on its own after the grace period and seq 1 is stale.
Both are safe; the default shows the table in the brief.

Uses only the standard library, so it runs with any Python 3.10 or newer.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def post(url: str, payload: dict, timeout: float) -> tuple[int, dict | str]:
    request = urllib.request.Request(
        url.rstrip("/") + "/webhook",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        with contextlib.suppress(ValueError):
            body = json.loads(body)
        return error.code, body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765", help="base URL of the service")
    parser.add_argument(
        "--file",
        default=str(Path(__file__).resolve().parents[1] / "data" / "events.jsonl"),
        help="messages, one JSON object per line",
    )
    parser.add_argument("--stagger", type=float, default=0.05, help="seconds between lines")
    parser.add_argument("--timeout", type=float, default=40.0, help="seconds per request")
    parser.add_argument("--sequential", action="store_true", help="wait for each reply")
    args = parser.parse_args()

    with contextlib.suppress(AttributeError, ValueError):
        sys.stdout.reconfigure(encoding="utf-8")

    lines = [
        json.loads(line)
        for line in Path(args.file).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    if args.sequential:
        results = []
        for i, payload in enumerate(lines):
            status, body = post(args.url, payload, args.timeout)
            results.append((i + 1, payload, status, body))
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(lines) or 1) as pool:
            futures = []
            for i, payload in enumerate(lines):
                if i and args.stagger > 0:
                    time.sleep(args.stagger)
                futures.append(pool.submit(post, args.url, payload, args.timeout))
            results = [
                (i + 1, payload, *future.result())
                for i, (payload, future) in enumerate(zip(lines, futures, strict=True))
            ]

    failed = 0
    for number, payload, status, body in results:
        if status >= 400:
            failed += 1
            print(f"{number:2} {payload['event_id']} HTTP {status} {body}")
            continue
        actions = ", ".join(
            f"{action['type']} {action['order']} {action['state']}"
            for action in body.get("actions", [])
        )
        print(
            f"{number:2} {payload['event_id']} {payload['tenant']:8} HTTP {status} "
            f"{body['language']:8} duplicate={str(body['duplicate']).lower():5} "
            f"decision={body['decision_id']} actions=[{actions}]"
        )
        print(f"    {body['reply']}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
