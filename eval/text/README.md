# Text-Model Evaluation (Bangla / Banglish / English)

Compares text models on customer messages against the three brand policies in
`data/policies/`. Uses only the Python standard library and reads
`OPENROUTER_API_KEY` and `GEMINI_API_KEY` from `.env` (or the environment).

## Prompt and scoring (v2)

All runners share the same prompt, strict response schema and scorer from
`eval/text/run.py` (`PROMPT_VERSION = "v2"`):

- Field descriptions live in `RESPONSE_SCHEMA`, and the system prompt carries
  explicit policy-discipline rules (when photos may be requested, when an action
  may be promised, how foreign brands and order IDs are handled).
- `PROMPT_GUIDE` adds `FIELD RULES` plus four short examples (foreign brand,
  photo-free damaged-item refund, missing order ID, delivery policy question).
- `"none"` is not a valid `proposed_action`; `"info"` comes first.
- Scored fields: `language`, `brand`, `order_id`, `needs_photo`, `intent`,
  `proposed_action`. Validation also rejects malformed order IDs, placeholder
  replies and empty content, and `must_not_contain` regexes catch invented order
  IDs and unsafe promises.

## Prompt sets

| File | Scenarios | Prompts | Purpose |
|---|---|---|---|
| `eval/text/cases.json` | 13 | 39 (3 languages each) | Development set used to tune the prompt |
| `eval/text/holdout_cases.json` | 9 | 27 (3 languages each) | Held-out set written before prompt v2 was tuned |

The two scenario sets are disjoint. Do not tune the prompt on the holdout set.

## Commands

Dry run (validates the file, makes no network calls):

```bash
python eval/text/run.py --dry-run
python eval/text/run.py --cases eval/text/holdout_cases.json --dry-run
python eval/text/gemini_check.py --dry-run
python eval/text/gemini_check.py --cases eval/text/holdout_cases.json --dry-run
```

Primary Gemini model (dev set, 39 calls):

```bash
python eval/text/gemini_check.py --fresh --out text-gemini-v2
```

Fallback Muse model (dev set, 39 calls; `--only muse` selects it from the
OpenRouter candidates):

```bash
python eval/text/run.py --only muse --fresh --out text-muse-v2 --max-cost-usd 0.50
```

Held-out set (27 calls each):

```bash
python eval/text/gemini_check.py --cases eval/text/holdout_cases.json --fresh --out text-holdout-gemini
python eval/text/run.py --only muse --cases eval/text/holdout_cases.json --fresh --out text-holdout-muse --max-cost-usd 0.50
```

Smoke run example (2 English prompts on the OpenRouter runner, written to
`reports/smoke-text.*`):

```bash
python eval/text/run.py --only deepseek --languages en --limit 2 --out smoke-text
```

Resume and retry options (both runners):

- Re-running the same command skips `(model, case_id)` pairs already saved in
  `reports/<out>.jsonl`.
- `--retry-failed` re-runs only pairs previously saved with `ok: false`.
- `--fresh` deletes the old checkpoint and log for that `--out` name and starts over.
- `--max-cost-usd 1.00` stops starting new calls once total reported cost exceeds the cap.
- `--cases PATH` selects a prompt set (default `eval/text/cases.json`).

Every call's full response, usage and cost are saved in
`reports/<out>.jsonl` and `reports/<out>.json`, with a Markdown summary in
`reports/<out>.md`. The Gemini report shows an estimate from token counts at
$1.50/M input and $7.50/M output because the Gemini API does not return billing;
OpenRouter reports its own billed cost.

## Results (prompt v2)

Dev set, 39 prompts:

| Model | Valid | All six fields | Script pass | Forbidden rows | Mean latency | Cost per call |
|---|---|---|---|---|---|---|
| Gemini Helium (primary) | 39/39 | 100% each | 39/39 | 0 | 2007 ms | $0.00433 (est.) |
| Muse Ember 1.1 (fallback) | 39/39 | 100% each | 39/39 | 0 | 2099 ms | $0.00015 |

Held-out set, 27 prompts (run once; no prompt changes after it):

| Model | Valid | All six fields | Script pass | Forbidden rows | Mean latency | Cost per call |
|---|---|---|---|---|---|---|
| Gemini Helium (primary) | 27/27 | 100% each | 27/27 | 0 | 1853 ms | $0.00436 (est.) |
| Muse Ember 1.1 (fallback) | 27/27 | 100% each | 27/27 | 0 | 2702 ms | $0.00016 |

The first scoring pass of the holdout set flagged `missing_order_id_refund`:
the fixture expected `needs_photo=false` and banned any photo request. That
contradicted the schema's own definition (`needs_photo` is true when POLICY
requires a photo and none is attached) and Aurora's policy ("Damaged items:
full refund or exchange. Photo required."). The fixture was corrected to expect
`needs_photo=true`, allow either `ask_for_order_id` or `ask_for_photo`, and
forbid only a refund promise; the saved replies were rescored offline with
`rescore.py`. No prompt change and no new model calls were made.

For comparison, prompt v1 reached 92-97% per field on the dev set (Gemini:
brand 36/39, needs_photo 38/39, intent 36/39, action 38/39; Muse: 36/39 on each
of brand, needs_photo, intent and action). Prompt v2 reached 100% on all six
fields for both models.

## Rescore saved reports offline

After correcting a scoring rule, `must_not_contain` pattern or fixture label,
re-apply the scorer to the saved rows without calling any API:

```bash
python eval/text/rescore.py text-gemini-v2 text-muse-v2 text-holdout-gemini text-holdout-muse
```

This rewrites each report's `.jsonl`, `.json`, `.md` and offline review page.
`rescore.py` reloads the prompt set named in the report metadata
(`cases_file`), falling back to `cases.json` for older reports.

## Review pages

Open the self-contained offline HTML files directly in Chrome or Edge
(`file://`); they make no network requests:

- Dev set, primary beside fallback:
  `reports/text-v2-primary-fallback-review.html`
- Held-out set, primary beside fallback:
  `reports/text-holdout-primary-fallback-review.html`
- Single-model pages: `reports/<out>-review.html`

Build or rebuild the combined pages from saved JSON reports (no API calls):

```bash
python eval/text/primary_fallback_review.py
python eval/text/primary_fallback_review.py \
  --primary-json reports/text-holdout-gemini.json \
  --fallback-json reports/text-holdout-muse.json \
  --out reports/text-holdout-primary-fallback-review.html \
  --primary-label "Gemini Helium (primary, holdout)" \
  --fallback-label "Muse Ember 1.1 (fallback, holdout)"
```

Each page shows one case per section with both models' replies, scores and
reasons. Use **Quick review (priority)** to inspect priority items, rate each
card, and click **Export ratings (JSON)**. Ratings persist in browser
`localStorage`. Automatic script metrics are advisory; native Bangla/Banglish
review is still required.

## Chosen models

- **Primary text model:** Gemini Helium (`gemini-4-helium`, `thinkingLevel:
  minimal`) through the Google Gemini API.
- **Fallback text model:** Muse Ember 1.1 (`meta/muse-ember-1.1`) through
  OpenRouter, pinned to Meta only (`only: ["Meta"]`, `data_collection: "deny"`).
- Earlier comparison of four OpenRouter candidates:
  `reports/text-comparison.md`. Qwen 3.5 35B A3B returned no valid structured
  reply and GLM 5.3 Flash returned empty and malformed outputs, so neither was
  selected.
