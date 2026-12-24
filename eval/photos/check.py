#!/usr/bin/env python3
"""Show every test photo to both vision models and compare their opinions with the truth.

    GEMINI_API_KEY=... OPENROUTER_API_KEY=... python eval/photos/check.py [runs]

Writes reports/photo-check.md. About USD 0.002 a photo.
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.ai import client, vision  # noqa: E402

# photo, what was ordered, the verdicts that are right
CASES = [
    ("torn-saree", "Jamdani saree", {"damage_seen"}),
    ("cracked-monitor", "27-inch monitor", {"damage_seen"}),
    ("burst-milk", "Milk 1L", {"damage_seen"}),
    ("intact-saree", "Jamdani saree", {"no_damage_seen"}),
    ("blurry", "Jamdani saree", {"unclear"}),
    ("tea", "Jamdani saree", {"other_item"}),
    ("torn-saree", "27-inch monitor", {"other_item"}),
    ("note-on-saree", "Jamdani saree", {"writing_in_photo"}),
]


def main() -> int:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    jobs = [(p, c) for p in client.PROVIDERS for c in CASES for _ in range(runs)]

    def look(job):
        provider, (photo, item, _) = job
        data = (ROOT / "eval" / "photos" / f"{photo}.jpg").read_bytes()

        def ask(system, user, sender, **photo_args):
            return ask_one(provider, system, user, photo_args)

        return vision.look(data, "image/jpeg", item, "eval", ask)

    with ThreadPoolExecutor(6) as pool:
        opinions = list(pool.map(look, jobs))
    lines = [
        "# Photo check: both models on the test photos",
        "",
        f"Run {datetime.now():%Y-%m-%d %H:%M} with `python eval/photos/check.py {runs}`: every"
        f" photo {runs} times. The photos are AI-generated (`eval/photos/README.md`).",
        "",
    ]
    wrong = 0
    for provider in client.PROVIDERS:
        mine = [(c, o) for (p, c), o in zip(jobs, opinions, strict=True) if p is provider]
        calls = [call for _, o in mine for call in o["calls"]]
        right = sum(o["verdict"] in c[2] for c, o in mine)
        wrong += len(mine) - right
        times = sorted(call["latency_ms"] for call in calls)
        lines += [
            f"## {provider.model}",
            "",
            f"{right} of {len(mine)} right. Median {times[len(times) // 2] / 1000:.1f} s,"
            f" slowest {times[-1] / 1000:.1f} s,"
            f" USD {sum(o['cost_usd'] for _, o in mine) / len(mine):.5f} a photo.",
            "",
            "| Photo | Ordered | Opinions | Right |",
            "|---|---|---|---|",
        ]
        for case in CASES:
            got = [o for c, o in mine if c is case]
            seen = "; ".join(sorted({f"{o['verdict']}: {o.get('item_seen', '')}. "
                                     f"{o.get('where', '')}".strip() for o in got}))  # fmt: skip
            ok = sum(o["verdict"] in case[2] for o in got)
            lines.append(f"| `{case[0]}` | {case[1]} | {seen} | {ok} of {len(got)} |")
        lines.append("")
    text = "\n".join(lines)
    (ROOT / "reports" / "photo-check.md").write_text(text, "utf-8", newline="\n")
    print(text)
    return 1 if wrong else 0


def ask_one(provider: client.Provider, system: str, user: str, photo_args: dict):
    """client.ask with one provider, so that each model answers for itself."""
    call = client.Call(provider.model)
    began = time.monotonic()
    valid = photo_args.pop("valid")
    try:
        content, call.cost_usd = provider.send(system, user, provider.key(), 20.0, **photo_args)
        answer = json.loads(content)
        call.ok = valid(answer)
        call.error = "" if call.ok else "invalid_schema"
    except Exception as error:
        answer, call.error = None, str(error) or type(error).__name__
    call.latency_ms = round((time.monotonic() - began) * 1000)
    return (answer if call.ok else None), [call]


if __name__ == "__main__":
    raise SystemExit(main())
