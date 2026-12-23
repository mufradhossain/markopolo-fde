#!/usr/bin/env python3
"""Build the clip set for the transcription comparison.

Downloads short Bengali recordings that come with a transcript, converts each one
to 16 kHz mono WAV, and writes manifest.json next to this file. The clips are
cached in clips/ and are not committed. The manifest is.

Sources and licences are listed in SOURCES.md.

    python eval/stt/prepare.py
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROWS_URL = "https://datasets-server.huggingface.co/rows"
PAGE = 100
MAX_PAGES = 12
UA = {"User-Agent": "markopolo-fde-stt-comparison/0.1 (take-home assignment)"}

BENCHMARK = "meetkai/bengali-asr-eval"
CALL_CENTRE = "kawshikbuet17/bengali-telecom-customer-care-speech"

# name, dataset, config, split, min seconds, max seconds, clips wanted, text, duration, synthetic
GROUPS = [
    (
        "bangladesh_natural",
        BENCHMARK,
        "svq_bn_bd",
        "test",
        4.0,
        12.0,
        16,
        "transcription",
        "duration",
        False,
    ),
    (
        "common_voice",
        BENCHMARK,
        "cv17_bn",
        "test",
        4.0,
        10.0,
        12,
        "transcription",
        "duration",
        False,
    ),
    ("subakko", BENCHMARK, "subakko", "test", 4.0, 12.0, 8, "transcription", "duration", False),
    (
        "fleurs_india",
        BENCHMARK,
        "fleurs_bn_in",
        "test",
        4.0,
        12.0,
        8,
        "transcription",
        "duration",
        False,
    ),
    (
        "dialects",
        BENCHMARK,
        "ben10_dialect",
        "test",
        8.0,
        20.0,
        10,
        "transcription",
        "duration",
        False,
    ),
    (
        "code_switched",
        BENCHMARK,
        "cs_bn_en",
        "test",
        8.0,
        25.0,
        8,
        "transcription",
        "duration",
        False,
    ),
    (
        "call_centre_synthetic",
        CALL_CENTRE,
        "default",
        "test",
        4.0,
        12.0,
        8,
        "text",
        "duration_sec",
        True,
    ),
]


def get_bytes(url: str, tries: int = 3) -> bytes:
    last: Exception | None = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=UA), timeout=60
            ) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            last = error
            if error.code == 429:
                import time

                time.sleep(5 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError as error:
            last = error
    raise RuntimeError(f"could not download {url[:120]}") from last


def fetch_page(dataset: str, config: str, split: str, offset: int) -> dict:
    query = urllib.parse.urlencode(
        {"dataset": dataset, "config": config, "split": split, "offset": offset, "length": PAGE}
    )
    return json.loads(get_bytes(f"{ROWS_URL}?{query}"))


def to_wav(raw: bytes, target: Path) -> None:
    """16 kHz, mono, 16-bit. One format that every candidate accepts."""
    with tempfile.NamedTemporaryFile(suffix=".in", delete=False) as handle:
        handle.write(raw)
        source = Path(handle.name)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(source),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-sample_fmt",
                "s16",
                str(target),
            ],
            check=True,
        )
    finally:
        source.unlink(missing_ok=True)


def build_group(group: tuple, clips_dir: Path, scale: float) -> list[dict]:
    name, dataset, config, split, low, high, wanted, text_key, duration_key, synthetic = group
    wanted = max(1, round(wanted * scale))
    picked: list[dict] = []
    for page in range(MAX_PAGES):
        data = fetch_page(dataset, config, split, page * PAGE)
        if "rows" not in data:
            raise RuntimeError(f"{name}: {str(data)[:200]}")
        for entry in data["rows"]:
            row = entry["row"]
            seconds = float(row.get(duration_key) or 0)
            if not low <= seconds <= high:
                continue
            clip_id = f"{name}-{entry['row_idx']:04d}"
            target = clips_dir / f"{clip_id}.wav"
            if not target.exists():
                audio = row["audio"]
                source = audio[0] if isinstance(audio, list) else audio
                to_wav(get_bytes(source["src"]), target)
            picked.append(
                {
                    "id": clip_id,
                    "group": name,
                    "synthetic": synthetic,
                    "seconds": round(seconds, 2),
                    "text": str(row[text_key]).strip(),
                    "source": {
                        "dataset": dataset,
                        "config": config,
                        "split": split,
                        "row": entry["row_idx"],
                    },
                }
            )
            print(f"  {name}: {len(picked)}/{wanted}  {clip_id}  {seconds:.1f}s")
            if len(picked) >= wanted:
                return picked
        if len(picked) >= data.get("num_rows_total", 0):
            break
    return picked


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help="multiply every group size, for a quick screening run",
    )
    args = parser.parse_args()

    clips_dir = HERE / "clips"
    clips_dir.mkdir(exist_ok=True)
    manifest: list[dict] = []
    for group in GROUPS:
        manifest.extend(build_group(group, clips_dir, args.scale))

    (HERE / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    total = sum(clip["seconds"] for clip in manifest)
    print(
        f"\n{len(manifest)} clips, {total / 60:.1f} minutes of audio, "
        f"written to {HERE / 'manifest.json'}"
    )


if __name__ == "__main__":
    main()
