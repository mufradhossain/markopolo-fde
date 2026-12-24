#!/usr/bin/env python3
"""Turn docs/*.md into docs/pdf/*.pdf and hold each one to the brief's page limit.

    pip install markdown
    python scripts/make_pdfs.py

Uses Chrome or Edge to print. The Markdown files are the originals; edit those.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

DOCS = Path(__file__).resolve().parents[1] / "docs"
# Pages allowed (None: no limit in the brief) and the text size that suits each document.
LIMITS: dict[str, tuple[int | None, float]] = {
    "postmortem": (1, 9.3),
    "architecture": (2, 9.6),
    "team-plan": (1, 9.8),
    "client-message": (1, 11),
    "code-review": (None, 10),
}
MAX_CLIENT_WORDS = 250
CSS = """
@page { size: A4; margin: 13mm 15mm; }
body { font: %(size)spt/1.36 "Segoe UI", Helvetica, Arial, sans-serif; color: #1b2430; margin: 0; }
h1 { font-size: 1.65em; line-height: 1.2; margin: 0 0 .45em; }
h2 { font-size: 1.18em; margin: .95em 0 .3em; color: #1f4f8a; break-after: avoid; }
p, ul, ol { margin: .4em 0; } li { margin: .16em 0; } ul, ol { padding-left: 1.5em; }
table { border-collapse: collapse; width: 100%%; margin: .5em 0; break-inside: avoid; }
th, td { border: 1px solid #c9d2dc; padding: .28em .5em; text-align: left; vertical-align: top; }
th { background: #eef3f9; }
blockquote { margin: .35em 0 .6em; padding: .1em .9em; border-left: 3px solid #9db8d6;
             background: #f7f9fc; break-inside: avoid; }
code { font: .92em Consolas, monospace; background: #eef1f4; padding: 0 .2em; }
p:has(+ blockquote), blockquote:has(+ pre) { break-after: avoid; }
pre { background: #f4f6f8; padding: .7em; break-inside: avoid; } pre code { background: none; }
img { width: 100%%; margin: .3em 0; }
"""


def browser() -> str:
    names = ("google-chrome", "chromium", "chrome", "msedge")
    places = [shutil.which(name) for name in names]
    for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)")):
        if root:
            places += [f"{root}/Google/Chrome/Application/chrome.exe"]
            places += [f"{root}/Microsoft/Edge/Application/msedge.exe"]
    for place in places:
        if place and Path(place).exists():
            return place
    raise SystemExit("Chrome or Edge is needed to print the PDFs")


def main() -> int:
    out = DOCS / "pdf"
    out.mkdir(exist_ok=True)
    program, failed = browser(), False
    for name, (limit, size) in LIMITS.items():
        text = (DOCS / f"{name}.md").read_text(encoding="utf-8")
        body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
        page = (
            f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{name}</title>'
            f"<style>{CSS % {'size': size}}</style><body>{body}</body></html>"
        )
        source, target = DOCS / f".{name}.html", out / f"{name}.pdf"
        source.write_text(page, encoding="utf-8")
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                subprocess.run(
                    [program, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                     f"--user-data-dir={profile}", f"--print-to-pdf={target}", source.as_uri()],
                    check=True, capture_output=True, timeout=90,
                )  # fmt: skip
        finally:
            source.unlink()
        pages = len(re.findall(rb"/Type\s*/Page\b", target.read_bytes()))
        note = f"{name}: {pages} page(s)"
        if limit and pages > limit:
            note, failed = f"{note}, the limit is {limit}", True
        if name == "client-message":
            words = len(text.split())
            note, failed = f"{note}, {words} words", failed or words > MAX_CLIENT_WORDS
        print(note)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
