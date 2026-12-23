# Text-Model Fallback Evaluation (Bangla / Banglish / English)

Side-by-side comparison of four OpenRouter fallback text models against the
three retail brand policies in `data/policies/`. Uses only the Python standard
library and reads `OPENROUTER_API_KEY` from `.env` (or the environment).

## Commands

Dry run (validates `cases.json`, makes no network calls):

```bash
python eval/text/run.py --dry-run
```

Smoke run (2 English prompts on DeepSeek, written to `reports/smoke-text.*`):

```bash
python eval/text/run.py --only deepseek --languages en --limit 2 --out smoke-text
```

Full run (4 models x 39 prompts = 156 calls, resumable):

```bash
python eval/text/run.py
```

Resume and retry options:

- Re-running the same command skips `(model, case_id)` pairs already saved in
  `reports/<out>.jsonl`.
- `--retry-failed` re-runs only pairs previously saved with `ok: false`.
- `--fresh` deletes the old checkpoint and log for that `--out` name and starts over.
- `--max-cost-usd 1.00` stops starting new calls once total reported cost exceeds the cap.

## Review

After a run, open the self-contained offline review page directly in Chrome or
Edge (`file://`):

- Full run: `reports/text-review.html`
- Custom `--out <name>`: `reports/<name>-review.html` (or `<prefix>-review.html`
  when `<name>` ends with `-comparison`)

Use **Quick review (priority)** to inspect the 12 priority items across the 4
models, rate each card, and click **Export ratings (JSON)** to save your
results and summary. Ratings persist in browser `localStorage`.

Edit `eval/text/cases.json` freely to adjust Bangla or Banglish phrasing, then
re-run `--dry-run` to validate before running the API comparison.

## Chosen models after this evaluation

- **Primary text model:** Gemini Helium (`gemini-4-helium`, `thinkingLevel:
  minimal`) through the Google Gemini API.
- **Fallback text model:** Muse Ember 1.1 (`meta/muse-ember-1.1`) through
  OpenRouter, pinned to Meta only (`only: ["Meta"]`, `data_collection: "deny"`).

## Check the primary Gemini model on the same prompts

`eval/text/gemini_check.py` uses the same 39 prompts, system prompt, strict
response schema and automatic scoring as `run.py`, reading `GEMINI_API_KEY`
from `.env` (or the environment).

```bash
python eval/text/gemini_check.py --dry-run
python eval/text/gemini_check.py --languages en --limit 2 --out smoke-gemini
python eval/text/gemini_check.py
```

It is resumable (`--fresh`, `--retry-failed`), saves the complete raw response
of every call, and writes `reports/text-gemini-comparison.{jsonl,log,json,md}`
plus the offline page `reports/text-gemini-review.html`. The Gemini API does
not return billed cost; the report shows a clearly labelled estimate from token
counts at $1.50/M input and $7.50/M output (the Helium token rate used in the
STT check).

To put the primary and fallback replies side by side for every case, run this
after both comparisons (it reads the saved JSONs and makes no API calls):

```bash
python eval/text/primary_fallback_review.py
```

It writes `reports/text-primary-fallback-review.html`.
