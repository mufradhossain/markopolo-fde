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
