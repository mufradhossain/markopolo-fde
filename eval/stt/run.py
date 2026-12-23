#!/usr/bin/env python3
"""Compare transcription models on the clip set built by prepare.py.

Every candidate hears the same 16 kHz mono WAV clips and is scored against the
published transcript. The score is character error rate (CER): the number of
edits needed to turn the model's text into the transcript, divided by the length
of the transcript. Lower is better and zero is perfect. Characters are used
instead of words because word boundaries in Bangla are unreliable.

    python eval/stt/prepare.py                 # once: build the clip set
    python eval/stt/run.py --per-group 2       # quick screening on 14 clips
    python eval/stt/run.py                     # the full set

API keys are read from the repository's .env file, or from the environment. They
are never written anywhere.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import json
import os
import queue
import random
import statistics
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REPORTS = REPO / "reports"
KEY_NAMES = ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")
USER_AGENT = "markopolo-fde-stt-comparison/0.1"

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_BASE = "https://api.groq.com/openai/v1"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"

# Dedicated speech-to-text models on OpenRouter from companies other than Google.
# Google's own models are left out: against Gemini they would be no fallback.
OPENROUTER_MODELS = [
    "elevenlabs/scribe-v3",
    "elevenlabs/scribe-v2",
    "deepgram/nova-3",
    "openai/gpt-4o-transcribe",
    "openai/gpt-4o-mini-transcribe",
    "openai/whisper-large-v3",
    "openai/whisper-large-v3-turbo",
    "mistralai/voxtral-small-transcribe-3-1",
    "mistralai/voxtral-mini-transcribe-3-1",
    "x-ai/grok-stt-2.0",
    "microsoft/mai-transcribe-2.5",
    "assemblyai/universal-3-6-pro",
    "qwen/qwen-audio-3.1-asr-flash",
    "cohere/transcribe-2",
    "nvidia/nemotron-3.5-transcribe",
    "stepfun/stepaudio-3-asr-max",
]

TRANSCRIBE_PROMPT = (
    "Transcribe this audio exactly as it was spoken. Write only the words that were said, "
    "in the language or languages that were spoken, with no translation, no introduction "
    "and no labels. Keep English words that are mixed into Bangla speech as they are. "
    "Add natural punctuation."
)

# Seconds to wait before each retry of a request that was rate-limited or overloaded.
RETRY_AFTER = (4, 8, 16, 30, 45, 60)


# ---------------------------------------------------------------- keys and HTTP


def load_keys(path: Path) -> dict[str, str]:
    """Read only the three key names from an env file. The environment wins."""
    keys: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            name = name.strip()
            if name in KEY_NAMES:
                keys[name] = value.strip().strip('"').strip("'")
    for name in KEY_NAMES:
        if os.environ.get(name):
            keys[name] = os.environ[name]
    return keys


class CallFailed(Exception):
    """A provider refused or could not answer. The message never contains a key."""


def post(url: str, body: bytes, headers: dict[str, str]) -> tuple[bytes, dict[str, str]]:
    headers = {"User-Agent": USER_AGENT, **headers}
    attempts = len(RETRY_AFTER) + 1
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(request, timeout=180) as response:
                return response.read(), dict(response.headers)
        except urllib.error.HTTPError as error:
            detail = error.read()[:300].decode("utf-8", "replace")
            overloaded = error.code in (429, 500, 502, 503, 504)
            # OpenRouter answers 402 with an in-flight budget message when too many
            # requests are reserving the same credits at once. That one settles by itself.
            in_flight_budget = error.code == 402 and "in-flight" in detail.lower()
            if (overloaded or in_flight_budget) and attempt < attempts - 1:
                time.sleep(RETRY_AFTER[attempt] + random.random() * 2)
                continue
            raise CallFailed(f"HTTP {error.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
            if attempt < attempts - 1:
                time.sleep(RETRY_AFTER[attempt] + random.random() * 2)
                continue
            raise CallFailed(f"no answer: {error}") from None
    raise CallFailed("no answer after retries")


# ------------------------------------------------------------------- candidates


class Candidate:
    """One model, behind one provider.

    price says how a call is costed: "usage" when the provider reports it,
    ("tokens", input, output) in dollars per million, or ("minute", dollars).
    """

    def __init__(
        self,
        name: str,
        transcribe,
        takes_language: bool = False,
        language: str | None = None,
        concurrency: int = 0,
        lanes: int = 4,
        price=None,
    ):
        self.name = name
        self.transcribe = transcribe
        self.takes_language = takes_language
        self.language = language
        self.gate = threading.Semaphore(concurrency) if concurrency else None
        self.lanes = max(1, lanes)
        self.price = price

    def hear(self, wav: bytes) -> dict:
        gate = self.gate if self.gate is not None else contextlib.nullcontext()
        with gate:
            started = time.perf_counter()
            text, usage = self.transcribe(wav, self.language if self.takes_language else None)
            latency = round(time.perf_counter() - started, 2)
        return {
            "text": text,
            "latency_s": latency,
            "usage": usage,
            "cost_usd": self.cost(usage, wav),
        }

    def cost(self, usage: dict, wav: bytes) -> float | None:
        try:
            if self.price == "usage":
                # OpenRouter reports the cost of the call itself.
                reported = usage.get("cost")
                if reported is None and isinstance(usage.get("usage"), dict):
                    reported = usage["usage"].get("cost")
                return reported
            if not self.price:
                return None
            if self.price[0] == "tokens":
                tokens_in = usage.get("promptTokenCount") or 0
                tokens_out = (usage.get("candidatesTokenCount") or 0) + (
                    usage.get("thoughtsTokenCount") or 0
                )
                return (tokens_in * self.price[1] + tokens_out * self.price[2]) / 1_000_000
            if self.price[0] == "minute":
                seconds = len(wav) / (16000 * 2)
                return seconds / 60 * self.price[1]
        except (AttributeError, TypeError, ValueError):
            return None
        return None


def gemini(
    model: str,
    key: str,
    prompt: str | None = None,
    mode: str | None = None,
    thinking: str | None = None,
):
    def transcribe(wav: bytes, _language: str | None) -> tuple[str, dict]:
        parts = []
        if prompt:
            parts.append({"text": prompt})
        parts.append(
            {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}}
        )
        config: dict = {"temperature": 0.0}
        if mode:
            config["audioTranscriptionConfig"] = {"mode": mode}
        if thinking:
            config["thinkingConfig"] = {"thinkingLevel": thinking}
            config["maxOutputTokens"] = 4096
        body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": config}
        raw, _ = post(
            GEMINI_URL.format(model=model),
            json.dumps(body).encode(),
            {"x-goog-api-key": key, "Content-Type": "application/json"},
        )
        data = json.loads(raw)
        candidates = data.get("candidates") or []
        if not candidates:
            raise CallFailed("no candidate in the answer: " + json.dumps(data)[:200])
        text = "".join(
            part.get("text", "") for part in candidates[0].get("content", {}).get("parts", [])
        )
        if not text.strip():
            raise CallFailed("empty transcript")
        return text.strip(), data.get("usageMetadata", {})

    return transcribe


def openai_style(base: str, model: str, key: str):
    """The OpenAI transcription request shape, used by Groq and by OpenRouter."""

    def transcribe(wav: bytes, language: str | None) -> tuple[str, dict]:
        boundary = uuid.uuid4().hex

        def field(name: str, value: str) -> bytes:
            head = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
            return (head + value + "\r\n").encode()

        body = field("model", model) + field("response_format", "json")
        if language:
            body += field("language", language)
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode()
        body += wav + b"\r\n" + f"--{boundary}--\r\n".encode()
        raw, _ = post(
            f"{base}/audio/transcriptions",
            body,
            {
                "Authorization": f"Bearer {key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        data = json.loads(raw)
        text = str(data.get("text") or "").strip()
        if not text:
            raise CallFailed("empty transcript")
        return text, {k: v for k, v in data.items() if k != "text"}

    return transcribe


def build_candidates(keys: dict[str, str], language: str | None) -> list[Candidate]:
    gemini_key, groq_key, router_key = (keys.get(name, "") for name in KEY_NAMES)
    found: list[Candidate] = []
    if gemini_key:
        # Gemini 4 answers one audio request at a time before it starts refusing.
        found.append(
            Candidate(
                "gemini/gemini-transcribe-1",
                gemini("gemini-transcribe-1", gemini_key, mode="VERBATIM"),
                concurrency=2,
                lanes=2,
                price=("tokens", 1.25, 7.50),
            )
        )
        found.append(
            Candidate(
                "gemini/gemini-4-helium-audio",
                gemini("gemini-4-helium", gemini_key, prompt=TRANSCRIBE_PROMPT, thinking="minimal"),
                concurrency=2,
                lanes=2,
                price=("tokens", 1.50, 7.50),
            )
        )
    if groq_key:
        # Groq documents the language parameter for the turbo model only.
        # Prices are per hour of audio on Groq's price list, so they are divided by 60.
        found.append(
            Candidate(
                "groq/whisper-large-v3",
                openai_style(GROQ_BASE, "whisper-large-v3", groq_key),
                lanes=4,
                price=("minute", 0.111 / 60),
            )
        )
        found.append(
            Candidate(
                "groq/whisper-large-v3-turbo",
                openai_style(GROQ_BASE, "whisper-large-v3-turbo", groq_key),
                takes_language=True,
                language=language,
                lanes=4,
                price=("minute", 0.04 / 60),
            )
        )
    if router_key:
        for model in OPENROUTER_MODELS:
            found.append(
                Candidate(
                    f"openrouter/{model}",
                    openai_style(OPENROUTER_BASE, model, router_key),
                    takes_language=True,
                    language=language,
                    lanes=1,
                    price="usage",
                )
            )
    return found


# ---------------------------------------------------------------------- scoring

BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def normalise(text: str) -> str:
    """Keep letters and digits only, in one Unicode form, lowercase.

    Whitespace, punctuation, symbols and invisible format characters are dropped.
    That matters in Bangla, where the same word is often written with or without
    a zero-width joiner, and digits appear in two scripts.
    """
    text = unicodedata.normalize("NFC", text).translate(BENGALI_DIGITS)
    kept = []
    for char in text:
        if unicodedata.category(char)[0] in "LN":
            kept.append(char.lower())
    return "".join(kept)


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).translate(BENGALI_DIGITS).casefold()
    token, out = [], []
    for char in text:
        if unicodedata.category(char)[0] in "LN":
            token.append(char)
        elif token:
            out.append("".join(token))
            token = []
    if token:
        out.append("".join(token))
    return out


def levenshtein(a, b) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for index_a, item_a in enumerate(a, 1):
        current = [index_a]
        for index_b, item_b in enumerate(b, 1):
            current.append(
                min(
                    previous[index_b] + 1,
                    current[index_b - 1] + 1,
                    previous[index_b - 1] + (item_a != item_b),
                )
            )
        previous = current
    return previous[-1]


def rate(hypothesis: str, reference: str, unit) -> float | None:
    reference_units = unit(reference)
    if not reference_units:
        return None
    return levenshtein(unit(hypothesis), reference_units) / len(reference_units)


# ----------------------------------------------------------------------- report


def summarise(results: list[dict], clip_ids: set[str]) -> dict[str, dict]:
    by_model: dict[str, dict] = {}
    for model in sorted({row["model"] for row in results}):
        rows = [row for row in results if row["model"] == model and row["clip"] in clip_ids]
        good = [row for row in rows if row["ok"] and row["cer"] is not None]
        rates = [row["cer"] for row in good]
        latencies = [row["latency_s"] for row in good]
        costs = [row["cost_usd"] for row in good if row.get("cost_usd") is not None]
        seconds = sum(row["seconds"] for row in good if row.get("cost_usd") is not None)
        by_model[model] = {
            "clips": len(rows),
            "failed": len(rows) - len(good),
            "mean_cer": round(statistics.fmean(rates), 4) if rates else None,
            "median_cer": round(statistics.median(rates), 4) if rates else None,
            "under_10": round(sum(1 for r in rates if r <= 0.10) / len(rates), 3)
            if rates
            else None,
            "under_25": round(sum(1 for r in rates if r <= 0.25) / len(rates), 3)
            if rates
            else None,
            "mean_latency_s": round(statistics.fmean(latencies), 2) if latencies else None,
            "cost_per_minute": round(sum(costs) / (seconds / 60), 5) if costs and seconds else None,
        }
    return by_model


def share(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.0f} %"


def ranked(order: list[str], summary: dict[str, dict]) -> list[str]:
    def key(model: str):
        value = summary[model]["mean_cer"]
        # A perfect score is 0.0, which is false in Python, so it is tested against None explicitly.
        return (value is None, 9 if value is None else value, summary[model]["failed"])

    return sorted(order, key=key)


def table(title: str, summary: dict[str, dict], order: list[str]) -> list[str]:
    lines = [
        f"## {title}",
        "",
        "| Rank | Model | Failed | Mean CER | Median CER | Clips under 10 % | "
        "Clips under 25 % | Mean latency | Cost per minute of audio |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for rank, model in enumerate(ranked(order, summary), 1):
        row = summary[model]
        if row["clips"] == 0:
            continue
        cost = "-" if row["cost_per_minute"] is None else f"${row['cost_per_minute']:.4f}"
        lines.append(
            f"| {rank} | `{model}` | {row['failed']} | {share(row['mean_cer'])} | "
            f"{share(row['median_cer'])} | {share(row['under_10'])} | {share(row['under_25'])} | "
            f"{row['mean_latency_s'] or '-'} s | {cost} |"
        )
    return lines + [""]


def write_report(
    results: list[dict],
    manifest: list[dict],
    out: Path,
    language: str | None,
    candidates: list[Candidate],
) -> None:
    groups = list(dict.fromkeys(clip["group"] for clip in manifest))
    human = {clip["id"] for clip in manifest if not clip["synthetic"]}
    synthetic = {clip["id"] for clip in manifest if clip["synthetic"]}
    used = {row["clip"] for row in results}
    order = [candidate.name for candidate in candidates]
    on_humans = summarise(results, human)
    best = ranked(order, on_humans)[:5]
    minutes = sum(clip["seconds"] for clip in manifest if clip["id"] in used) / 60
    lines = [
        "# Transcription comparison",
        "",
        f"Run on {datetime.now(timezone.utc).strftime('%d %B %Y at %H:%M UTC')}. "
        f"{len(used)} clips, {minutes:.1f} minutes of audio. "
        f"Language hint: {language or 'none, every model detects the language itself'}.",
        "",
        "**Character error rate (CER)** is the number of edits needed to turn a model's text "
        "into the published transcript, as a share of the transcript's length. Lower is better "
        "and zero is perfect. A clip counts as usable below 25 %.",
        "",
        "Two things inflate the score without changing the meaning. Some models write English "
        "loanwords in Latin script where the transcripts use Bengali script, and some write "
        "numbers as words where the transcripts use digits. Read the samples at the end before "
        "judging a model on its rank alone.",
        "",
    ]
    lines += table("Human recordings", on_humans, order)
    lines += table(
        "Synthetic call-centre recordings, reported separately",
        summarise(results, synthetic),
        order,
    )

    lines += [
        "## Mean character error rate by group",
        "",
        "| Model | " + " | ".join(groups) + " |",
        "|---|" + "---|" * len(groups),
    ]
    per_group = {
        group: summarise(results, {clip["id"] for clip in manifest if clip["group"] == group})
        for group in groups
    }
    for model in ranked(order, on_humans):
        cells = []
        for group in groups:
            value = per_group[group][model]["mean_cer"]
            cells.append("-" if value is None else f"{value * 100:.0f} %")
        lines.append(f"| `{model}` | " + " | ".join(cells) + " |")

    lines += ["", "## Failures", ""]
    failures: dict[str, list[str]] = {}
    for row in results:
        if not row["ok"]:
            failures.setdefault(row["model"], []).append(
                " ".join(str(row.get("error", "?")).split())[:170]
            )
    lines += [
        f"- `{model}`: {len(messages)} failed. First: {messages[0]}"
        for model, messages in sorted(failures.items())
    ] or ["No candidate failed."]

    lines += ["", "## What the best five heard, one clip per group", ""]
    for group in groups:
        clip = next((c for c in manifest if c["group"] == group and c["id"] in used), None)
        if not clip:
            continue
        lines += [
            f"### {group}: `{clip['id']}` ({clip['seconds']:.0f} s)",
            "",
            f"**Transcript:** {clip['text']}",
            "",
        ]
        for model in best:
            row = next(
                (r for r in results if r["model"] == model and r["clip"] == clip["id"]), None
            )
            if row is None:
                continue
            heard = row["text"] if row["ok"] else "(failed)"
            lines.append(f"- `{model}`, CER {share(row['cer'])}: {heard}")
        lines.append("")

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_checkpoint(path: Path) -> dict[tuple[str, str], dict]:
    """Read rows saved by an earlier run of the same comparison.

    Each line is one finished call, written as soon as it arrives, so a stopped or
    interrupted run loses at most the calls that were still in flight. A half
    written last line is ignored.
    """
    done: dict[tuple[str, str], dict] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            done[(row["model"], row["clip"])] = row
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
    return done


# ------------------------------------------------------------------------- main


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--per-group",
        type=int,
        default=0,
        help="use only the first N clips of each group; 0 means all",
    )
    parser.add_argument(
        "--only", nargs="*", default=[], help="keep candidates whose name contains any of these"
    )
    parser.add_argument(
        "--language",
        default=None,
        help="language hint for candidates that accept one, for example bn",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="cap on simultaneous calls per model; each model also has its own default",
    )
    parser.add_argument(
        "--out", default="stt-comparison", help="base name of the files written to reports/"
    )
    parser.add_argument("--env-file", default=str(REPO / ".env"))
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="run again the calls an earlier run saved as failed",
    )
    parser.add_argument("--fresh", action="store_true", help="ignore saved progress and start over")
    args = parser.parse_args()

    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    if args.per_group:
        kept, count = [], {}
        for clip in manifest:
            if count.get(clip["group"], 0) < args.per_group:
                kept.append(clip)
                count[clip["group"]] = count.get(clip["group"], 0) + 1
        manifest = kept

    keys = load_keys(Path(args.env_file))
    candidates = build_candidates(keys, args.language)
    if args.only:
        candidates = [c for c in candidates if any(token in c.name for token in args.only)]
    if args.workers:
        for candidate in candidates:
            candidate.lanes = max(1, min(candidate.lanes, args.workers))
    missing = [name for name in KEY_NAMES if not keys.get(name)]
    if missing:
        print(f"no key for: {', '.join(missing)}. Those providers are skipped.")

    clips = [(clip, (HERE / "clips" / f"{clip['id']}.wav").read_bytes()) for clip in manifest]
    REPORTS.mkdir(exist_ok=True)
    checkpoint = REPORTS / f"{args.out}.jsonl"
    if args.fresh and checkpoint.exists():
        checkpoint.unlink()

    wanted = {(candidate.name, clip["id"]) for candidate in candidates for clip in manifest}
    saved = {
        key: row
        for key, row in load_checkpoint(checkpoint).items()
        if key in wanted and (not args.retry_failed or row.get("ok"))
    }
    results: list[dict] = list(saved.values())
    jobs = [
        (candidate, clip, wav)
        for candidate in candidates
        for clip, wav in clips
        if (candidate.name, clip["id"]) not in saved
    ]
    print(
        f"{len(clips)} clips, {len(candidates)} candidates, {len(jobs)} calls to make"
        + (f" ({len(saved)} already saved in {checkpoint.name})" if saved else ""),
        flush=True,
    )
    if not jobs:
        print("every call is already saved", flush=True)

    started = time.perf_counter()
    done = len(saved)
    total = len(saved) + len(jobs)
    events: queue.Queue = queue.Queue()

    def feed(candidate: Candidate) -> None:
        """Run one model's missing clips in its own lanes, so a slow model blocks nobody."""
        with ThreadPoolExecutor(max_workers=candidate.lanes) as pool:
            futures = {
                pool.submit(candidate.hear, wav): clip
                for clip, wav in clips
                if (candidate.name, clip["id"]) not in saved
            }
            for future in as_completed(futures):
                events.put((candidate, futures[future], future))

    lanes = [
        threading.Thread(target=feed, args=(candidate,), name=candidate.name, daemon=True)
        for candidate in candidates
        if any((candidate.name, clip["id"]) not in saved for clip, _ in clips)
    ]
    for lane in lanes:
        lane.start()

    log_path = REPORTS / f"{args.out}.log"
    with log_path.open("a", encoding="utf-8") as live:
        live.write(
            f"# {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} "
            f"{len(saved)} saved, {len(jobs)} calls to make\n"
        )
        live.flush()
        while done < total:
            try:
                candidate, clip, future = events.get(timeout=1.0)
            except queue.Empty:
                if not any(lane.is_alive() for lane in lanes):
                    break
                continue
            row = {
                "model": candidate.name,
                "clip": clip["id"],
                "group": clip["group"],
                "seconds": clip["seconds"],
            }
            try:
                answer = future.result()
                row.update(
                    ok=True,
                    text=answer["text"],
                    latency_s=answer["latency_s"],
                    usage=answer["usage"],
                    cost_usd=answer["cost_usd"],
                    cer=rate(answer["text"], clip["text"], normalise),
                    wer=rate(answer["text"], clip["text"], words),
                )
                outcome = f"ok   cer={row['cer'] * 100:5.1f}%  {row['latency_s']:.1f}s"
            except CallFailed as error:
                row.update(
                    ok=False,
                    error=" ".join(str(error).split()),
                    latency_s=None,
                    text=None,
                    cer=None,
                    wer=None,
                    usage=None,
                    cost_usd=None,
                )
                outcome = f"FAIL {row['error'][:110]}"
            results.append(row)
            done += 1
            elapsed = time.perf_counter() - started
            with checkpoint.open("a", encoding="utf-8") as saved_file:
                saved_file.write(json.dumps(row, ensure_ascii=False) + "\n")
            live.write(
                f"{done:3d}/{total} {elapsed:5.0f}s {candidate.name:46s} "
                f"{clip['id']:26s} {outcome}\n"
            )
            live.flush()
            if done % 25 == 0 or done == total:
                failed = sum(1 for r in results if not r["ok"])
                print(f"  {done}/{total} calls, {failed} failed, {elapsed:.0f} s", flush=True)

    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{args.out}.json").write_text(
        json.dumps(
            {"language": args.language, "clips": manifest, "results": results},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    write_report(results, manifest, REPORTS / f"{args.out}.md", args.language, candidates)
    spent = sum(r["cost_usd"] for r in results if r.get("cost_usd"))
    print(f"written: {REPORTS / (args.out + '.md')}")
    print(f"spend represented by these results, where a figure is available: ${spent:.4f}")


if __name__ == "__main__":
    main()
